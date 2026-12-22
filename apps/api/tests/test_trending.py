import pytest
import sqlalchemy as sa

from app.core.config import get_settings
from tests.conftest import new_phone_user

TAG = "TrendTagAlpha"


@pytest.fixture(autouse=True)
def always_fresh(monkeypatch):
    monkeypatch.setattr(get_settings(), "trend_max_age_seconds", 0)  # recompute on every read in tests


def age(engine, users, days=60):
    with engine.begin() as c:
        for u in users:
            c.execute(
                sa.text(
                    "update users set created_at = now() - make_interval(days => :d) where id=(select user_id from user_profiles where username=:n)"
                ),
                {"d": days, "n": u["username"]},
            )


async def aged_users(client, sms, engine, homes):
    users = [await new_phone_user(client, sms, h) for h in homes]
    age(engine, users)
    return users


async def issue(client, u, title, **kw):
    r = await client.post(
        "/api/v1/issues", json={"title": title, "category": "roads", "body": f"Details for {title}", **kw}, headers=u["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["post"]["id"]


def spread(engine, pid, hours):
    """Moves the engagement rows of a post to the given hours ago (in the order they were created)."""
    with engine.begin() as c:
        for table, key in (("likes", "user_id"), ("reposts", "user_id"), ("comments", "id")):
            ids = [
                r[0] for r in c.execute(sa.text(f"select {key} from {table} where post_id=:p order by created_at"), {"p": pid})
            ]  # noqa: S608
            for i, k in enumerate(ids):
                c.execute(
                    sa.text(f"update {table} set created_at = now() - make_interval(mins => :m) where post_id=:p and {key}=:k"),
                    {"m": int(hours[i % len(hours)] * 60), "p": pid, "k": k},
                )  # noqa: S608


async def like_all(client, pid, users):
    for u in users:
        assert (await client.put(f"/api/v1/posts/{pid}/like", headers=u["headers"])).status_code == 200


async def trend(client, loc, **q):
    params = {"location_id": loc, **q}
    r = await client.get("/api/v1/trending", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def ids(page):
    return [i["post_id"] for i in page["items"]]


async def test_organic_interest_trends_and_shows_its_breakdown(client, sms, geo_data, engine):
    reporter = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = await issue(client, reporter, "Organic trend candidate road")
    fans = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 2)
    await like_all(client, pid, fans)
    for i, u in enumerate(fans[:3]):
        await client.post(f"/api/v1/posts/{pid}/comments", json={"body": f"I see this too {i}"}, headers=u["headers"])
    spread(engine, pid, [1, 2, 3, 5, 8, 11])
    page = await trend(client, geo_data["T-JH-KOD"])
    item = next(i for i in page["items"] if i["post_id"] == pid)
    assert page["formula_version"] == "v1" and page["window_hours"] == 24 and page["scope"] == "Koderma"
    assert (
        item["participants"] == 6
        and item["issue"]["title"] == "Organic trend candidate road"
        and item["area"].startswith("Markacho")
    )
    assert item["breakdown"]["diversity"] == 1.0 and item["rank"] >= 1 and item["score"] > 0
    assert "likes" not in item  # raw like totals are not part of the output


async def test_fresh_accounts_and_one_minute_bursts_do_not_beat_real_interest(client, sms, geo_data, engine):
    reporter = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    real = await issue(client, reporter, "Real interest water supply")
    burst = await issue(client, reporter, "Burst of aged accounts power cut")
    sock = await issue(client, reporter, "Sockpuppet fresh accounts drain")
    crowd = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 3)
    for u in crowd[:6]:
        await client.post(
            f"/api/v1/posts/{real}/comments", json={"body": f"real comment by {u['username']}"}, headers=u["headers"]
        )
    await like_all(client, real, crowd[6:])
    await like_all(client, burst, crowd)  # same people, all within one minute, one place after another
    new_accounts = [await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"]) for _ in range(9)]  # not aged
    await like_all(client, sock, new_accounts)
    spread(engine, real, [1, 3, 5, 8, 10, 13, 16, 19, 21])
    spread(engine, burst, [0.2])
    page = await trend(client, geo_data["T-JH-KOD"])
    assert sock not in ids(page)  # brand new accounts do not qualify at all
    assert real in ids(page)
    if burst in ids(page):
        assert ids(page).index(real) < ids(page).index(burst)
        b = next(i for i in page["items"] if i["post_id"] == burst)
        assert b["breakdown"]["burst"] < 1.0


async def test_the_authors_own_engagement_does_not_count(client, sms, geo_data, engine):
    reporter = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    age(engine, [reporter])
    pid = await issue(client, reporter, "Author cannot boost own issue")
    for i in range(8):
        await client.post(f"/api/v1/posts/{pid}/comments", json={"body": f"me again {i}"}, headers=reporter["headers"])
    assert pid not in ids(await trend(client, geo_data["T-JH-KOD"]))


async def test_scopes_and_closed_issues(client, sms, geo_data, engine):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = await issue(client, kod, "Scope check for Koderma issue")
    fans = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 2)
    for u in fans:
        await client.post(f"/api/v1/posts/{pid}/comments", json={"body": f"comment from {u['username']}"}, headers=u["headers"])
    spread(engine, pid, [1, 2, 3, 4, 5, 6])
    assert pid in ids(await trend(client, geo_data["T-JH-KOD"]))
    assert pid in ids(await trend(client, geo_data["T-JH"]))
    assert pid in ids(await trend(client, geo_data["T-JH-KOD-B1"]))
    assert pid not in ids(await trend(client, geo_data["T-BR-PAT"]))  # another district
    default = (await client.get("/api/v1/trending")).json()  # India when no area is given
    assert pid in ids(default) and default["scope"] == "India"
    assert pid in ids(await trend(client, geo_data["T-JH-KOD"], window_hours=168))
    await client.post(
        f"/api/v1/issues/{pid}/updates", json={"body": "All fixed", "new_status": "resolved"}, headers=kod["headers"]
    )
    assert pid not in ids(await trend(client, geo_data["T-JH-KOD"]))  # resolved issues leave the list


async def test_verified_evidence_adds_the_bonus(client, sms, geo_data, engine):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = await issue(client, kod, "Evidence bonus check issue")
    fans = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 2)
    for u in fans:
        await client.post(f"/api/v1/posts/{pid}/comments", json={"body": f"c {u['username']}"}, headers=u["headers"])
    spread(engine, pid, [1, 2, 3, 4, 5, 6])
    before = next(i for i in (await trend(client, geo_data["T-JH-KOD"]))["items"] if i["post_id"] == pid)
    assert before["breakdown"]["evidence"] == 1.0
    rev = await new_phone_user(client, sms)
    with engine.begin() as c:
        c.execute(
            sa.text("update users set role='content_moderator' where id=(select user_id from user_profiles where username=:n)"),
            {"n": rev["username"]},
        )
    r = await client.post(
        f"/api/v1/issues/{pid}/updates", json={"body": "Checked on site", "claim_type": "verified_fact"}, headers=rev["headers"]
    )
    assert r.status_code == 201
    after = next(i for i in (await trend(client, geo_data["T-JH-KOD"]))["items"] if i["post_id"] == pid)
    assert after["breakdown"]["evidence"] == 1.25 and after["score"] > before["score"]


