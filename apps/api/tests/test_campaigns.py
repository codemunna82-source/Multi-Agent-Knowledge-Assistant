import pytest
import sqlalchemy as sa

from app.core.config import get_settings
from tests.conftest import new_phone_user
from tests.test_trending import age, aged_users, trend


@pytest.fixture(autouse=True)
def always_fresh(monkeypatch):
    monkeypatch.setattr(get_settings(), "trend_max_age_seconds", 0)


async def make(client, u, loc, tag, **kw):
    body = {
        "title": f"Campaign for {tag}",
        "description": "We want this fixed together.",
        "hashtag": tag,
        "location_id": loc,
        **kw,
    }
    return await client.post("/api/v1/campaigns", json=body, headers=u["headers"])


async def test_create_campaign_with_issues_and_offices(client, sms, geo_data, reps_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    issue = (
        await client.post(
            "/api/v1/issues",
            json={"title": "Linked issue for a campaign", "category": "roads", "body": "road is broken"},
            headers=u["headers"],
        )
    ).json()["post"]["id"]
    r = await make(
        client,
        u,
        geo_data["T-JH-KOD"],
        "#SafeRoadsKoderma",
        goal_text="Repair the road by March",
        issue_ids=[issue],
        office_ids=[reps_data["Test District Magistrate"]],
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert (
        d["hashtag"] == "SafeRoadsKoderma"
        and d["status"] == "active"
        and d["is_creator"]
        and d["is_member"]
        and d["member_count"] == 1
    )
    assert d["location"]["label"].startswith("Koderma") and d["creator"]["username"] == u["username"]
    assert d["issues"][0]["post_id"] == issue and d["offices"][0]["title"] == "Test District Magistrate"
    assert "not an endorsement" in d["office_note"]
    other = await client.get(f"/api/v1/campaigns/{d['id']}")  # anonymous
    assert other.status_code == 200 and other.json()["is_member"] is False and other.json()["is_creator"] is False
    by_tag = await client.get("/api/v1/campaigns/by-tag/safeRoadsKODERMA")  # case-insensitive, # optional
    assert by_tag.status_code == 200 and by_tag.json()["id"] == d["id"]


async def test_validation_and_unique_hashtags(client, sms, geo_data, reps_data):
    async def fresh():
        return await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])  # a new person each time: creating is rate limited

    u, other = await fresh(), await fresh()
    assert (await make(client, u, geo_data["T-JH-KOD"], "UniqueTagOne")).status_code == 201
    taken = await make(client, other, geo_data["T-JH-KOD"], "uniquetagone")
    assert taken.status_code == 409 and taken.json()["code"] == "hashtag_taken"
    for bad in ("x", "12345", "has space", "bad-dash", "a" * 60):
        assert (await make(client, other, geo_data["T-JH-KOD"], bad)).status_code == 422, bad  # rejected before the rate limiter
    v = await fresh()
    assert (await make(client, v, geo_data["T-IN"], "CountryWide")).status_code == 422
    assert (await make(client, v, "00000000-0000-0000-0000-000000000000", "NoSuchPlace")).status_code == 422
    w = await fresh()
    assert (
        await make(client, w, geo_data["T-JH-KOD"], "BadOffice", office_ids=["00000000-0000-0000-0000-000000000000"])
    ).status_code == 422
    assert (
        await make(client, w, geo_data["T-JH-KOD"], "BadIssue", issue_ids=["00000000-0000-0000-0000-000000000000"])
    ).status_code == 404
    plain = (await client.post("/api/v1/posts", json={"body": "not an issue"}, headers=w["headers"])).json()["id"]
    assert (
        await make(client, (await fresh()), geo_data["T-JH-KOD"], "NotAnIssue", issue_ids=[plain])
    ).status_code == 422  # a plain post is not an issue
    x = await fresh()
    assert (await make(client, x, geo_data["T-JH-KOD"], "Hindi\u0915\u0925\u093e")).status_code == 201  # Devanagari tags are fine
    anon = await client.post(
        "/api/v1/campaigns",
        json={"title": "Anonymous campaign", "description": "x", "hashtag": "AnonTag", "location_id": geo_data["T-JH-KOD"]},
    )
    assert anon.status_code == 401


