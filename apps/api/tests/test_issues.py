import sqlalchemy as sa

from tests import helpers
from tests.conftest import new_phone_user, upload_media

BASE = {"title": "Road broken near the school", "category": "roads", "body": "Potholes have made the road unsafe for children."}


async def report(client, u, **kw):
    payload = {**BASE, **kw}
    if "body" not in kw:  # identical text twice in a row is rejected as a double tap, so make each body unique
        payload["body"] = f"{BASE['body']} ({payload['title']})"
    r = await client.post("/api/v1/issues", json=payload, headers=u["headers"])
    assert r.status_code == 201, r.text
    return r.json()


def make_reviewer(engine, u):
    with engine.begin() as c:
        c.execute(
            sa.text("update users set role='content_moderator' where id=(select user_id from user_profiles where username=:n)"),
            {"n": u["username"]},
        )


async def test_report_creates_a_labelled_issue_in_the_reporters_area(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    d = await report(client, u)
    assert d["title"] == BASE["title"] and d["category"] == "roads" and d["status"] == "newly_reported"
    assert d["post"]["kind"] == "issue" and d["post"]["claim_type"] == "user_allegation" and d["post"]["is_mine"]
    assert d["post"]["location"]["label"].startswith("Markacho, Koderma Sadar")
    assert d["post"]["issue"]["title"] == BASE["title"]
    assert "responsibility" in d  # filled only from a published routing rule or by a reviewer
    assert d["updates"] == [] and "resolved" in d["allowed_statuses"] and "in_progress" not in d["allowed_statuses"]


async def test_validation(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    h = u["headers"]
    post = lambda **kw: client.post("/api/v1/issues", json={**BASE, **kw}, headers=h)  # noqa: E731
    assert (await post(title="abc")).status_code == 422
    assert (await post(category="nonsense")).status_code == 422
    assert (await post(claim_type="verified_fact")).status_code == 422
    assert (await post(latitude=23.4)).status_code == 422  # only one coordinate
    assert (await post(latitude=51.5, longitude=-0.12)).status_code == 422  # London
    assert (await post(gps_public=True)).status_code == 422
    r = await post(body="x" * 3001)
    assert r.status_code == 422
    assert (await client.post("/api/v1/issues", json=BASE)).status_code == 401


async def test_title_is_collapsed_to_one_line(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    d = await report(client, u, title="  Broken\n\n  handpump   at   ward 4 ")
    assert d["title"] == "Broken handpump at ward 4"


async def test_exact_point_is_private_unless_the_reporter_opts_in(client, sms, geo_data):
    a = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    b = await new_phone_user(client, sms)
    private = await report(client, a, title="Streetlight out at the crossing", latitude=24.46789, longitude=85.59123)
    pid = private["post"]["id"]
    assert private["point"] == {"latitude": 24.46789, "longitude": 85.59123}  # the reporter sees their own point
    seen = (await client.get(f"/api/v1/issues/{pid}", headers=b["headers"])).json()
    assert seen["point"] is None and seen["has_precise_location"] is True
    assert "24.46789" not in (await client.get(f"/api/v1/issues/{pid}")).text
    public = await report(client, a, title="Open drain near the market", latitude=24.46789, longitude=85.59123, gps_public=True)
    seen = (await client.get(f"/api/v1/issues/{public['post']['id']}")).json()
    assert seen["point"] == {"latitude": 24.468, "longitude": 85.591}  # rounded to roughly 100 m


async def test_issues_show_up_in_feeds_with_their_structured_fields(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    d = await report(client, u, title="Feed visibility check issue")
    items = (await client.get("/api/v1/feed/explore?limit=50")).json()["items"]
    mine = next(i for i in items if i["id"] == d["post"]["id"])
    assert mine["kind"] == "issue" and mine["issue"]["category"] == "roads" and mine["issue"]["status"] == "newly_reported"
    plain = await client.post("/api/v1/posts", json={"body": "just a thought"}, headers=u["headers"])
    assert plain.json()["issue"] is None


async def test_list_filters_by_area_category_and_status(client, sms, geo_data):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-V1"])
    pat = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    a = await report(client, kod, title="Water pipe burst in village", category="water_supply")
    await report(client, kod, title="Garbage heap on the main lane", category="garbage_sanitation")
    await report(client, pat, title="Water supply cut in Patna block", category="water_supply")
    await client.post("/api/v1/posts", json={"body": "not an issue"}, headers=kod["headers"])

    def titles(r):
        return [i["issue"]["title"] for i in r.json()["items"]]

    mine = {"Garbage heap on the main lane", "Water pipe burst in village", "Water supply cut in Patna block"}
    jh = await client.get(f"/api/v1/issues?location_id={geo_data['T-JH']}&limit=50")
    assert set(titles(jh)) & mine == {"Garbage heap on the main lane", "Water pipe burst in village"}  # Bihar's is excluded
    water = await client.get(f"/api/v1/issues?location_id={geo_data['T-JH']}&category=water_supply")
    assert "Water pipe burst in village" in titles(water) and "Water supply cut in Patna block" not in titles(water)
    assert all(i["issue"]["category"] == "water_supply" for i in water.json()["items"])
    await client.post(
        f"/api/v1/issues/{a['post']['id']}/updates", json={"body": "Fixed now", "new_status": "resolved"}, headers=kod["headers"]
    )
    assert titles(await client.get(f"/api/v1/issues?location_id={geo_data['T-JH']}&status=resolved")) == [
        "Water pipe burst in village"
    ]
    assert (await client.get("/api/v1/issues?category=bogus")).status_code == 422
    assert (await client.get("/api/v1/issues?location_id=00000000-0000-0000-0000-000000000000")).status_code == 404
    first = (await client.get("/api/v1/issues?limit=1")).json()
    assert len(first["items"]) == 1 and first["next_cursor"]


async def test_reporter_timeline_and_allowed_transitions(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = (await report(client, u, title="Transformer sparking on pole"))["post"]["id"]
    url = f"/api/v1/issues/{pid}/updates"
    h = u["headers"]
    r = await client.post(
        url, json={"body": "I gave the application at the block office", "new_status": "submitted_to_authority"}, headers=h
    )
    assert r.status_code == 201 and r.json()["status"] == "submitted_to_authority"
    # statements that an authority acted can't be made by the reporter
    for s in ("acknowledged", "in_progress"):
        bad = await client.post(url, json={"body": "They did it", "new_status": s}, headers=h)
        assert bad.status_code == 422 and bad.json()["code"] == "invalid_status"
    same = await client.post(url, json={"body": "again", "new_status": "submitted_to_authority"}, headers=h)
    assert same.status_code == 422
    note = await client.post(url, json={"body": "Still sparking today"}, headers=h)  # a note with no status change
    assert note.json()["status"] == "submitted_to_authority" and len(note.json()["updates"]) == 2
    assert (await client.post(url, json={"body": "verified!", "claim_type": "verified_fact"}, headers=h)).status_code == 403
    closed = await client.post(url, json={"body": "Withdrawing", "new_status": "closed"}, headers=h)
    assert closed.json()["status"] == "closed" and closed.json()["allowed_statuses"] == []
    again = await client.post(url, json={"body": "reopen", "new_status": "under_public_discussion"}, headers=h)
    assert again.status_code == 422  # closing is final for the reporter
    got = (await client.get(f"/api/v1/issues/{pid}")).json()
    assert [x["body"] for x in got["updates"]][0].startswith("I gave the application") and got["updates"][0][
        "new_status"
    ] == "submitted_to_authority"


async def test_only_the_reporter_or_a_reviewer_can_update(client, sms, geo_data, engine):
    a = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    b = await new_phone_user(client, sms)
    rev = await new_phone_user(client, sms)
    pid = (await report(client, a, title="Bridge railing is broken"))["post"]["id"]
    url = f"/api/v1/issues/{pid}/updates"
    assert (await client.post(url, json={"body": "me too"}, headers=b["headers"])).status_code == 403
    assert (await client.post(url, json={"body": "x"})).status_code == 401
    make_reviewer(engine, rev)
    r = await client.post(
        url,
        json={"body": "Evidence reviewed", "new_status": "acknowledged", "claim_type": "verified_fact"},
        headers=rev["headers"],
    )
    assert r.status_code == 201 and r.json()["status"] == "acknowledged"
    u = r.json()["updates"][0]
    assert u["by_reviewer"] is True and u["claim_type"] == "verified_fact" and u["is_official_response"] is False
    # the reporter still sees honest labels and can no longer set a state backwards to "acknowledged"
    assert "acknowledged" not in (await client.get(f"/api/v1/issues/{pid}", headers=a["headers"])).json()["allowed_statuses"]


async def test_history_cannot_be_rewritten(client, sms, geo_data, engine):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = (await report(client, u, title="Sewage overflowing on the road"))["post"]["id"]
    await client.post(f"/api/v1/issues/{pid}/updates", json={"body": "first note"}, headers=u["headers"])
    import pytest
    from sqlalchemy.exc import DBAPIError

    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(sa.text("update issue_updates set body='edited' where issue_id=:i"), {"i": pid})


async def test_update_photos_belong_to_the_update_not_the_card(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = (await report(client, u, title="Pothole with photo evidence"))["post"]["id"]
    img = await upload_media(client, u["headers"], helpers.jpeg())
    d = (
        await client.post(
            f"/api/v1/issues/{pid}/updates", json={"body": "Photo today", "media_ids": [img["id"]]}, headers=u["headers"]
        )
    ).json()
    assert len(d["updates"][0]["media"]) == 1 and d["post"]["media"] == []
    assert (await client.get(img["url"])).status_code == 200  # public issue, public photo
    reuse = await client.post(
        f"/api/v1/issues/{pid}/updates", json={"body": "again", "media_ids": [img["id"]]}, headers=u["headers"]
    )
    assert reuse.status_code == 422
    vid = await upload_media(client, u["headers"], helpers.MP4, "video/mp4")
    assert (
        await client.post(f"/api/v1/issues/{pid}/updates", json={"body": "v", "media_ids": [vid["id"]]}, headers=u["headers"])
    ).status_code == 422


async def test_issue_with_photos_and_removed_issue_is_gone(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    img = await upload_media(client, u["headers"], helpers.jpeg())
    d = await report(client, u, title="Photo on the original report", media_ids=[img["id"]])
    assert len(d["post"]["media"]) == 1
    pid = d["post"]["id"]
    assert (await client.delete(f"/api/v1/posts/{pid}", headers=u["headers"])).status_code == 204
    assert (await client.get(f"/api/v1/issues/{pid}")).status_code == 404
    assert (await client.get(f"/api/v1/issues/{pid}/updates")).status_code in (404, 405)


async def test_a_plain_post_is_not_an_issue(client, sms):
    u = await new_phone_user(client, sms)
    p = (await client.post("/api/v1/posts", json={"body": "hello there"}, headers=u["headers"])).json()
    assert (await client.get(f"/api/v1/issues/{p['id']}")).status_code == 404


async def test_similar_issues_are_suggested_within_the_same_area_only(client, sms, geo_data):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pat = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    near = await report(client, kod, title="Cracked zebrafish handpump beside primary school", category="water_supply")
    await report(client, pat, title="Cracked zebrafish handpump beside primary school", category="water_supply")
    r = await client.get(
        "/api/v1/issues/similar",
        params={"title": "Zebrafish handpump cracked beside the primary school", "location_id": geo_data["T-JH"]},
    )
    assert r.status_code == 200
    hits = r.json()
    assert (
        [h["post_id"] for h in hits] == [near["post"]["id"]]
        and hits[0]["similarity"] > 0.25
        and hits[0]["area"].endswith("Jharkhand")
    )
    other = await client.get(
        "/api/v1/issues/similar", params={"title": "Quokka sanctuary fence collapsed", "location_id": geo_data["T-JH"]}
    )
    assert other.json() == []
    wrong_cat = await client.get(
        "/api/v1/issues/similar",
        params={
            "title": "Cracked zebrafish handpump beside primary school",
            "location_id": geo_data["T-JH"],
            "category": "roads",
        },
    )
    assert wrong_cat.json() == []
    assert (
        await client.get("/api/v1/issues/similar", params={"title": "abc", "location_id": geo_data["T-JH"]})
    ).status_code == 422


async def test_reporting_is_rate_limited(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    codes = [
        (
            await client.post(
                "/api/v1/issues",
                json={**BASE, "title": f"Limit test issue number {n}", "body": f"body {n}"},
                headers=u["headers"],
            )
        ).status_code
        for n in range(4)
    ]
    assert codes == [201, 201, 201, 429]