async def test_hashtags_trend_by_distinct_authors(client, sms, geo_data, engine):
    authors = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 2)
    for u in authors:
        await client.post(
            "/api/v1/posts",
            json={"body": f"voice from {u['username']} #{TAG}", "location_id": geo_data["T-JH-KOD"]},
            headers=u["headers"],
        )
    spammer = (await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"]]))[0]
    for i in range(6):
        await client.post(
            "/api/v1/posts",
            json={"body": f"spam post {i} #TrendTagSpam", "location_id": geo_data["T-JH-KOD"]},
            headers=spammer["headers"],
        )
    page = await trend(client, geo_data["T-JH-KOD"], subject="hashtag")
    tags = {i["hashtag"]: i for i in page["items"]}
    assert TAG in tags and tags[TAG]["participants"] == 6
    assert "TrendTagSpam" not in tags  # one person posting six times is one participant


async def test_snapshots_are_stored_and_empty_results_are_remembered(client, sms, geo_data, engine, monkeypatch):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = await issue(client, kod, "Snapshot history issue")
    fans = await aged_users(client, sms, engine, [geo_data["T-JH-KOD-B1"], geo_data["T-BR-PAT-B1"], geo_data["T-JH-KOD"]] * 2)
    for u in fans:
        await client.post(f"/api/v1/posts/{pid}/comments", json={"body": f"snap {u['username']}"}, headers=u["headers"])
    spread(engine, pid, [1, 2, 3, 4, 5, 6])
    await trend(client, geo_data["T-JH-KOD"])
    await trend(client, geo_data["T-JH-KOD"])
    with engine.connect() as c:
        rows = c.execute(
            sa.text(
                "select count(*), min(formula_version), bool_and(breakdown is not null) from trend_snapshots where subject_id=:p"
            ),
            {"p": pid},
        ).one()
    assert rows[0] >= 2 and rows[1] == "v1" and rows[2]  # history is kept, not overwritten
    # a quiet area: an empty answer is recorded once and reused while fresh
    monkeypatch.setattr(get_settings(), "trend_max_age_seconds", 900)
    quiet = geo_data["T-BR-PAT-B1"]
    first = await trend(client, quiet, subject="hashtag")
    second = await trend(client, quiet, subject="hashtag")
    assert first["items"] == [] and first["computed_at"] == second["computed_at"]


async def test_validation_and_methodology(client, geo_data):
    assert (await client.get("/api/v1/trending?window_hours=5")).json()["code"] == "invalid_window"
    assert (await client.get("/api/v1/trending?location_id=00000000-0000-0000-0000-000000000000")).status_code == 404
    assert (await client.get("/api/v1/trending?subject=person")).status_code == 422
    m = (await client.get("/api/v1/trending/methodology")).json()
    assert m["formula_version"] == "v1" and m["windows_hours"] == [24, 168] and len(m["factors"]) == 7
    assert "Total likes by themselves" in m["not_used"] and m["constants"]["like_only_weight"] == 0.5


async def test_engagement_log_records_where_it_happened(client, sms, geo_data, engine):
    a = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    b = await new_phone_user(client, sms)
    pid = (await client.post("/api/v1/posts", json={"body": "log me please"}, headers=a["headers"])).json()["id"]
    await client.put(f"/api/v1/posts/{pid}/like", headers=b["headers"])
    await client.post(f"/api/v1/posts/{pid}/comments", json={"body": "noted"}, headers=b["headers"])
    await client.put(f"/api/v1/posts/{pid}/repost", headers=b["headers"])
    await client.delete(f"/api/v1/posts/{pid}/like", headers=b["headers"])  # undoing does not erase the log
    with engine.connect() as c:
        rows = c.execute(
            sa.text(
                "select event_type, district_id is not null from engagement_events where target_post_id=:p order by event_type"
            ),
            {"p": pid},
        ).all()
    assert [r[0] for r in rows] == ["comment", "like", "repost"] and all(r[1] for r in rows)