async def test_creation_is_rate_limited(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    codes = [(await make(client, u, geo_data["T-JH-KOD"], f"RateLimitTag{n}")).status_code for n in range(4)]
    assert codes == [201, 201, 201, 429]


async def test_join_leave_and_creator_rules(client, sms, geo_data):
    creator, member = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"]), await new_phone_user(client, sms)
    cid = (await make(client, creator, geo_data["T-JH-KOD"], "JoinLeaveTag")).json()["id"]
    url = f"/api/v1/campaigns/{cid}/membership"
    assert (await client.put(url, headers=member["headers"])).json() == {"member": True, "member_count": 2}
    assert (await client.put(url, headers=member["headers"])).json()["member_count"] == 2  # idempotent
    assert (await client.get(f"/api/v1/campaigns/{cid}", headers=member["headers"])).json()["is_member"] is True
    assert (await client.delete(url, headers=member["headers"])).json() == {"member": False, "member_count": 1}
    assert (await client.delete(url, headers=creator["headers"])).json()["code"] == "creator_cannot_leave"
    notes = (await client.get("/api/v1/notifications", headers=creator["headers"])).json()["items"]
    assert [n["type"] for n in notes] == ["campaign_join"]
    assert (await client.put(url)).status_code == 401
    assert (
        await client.put("/api/v1/campaigns/00000000-0000-0000-0000-000000000000/membership", headers=member["headers"])
    ).status_code == 404


async def test_only_the_creator_edits_and_concluded_is_final(client, sms, geo_data):
    creator, other = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"]), await new_phone_user(client, sms)
    cid = (await make(client, creator, geo_data["T-JH-KOD"], "EditRulesTag")).json()["id"]
    url = f"/api/v1/campaigns/{cid}"
    assert (await client.patch(url, json={"title": "Hijacked title"}, headers=other["headers"])).status_code == 403
    r = await client.patch(url, json={"description": "Updated plan", "goal_text": "New goal"}, headers=creator["headers"])
    assert r.json()["description"] == "Updated plan" and r.json()["goal_text"] == "New goal"
    assert (
        await client.patch(url, json={"status": "removed"}, headers=creator["headers"])
    ).status_code == 422  # only moderators remove
    assert (await client.patch(url, json={"status": "paused"}, headers=creator["headers"])).json()["status"] == "paused"
    assert (await client.put(f"{url}/membership", headers=other["headers"])).json()["code"] == "campaign_not_active"
    assert (await client.patch(url, json={"status": "active"}, headers=creator["headers"])).json()["status"] == "active"
    assert (await client.patch(url, json={"status": "concluded"}, headers=creator["headers"])).json()["status"] == "concluded"
    assert (await client.patch(url, json={"title": "Reopened title"}, headers=creator["headers"])).json()["code"] == "concluded"


async def test_posts_under_the_tag_form_the_campaign_feed_and_counts(client, sms, geo_data):
    creator = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    cid = (await make(client, creator, geo_data["T-JH-KOD"], "FeedCountTag")).json()["id"]
    await client.post("/api/v1/posts", json={"body": "first #FeedCountTag"}, headers=a["headers"])
    await client.post("/api/v1/posts", json={"body": "second #FeedCountTag"}, headers=a["headers"])
    await client.post("/api/v1/posts", json={"body": "third #feedcounttag"}, headers=b["headers"])
    await client.post("/api/v1/posts", json={"body": "private one #FeedCountTag", "visibility": "private"}, headers=b["headers"])
    await client.post("/api/v1/posts", json={"body": "unrelated post"}, headers=b["headers"])
    feed = (await client.get(f"/api/v1/campaigns/{cid}/posts")).json()["items"]
    assert [p["body"] for p in feed] == ["third #feedcounttag", "second #FeedCountTag", "first #FeedCountTag"]
    mine = (await client.get(f"/api/v1/campaigns/{cid}/posts", headers=b["headers"])).json()["items"]
    assert len(mine) == 4  # their own private post is visible to them only
    d = (await client.get(f"/api/v1/campaigns/{cid}")).json()
    assert d["post_count"] == 3 and d["participant_count"] == 2  # two people, not three posts
    page = (await client.get("/api/v1/campaigns?limit=1")).json()
    assert len(page["items"]) == 1 and page["next_cursor"]


async def test_list_filters_search_and_neutral_ordering(client, sms, geo_data):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pat = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    first = (await make(client, kod, geo_data["T-JH-KOD-B1"], "ListOrderOld")).json()["id"]
    second = (await make(client, pat, geo_data["T-BR-PAT-B1"], "ListOrderBihar")).json()["id"]
    third = (await make(client, kod, geo_data["T-JH-KOD"], "ListOrderNew")).json()["id"]
    for _ in range(3):  # popularity does not change the order
        m = await new_phone_user(client, sms)
        await client.put(f"/api/v1/campaigns/{first}/membership", headers=m["headers"])
    jh = [c["id"] for c in (await client.get(f"/api/v1/campaigns?location_id={geo_data['T-JH']}&limit=50")).json()["items"]]
    assert jh.index(third) < jh.index(first) and second not in jh
    assert [c["id"] for c in (await client.get("/api/v1/campaigns?q=ListOrderBihar")).json()["items"]] == [second]
    await client.patch(f"/api/v1/campaigns/{third}", json={"status": "paused"}, headers=kod["headers"])
    paused = [c["id"] for c in (await client.get("/api/v1/campaigns?status=paused&limit=50")).json()["items"]]
    assert third in paused and first not in paused
    assert (await client.get("/api/v1/campaigns?location_id=00000000-0000-0000-0000-000000000000")).status_code == 404
    assert (await client.get("/api/v1/campaigns?status=removed")).json()["items"] == []  # removed campaigns never list


async def test_removed_campaigns_disappear(client, sms, geo_data, engine):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    cid = (await make(client, u, geo_data["T-JH-KOD"], "RemovedSoon")).json()["id"]
    with engine.begin() as c:
        c.execute(sa.text("update campaigns set status='removed' where id=:i"), {"i": cid})
    assert (await client.get(f"/api/v1/campaigns/{cid}")).status_code == 404
    assert (await client.get("/api/v1/campaigns/by-tag/RemovedSoon")).status_code == 404
    assert (await client.put(f"/api/v1/campaigns/{cid}/membership", headers=u["headers"])).status_code == 404
    assert (await client.get(f"/api/v1/campaigns/{cid}/posts")).status_code == 404


async def test_campaigns_trend_by_distinct_people_not_by_one_person(client, sms, geo_data, engine):
    creator = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    real = (await make(client, creator, geo_data["T-JH-KOD"], "RealCampaignTag")).json()["id"]
    lone = (await make(client, creator, geo_data["T-JH-KOD"], "LoneVoiceTag")).json()["id"]
    crowd = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 2)
    for u in crowd:
        await client.put(f"/api/v1/campaigns/{real}/membership", headers=u["headers"])
        await client.post(
            "/api/v1/posts", json={"body": f"supporting from {u['username']} #RealCampaignTag"}, headers=u["headers"]
        )
    spam = (await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"]]))[0]
    for i in range(8):
        await client.post("/api/v1/posts", json={"body": f"lone voice {i} #LoneVoiceTag"}, headers=spam["headers"])
    with engine.begin() as c:  # spread the activity over the last hours
        c.execute(
            sa.text("update campaign_members set joined_at = now() - (random() * interval '10 hours') where campaign_id=:i"),
            {"i": real},
        )
        c.execute(
            sa.text("update posts set created_at = now() - (random() * interval '10 hours') where body like '%#RealCampaignTag'")
        )
    page = await trend(client, geo_data["T-JH-KOD"], subject="campaign")
    got = {i["campaign_id"]: i for i in page["items"]}
    assert real in got and got[real]["participants"] == 6 and got[real]["hashtag"] == "RealCampaignTag" and got[real]["title"]
    assert lone not in got  # one person posting eight times is one participant
    quiet = await trend(client, geo_data["T-BR-PAT"], subject="campaign")
    assert real not in {i["campaign_id"] for i in quiet["items"]}
    with engine.begin() as c:
        c.execute(sa.text("update campaigns set status='concluded' where id=:i"), {"i": real})
    after = await trend(client, geo_data["T-JH-KOD"], subject="campaign")
    assert real not in {i["campaign_id"] for i in after["items"]}  # only active campaigns trend


def test_age_helper_is_importable():
    assert callable(age)
