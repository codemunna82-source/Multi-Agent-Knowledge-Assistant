import sqlalchemy as sa

from tests.conftest import new_phone_user


async def _post(client, u, text, **kw):
    r = await client.post("/api/v1/posts", json={"body": text, **kw}, headers=u["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _walk(client, url, headers=None, limit=2):
    seen, cursor = [], None
    while True:
        r = await client.get(f"{url}?limit={limit}" + (f"&cursor={cursor}" if cursor else ""), headers=headers or {})
        assert r.status_code == 200, r.text
        page = r.json()
        seen += [p["body"] for p in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            return seen


async def test_explore_is_newest_first_with_stable_pagination(client, sms, engine):
    u = await new_phone_user(client, sms)
    ids = [(await _post(client, u, f"explore-test {i}"))["id"] for i in range(5)]
    with engine.begin() as c:  # two posts share a timestamp: ordering must still be total
        for n, pid in enumerate(ids):
            c.execute(
                sa.text(
                    "update posts set created_at = timestamptz '2030-01-01 00:00:00+00' + (:n * interval '1 minute') where id=:i"
                ),
                {"n": [0, 1, 1, 2, 3][n], "i": pid},
            )
    seen = [b for b in await _walk(client, "/api/v1/feed/explore", limit=2) if b.startswith("explore-test")]
    assert len(seen) == 5 and len(set(seen)) == 5
    assert seen[0] == "explore-test 4" and seen[-1] == "explore-test 0"


async def test_explore_hides_private_and_is_open_to_anonymous(client, sms):
    u = await new_phone_user(client, sms)
    await _post(client, u, "visible-xyz")
    await _post(client, u, "hidden-xyz", visibility="private")
    bodies = await _walk(client, "/api/v1/feed/explore", limit=50)
    assert "visible-xyz" in bodies and "hidden-xyz" not in bodies


async def test_location_feed_includes_everything_underneath(client, sms, geo_data):
    village = await new_phone_user(client, sms, geo_data["T-JH-KOD-V1"])
    bihar = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    await _post(client, village, "village-post")
    await _post(client, bihar, "bihar-post")
    district = await _walk(client, f"/api/v1/feed/location/{geo_data['T-JH-KOD']}")
    block = await _walk(client, f"/api/v1/feed/location/{geo_data['T-JH-KOD-B1']}")
    state = await _walk(client, f"/api/v1/feed/location/{geo_data['T-JH']}")
    br = await _walk(client, f"/api/v1/feed/location/{geo_data['T-BR']}")
    assert "village-post" in district and "village-post" in block and "village-post" in state
    assert "bihar-post" not in district and "bihar-post" not in state and "bihar-post" in br
    assert (await client.get("/api/v1/feed/location/00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_home_feed_is_my_district_plus_my_own_posts(client, sms, geo_data):
    me = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    neighbour = await new_phone_user(client, sms, geo_data["T-JH-KOD-V1"])
    far = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    await _post(client, neighbour, "home-neighbour")
    await _post(client, neighbour, "home-neighbour-private", visibility="private")
    await _post(client, far, "home-far")
    await _post(client, me, "home-mine-elsewhere", location_id=geo_data["T-BR-PAT-B1"])
    await _post(client, me, "home-mine-private", visibility="private")
    bodies = await _walk(client, "/api/v1/feed/home", me["headers"], limit=50)
    assert "home-neighbour" in bodies and "home-mine-elsewhere" in bodies and "home-mine-private" in bodies
    assert "home-far" not in bodies and "home-neighbour-private" not in bodies
    assert (await client.get("/api/v1/feed/home")).status_code == 401


async def test_home_feed_without_a_location_shows_only_own_posts(client, sms):
    me = await new_phone_user(client, sms)
    other = await new_phone_user(client, sms)
    await _post(client, me, "lonely-mine")
    await _post(client, other, "lonely-other")
    bodies = await _walk(client, "/api/v1/feed/home", me["headers"], limit=50)
    assert bodies == ["lonely-mine"]


async def test_bad_cursor_and_limits(client):
    assert (await client.get("/api/v1/feed/explore?cursor=garbage")).status_code == 400
    assert (await client.get("/api/v1/feed/explore?limit=0")).status_code == 422
    assert (await client.get("/api/v1/feed/explore?limit=51")).status_code == 422


async def test_feed_query_uses_indexes_not_a_scan_of_everything(client, sms, geo_data, engine):
    """Guard against an accidental sequential scan on the hot path."""
    with engine.connect() as c:
        c.execute(sa.text("set enable_seqscan = off"))
        plan = "\n".join(
            r[0]
            for r in c.execute(
                sa.text(
                    "explain select p.id from posts p where p.deleted_at is null and p.visibility='public' "
                    "order by p.created_at desc, p.id desc limit 21"
                )
            )
        )
    assert "ix_posts_created" in plan
