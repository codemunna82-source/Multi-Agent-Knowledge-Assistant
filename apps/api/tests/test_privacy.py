import json
import uuid

import sqlalchemy as sa

from tests.conftest import make_member, new_phone_user, upload_media
from tests.test_moderation import act, find, promote, report, staff

KOD = "T-JH-KOD-B1"


def rand_phone() -> str:
    return f"{7_000_000_000 + (uuid.uuid4().int % 2_999_999_999)}"


async def test_export_is_complete_private_to_you_and_rate_limited(client, sms, geo_data, engine):
    u = await new_phone_user(client, sms, geo_data[KOD])
    other = await new_phone_user(client, sms, geo_data[KOD])
    secret = (
        await client.post(
            "/api/v1/posts", json={"body": "my private note about the well", "visibility": "private"}, headers=u["headers"]
        )
    ).json()["id"]
    issue = await client.post(
        "/api/v1/issues",
        json={
            "title": "Export test issue here",
            "category": "roads",
            "body": "road body",
            "latitude": 24.4672,
            "longitude": 85.5917,
        },
        headers=u["headers"],
    )
    assert issue.status_code == 201, issue.text
    await client.put(f"/api/v1/posts/{issue.json()['post']['id']}/like", headers=other["headers"])
    await client.post("/api/v1/posts", json={"body": "someone else's post"}, headers=other["headers"])
    assert (await client.get("/api/v1/me/export")).status_code == 401
    r = await client.get("/api/v1/me/export", headers=u["headers"])
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    d = json.loads(r.text)
    assert d["profile"]["username"] == u["username"] and d["account"]["phone"].startswith("+91")
    bodies = {p["body"] for p in d["posts"]}
    assert "my private note about the well" in bodies and "someone else's post" not in bodies
    iss = [p for p in d["posts"] if p.get("issue")][0]["issue"]
    assert (
        iss["title"] == "Export test issue here" and abs(iss["exact_point"]["latitude"] - 24.4672) < 1e-4
    )  # your own exact point is yours to see
    assert d["consents"] and "token" not in r.text.lower().replace("notice", "")
    assert secret in {p["id"] for p in d["posts"]}
    assert (await client.get("/api/v1/me/export", headers=u["headers"])).status_code == 200
    assert (await client.get("/api/v1/me/export", headers=u["headers"])).status_code == 200
    assert (await client.get("/api/v1/me/export", headers=u["headers"])).status_code == 429
    with engine.connect() as c:
        assert (
            c.execute(
                sa.text(
                    "select count(*) from audit_logs where action='privacy.export' and actor_id=(select user_id from user_profiles where username=:n)"
                ),
                {"n": u["username"]},
            ).scalar()
            == 3
        )


