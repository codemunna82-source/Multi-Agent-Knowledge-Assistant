import sqlalchemy as sa

from tests import helpers
from tests.conftest import new_phone_user, upload_media


async def test_public_profile_hides_phone_and_never_shows_below_district(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-V1"])  # lives in a village
    r = await client.get(f"/api/v1/users/{u['username']}")
    assert r.status_code == 200
    p = r.json()
    assert p["area"] == "Koderma, Jharkhand"
    blob = r.text
    assert "Markacho" not in blob and "phone" not in blob and "+91" not in blob
    assert (await client.get(f"/api/v1/users/{u['username'].upper()}")).status_code == 200  # case-insensitive


async def test_unknown_or_suspended_users_are_404(client, sms, engine):
    assert (await client.get("/api/v1/users/nobody_here")).status_code == 404
    u = await new_phone_user(client, sms)
    with engine.begin() as c:
        c.execute(
            sa.text("update users set status='suspended' where id = (select user_id from user_profiles where username=:n)"),
            {"n": u["username"]},
        )
    assert (await client.get(f"/api/v1/users/{u['username']}")).status_code == 404
    assert (await client.get(f"/api/v1/users/{u['username']}/posts")).status_code == 404


async def test_user_posts_respect_visibility_and_count_only_public(client, sms):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    for text, vis in (("pub one", "public"), ("pub two", "public"), ("secret", "private")):
        await client.post("/api/v1/posts", json={"body": text, "visibility": vis}, headers=a["headers"])
    others = [x["body"] for x in (await client.get(f"/api/v1/users/{a['username']}/posts", headers=b["headers"])).json()["items"]]
    mine = [x["body"] for x in (await client.get(f"/api/v1/users/{a['username']}/posts", headers=a["headers"])).json()["items"]]
    assert sorted(others) == ["pub one", "pub two"] and sorted(mine) == ["pub one", "pub two", "secret"]
    assert (await client.get(f"/api/v1/users/{a['username']}")).json()["post_count"] == 2


async def test_avatar_must_be_own_clean_image(client, sms):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    mine = await upload_media(client, a["headers"], helpers.jpeg())
    r = await client.patch("/api/v1/me/profile", json={"avatar_media_id": mine["id"]}, headers=a["headers"])
    assert r.status_code == 200 and r.json()["profile"]["avatar_url"]
    shown = (await client.get(f"/api/v1/users/{a['username']}")).json()["avatar_url"]
    assert shown
    theirs = await upload_media(client, b["headers"], helpers.jpeg())
    assert (
        await client.patch("/api/v1/me/profile", json={"avatar_media_id": theirs["id"]}, headers=a["headers"])
    ).status_code == 422
    bad = await upload_media(client, a["headers"], helpers.EXE, "image/jpeg")
    assert (
        await client.patch("/api/v1/me/profile", json={"avatar_media_id": bad["id"]}, headers=a["headers"])
    ).status_code == 422
    vid = await upload_media(client, a["headers"], helpers.MP4, "video/mp4")
    assert (
        await client.patch("/api/v1/me/profile", json={"avatar_media_id": vid["id"]}, headers=a["headers"])
    ).status_code == 422
