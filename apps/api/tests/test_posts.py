import sqlalchemy as sa

from tests import helpers
from tests.conftest import new_phone_user, upload_media


def body(text, **kw):
    return {"body": text, **kw}


async def test_post_defaults_to_home_area_and_reports_its_label(client, sms, geo_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    r = await client.post("/api/v1/posts", json=body("Road work stopped for months"), headers=u["headers"])
    assert r.status_code == 201
    p = r.json()
    assert p["location"]["label"] == "Markacho, Koderma Sadar, Koderma, North Chotanagpur, Jharkhand"
    assert p["location"]["level"] == "block" and p["is_mine"] and p["author"]["username"] == u["username"]
    assert p["claim_type"] == "opinion" and p["visibility"] == "public" and p["language"] == "en"


async def test_post_stores_hashtags_and_mentions(client, sms, geo_data):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    r = await client.post(
        "/api/v1/posts", json=body(f"सड़क बनाओ #मरकच्चो #FixRoads cc @{b['username']} @nobody_here"), headers=a["headers"]
    )
    p = r.json()
    assert sorted(p["hashtags"]) == sorted(["मरकच्चो", "FixRoads"]) and p["mentions"] == [b["username"]] and p["language"] == "hi"


async def test_profile_is_required_to_post(client, sms, phone):
    from tests.conftest import login

    ok = await login(client, sms, phone)
    r = await client.post("/api/v1/posts", json=body("hello"), headers=ok["headers"])
    assert r.status_code == 409 and r.json()["code"] == "profile_required"
    assert (await client.post("/api/v1/posts", json=body("hello"))).status_code == 401


async def test_users_cannot_award_themselves_verified_fact(client, sms):
    u = await new_phone_user(client, sms)
    r = await client.post("/api/v1/posts", json=body("It is a fact", claim_type="verified_fact"), headers=u["headers"])
    assert r.status_code == 422
    ok = await client.post("/api/v1/posts", json=body("Officials took money", claim_type="user_allegation"), headers=u["headers"])
    assert ok.status_code == 201 and ok.json()["claim_type"] == "user_allegation"


async def test_validation_rules(client, sms, geo_data):
    u = await new_phone_user(client, sms)
    h = u["headers"]
    assert (await client.post("/api/v1/posts", json=body("   \n "), headers=h)).status_code == 422
    r = await client.post("/api/v1/posts", json=body("x" * 1001), headers=h)
    assert r.status_code == 422 and r.json()["code"] == "post_too_long"
    assert (await client.post("/api/v1/posts", json=body("ok", visibility="everyone"), headers=h)).status_code == 422
    assert (await client.post("/api/v1/posts", json=body("ok", location_id=geo_data["T-IN"]), headers=h)).status_code == 422
    r = await client.post("/api/v1/posts", json=body(" ".join(f"#t{i}x" for i in range(11))), headers=h)
    assert r.status_code == 422 and r.json()["code"] == "too_many_hashtags"


async def test_double_tap_duplicate_is_rejected(client, sms):
    u = await new_phone_user(client, sms)
    assert (await client.post("/api/v1/posts", json=body("same words"), headers=u["headers"])).status_code == 201
    r = await client.post("/api/v1/posts", json=body("same words"), headers=u["headers"])
    assert r.status_code == 409 and r.json()["code"] == "duplicate_post"


async def test_posting_is_rate_limited(client, sms):
    u = await new_phone_user(client, sms)
    codes = [
        (await client.post("/api/v1/posts", json=body(f"post number {i}"), headers=u["headers"])).status_code for i in range(22)
    ]
    assert codes[:20] == [201] * 20 and codes[20] == 429


async def test_private_posts_are_invisible_to_everyone_else(client, sms):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    p = (await client.post("/api/v1/posts", json=body("my diary", visibility="private"), headers=a["headers"])).json()
    assert (await client.get(f"/api/v1/posts/{p['id']}", headers=a["headers"])).status_code == 200
    assert (await client.get(f"/api/v1/posts/{p['id']}", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/v1/posts/{p['id']}")).status_code == 404
    f = (await client.post("/api/v1/posts", json=body("followers only", visibility="followers"), headers=a["headers"])).json()
    assert (
        await client.get(f"/api/v1/posts/{f['id']}", headers=b["headers"])
    ).status_code == 404  # fails closed until follows exist


async def test_only_author_can_delete_and_deleted_posts_vanish(client, sms):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    p = (await client.post("/api/v1/posts", json=body("to be removed"), headers=a["headers"])).json()
    assert (await client.delete(f"/api/v1/posts/{p['id']}", headers=b["headers"])).status_code == 404
    assert (await client.delete(f"/api/v1/posts/{p['id']}", headers=a["headers"])).status_code == 204
    assert (await client.get(f"/api/v1/posts/{p['id']}")).status_code == 404
    assert (await client.delete(f"/api/v1/posts/{p['id']}", headers=a["headers"])).status_code == 404


async def test_post_with_media_and_attachment_rules(client, sms):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    img = await upload_media(client, a["headers"], helpers.jpeg())
    r = await client.post("/api/v1/posts", json=body("with photo", media_ids=[img["id"]]), headers=a["headers"])
    assert r.status_code == 201 and len(r.json()["media"]) == 1 and r.json()["media"][0]["url"]
    # already used
    assert (
        await client.post("/api/v1/posts", json=body("again", media_ids=[img["id"]]), headers=a["headers"])
    ).status_code == 422
    # someone else's file
    theirs = await upload_media(client, b["headers"], helpers.jpeg())
    assert (
        await client.post("/api/v1/posts", json=body("stolen", media_ids=[theirs["id"]]), headers=a["headers"])
    ).status_code == 422
    # rejected file
    bad = await upload_media(client, a["headers"], helpers.EXE, "image/jpeg")
    r = await client.post("/api/v1/posts", json=body("bad", media_ids=[bad["id"]]), headers=a["headers"])
    assert r.status_code == 422 and r.json()["code"] == "media_not_ready"
    # not yet processed
    up = (
        await client.post("/api/v1/media/uploads", json={"mime_type": "image/jpeg", "size_bytes": 500}, headers=a["headers"])
    ).json()
    r = await client.post("/api/v1/posts", json=body("early", media_ids=[up["id"]]), headers=a["headers"])
    assert r.status_code == 422
    # limits: 5 images, and a video mixed with an image
    assert (
        await client.post("/api/v1/posts", json=body("many", media_ids=[img["id"]] * 5), headers=a["headers"])
    ).status_code == 422
    vid = await upload_media(client, a["headers"], helpers.MP4, "video/mp4")
    pic = await upload_media(client, a["headers"], helpers.jpeg())
    assert (
        await client.post("/api/v1/posts", json=body("mixed", media_ids=[vid["id"], pic["id"]]), headers=a["headers"])
    ).status_code == 422


async def test_attached_media_is_public_only_through_a_public_post(client, sms):
    a = await new_phone_user(client, sms)
    img = await upload_media(client, a["headers"], helpers.jpeg())
    p = (await client.post("/api/v1/posts", json=body("public photo", media_ids=[img["id"]]), headers=a["headers"])).json()
    assert (await client.get(img["url"])).status_code == 200  # anonymous can see it via the public post
    await client.delete(f"/api/v1/posts/{p['id']}", headers=a["headers"])
    assert (await client.get(img["url"])).status_code == 404
    img2 = await upload_media(client, a["headers"], helpers.jpeg())
    await client.post(
        "/api/v1/posts", json=body("private photo", visibility="private", media_ids=[img2["id"]]), headers=a["headers"]
    )
    assert (await client.get(img2["url"])).status_code == 404
    assert (await client.get(img2["url"], headers=a["headers"])).status_code == 200


async def test_html_in_posts_is_stored_as_inert_text(client, sms):
    u = await new_phone_user(client, sms)
    p = (
        await client.post("/api/v1/posts", json=body("<img src=x onerror=alert(1)> <script>x</script>"), headers=u["headers"])
    ).json()
    assert p["body"] == "<img src=x onerror=alert(1)> <script>x</script>"  # stored verbatim; the web app renders text, never HTML


def _set_time(engine, post_id, ts):
    with engine.begin() as c:
        c.execute(sa.text("update posts set created_at = :t where id = :i"), {"t": ts, "i": post_id})