async def test_erasure_removes_personal_data_and_keeps_the_rest_consistent(client, sms, geo_data, engine):
    phone = rand_phone()
    me = await make_member(client, sms, phone, geo_data[KOD], username="erase_me_now")
    other = await new_phone_user(client, sms, geo_data[KOD])
    mine = (await client.post("/api/v1/posts", json={"body": "my post that will be erased"}, headers=me["headers"])).json()["id"]
    issue = (
        await client.post(
            "/api/v1/issues",
            json={
                "title": "Erase test issue title",
                "category": "roads",
                "body": "my words",
                "latitude": 24.4672,
                "longitude": 85.5917,
            },
            headers=me["headers"],
        )
    ).json()["post"]["id"]
    theirs = (await client.post("/api/v1/posts", json={"body": "a post by somebody else"}, headers=other["headers"])).json()["id"]
    await client.put(f"/api/v1/posts/{theirs}/like", headers=me["headers"])
    await client.put(f"/api/v1/posts/{theirs}/repost", headers=me["headers"])
    await client.post(f"/api/v1/posts/{theirs}/comments", json={"body": "my comment on their post"}, headers=me["headers"])
    await client.put(f"/api/v1/follows/user/{other['username']}", headers=me["headers"])
    media = await upload_media(client, me["headers"], _jpeg())
    with engine.begin() as c:
        c.execute(
            sa.text(
                "insert into connected_social_accounts (id, user_id, platform, external_id, handle, token_ciphertext) values (gen_random_uuid(), (select user_id from user_profiles where username='erase_me_now'), 'x', 'x1', 'me', '\\x01'::bytea)"
            )
        )
    before = (await client.get(f"/api/v1/posts/{theirs}")).json()
    assert before["counts"]["likes"] == 1 and before["counts"]["comments"] == 1 and before["counts"]["reposts"] == 1

    assert (await client.post("/api/v1/me/delete", json={"confirm": "yes"}, headers=me["headers"])).status_code == 422
    assert (await client.post("/api/v1/me/delete", json={}, headers=me["headers"])).status_code == 422
    assert (await client.get("/api/v1/me", headers=me["headers"])).status_code == 200  # nothing happened yet
    assert (await client.post("/api/v1/me/delete", json={"confirm": "DELETE"}, headers=me["headers"])).status_code == 204

    assert (await client.get("/api/v1/me", headers=me["headers"])).status_code == 401
    for pid in (mine, issue):
        assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 404
    assert (await client.get("/api/v1/users/erase_me_now")).status_code == 404
    after = (await client.get(f"/api/v1/posts/{theirs}")).json()
    assert after["counts"] == {**after["counts"], "likes": 0, "comments": 0, "reposts": 0}
    with engine.connect() as c:
        u = c.execute(
            sa.text(
                "select phone_e164, email, status, deleted_at is not null from users where id=(select user_id from user_profiles where display_name='Deleted user' and username like 'deleted-%' order by updated_at desc limit 1)"
            )
        ).first()
        assert u[0] is None and u[1] is None and u[2] == "deleted" and u[3]
        row = c.execute(
            sa.text(
                "select i.title, i.locality_text, i.gps is null, p.body from issues i join posts p on p.id=i.post_id where i.post_id=:i"
            ),
            {"i": issue},
        ).one()
        assert row == ("[deleted]", None, True, "[deleted]")
        assert c.execute(sa.text("select count(*) from media_assets where id=:m"), {"m": media["id"]}).scalar() == 0
        assert (
            c.execute(
                sa.text("select count(*) from follows where target_id=(select user_id from user_profiles where username=:n)"),
                {"n": other["username"]},
            ).scalar()
            == 0
        )
        assert (
            c.execute(
                sa.text("select count(*) from connected_social_accounts where external_id='x1' and token_ciphertext is not null")
            ).scalar()
            == 0
        )
        assert c.execute(sa.text("select count(*) from audit_logs where action='privacy.erase'")).scalar() >= 1
    # the phone number and username can be used again by a brand-new account
    again = await make_member(client, sms, phone, None, username="erase_me_now")
    assert (await client.get("/api/v1/me", headers=again["headers"])).status_code == 200
    assert (await client.get("/api/v1/me/export", headers=again["headers"])).json()["posts"] == []


async def test_moderation_record_survives_erasure(client, sms, geo_data, engine):
    author, rep = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    pid = (
        await client.post(
            "/api/v1/posts", json={"body": "post that is removed and then its author leaves"}, headers=author["headers"]
        )
    ).json()["id"]
    await report(client, rep, pid)
    await act(client, mod, (await find(client, mod, pid))[0]["id"], "remove")
    assert (await client.post("/api/v1/me/delete", json={"confirm": "DELETE"}, headers=author["headers"])).status_code == 204
    with engine.connect() as c:
        assert c.execute(sa.text("select count(*) from moderation_actions where target_id=:p"), {"p": pid}).scalar() == 1
    promote(engine, mod["username"], "content_moderator")


def _jpeg() -> bytes:
    import io

    from PIL import Image

    b = io.BytesIO()
    Image.new("RGB", (40, 40), (200, 30, 30)).save(b, "JPEG")
    return b.getvalue()


async def test_make_admin_script_promotes_an_active_account_and_audits_it(client, sms, engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from scripts.make_admin import promote
    from tests.conftest import TEST_URL

    u = await new_phone_user(client, sms)
    with engine.connect() as c:
        row = c.execute(
            sa.text("select u.id, u.phone_e164 from users u join user_profiles p on p.user_id=u.id where p.username=:n"),
            {"n": u["username"]},
        ).one()
    aeng = create_async_engine(TEST_URL)
    async with async_sessionmaker(aeng, expire_on_commit=False)() as session:
        assert "sign in once" in await promote(session, "+910000000000")
        assert "now super_admin" in await promote(session, row.phone_e164)
    await aeng.dispose()
    with engine.connect() as c:
        role = c.execute(sa.text("select role from users where id=:i"), {"i": row.id}).scalar()
        audited = c.execute(
            sa.text("select count(*) from audit_logs where action='admin.bootstrap' and target_id=:i"), {"i": row.id}
        ).scalar()
    assert role == "super_admin" and audited == 1
