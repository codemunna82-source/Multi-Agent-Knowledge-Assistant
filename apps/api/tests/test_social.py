import asyncio

import sqlalchemy as sa

from tests.conftest import new_phone_user


async def post(client, u, text, **kw):
    r = await client.post("/api/v1/posts", json={"body": text, **kw}, headers=u["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def explore_item(client, headers, pid):
    r = await client.get(f"/api/v1/posts/{pid}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ likes
async def test_like_is_idempotent_and_counts_exactly(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    pid = (await post(client, a, "like me please"))["id"]
    url = f"/api/v1/posts/{pid}/like"
    first = await client.put(url, headers=b["headers"])
    assert first.status_code == 200 and first.json()["liked"] is True and first.json()["like_count"] == 1
    again = await client.put(url, headers=b["headers"])
    assert again.json()["like_count"] == 1  # a double tap does not double count
    seen = await explore_item(client, b["headers"], pid)
    assert seen["counts"]["likes"] == 1 and seen["viewer"]["liked"] is True
    assert (await explore_item(client, None or {}, pid))["viewer"]["liked"] is False
    gone = await client.delete(url, headers=b["headers"])
    assert gone.json()["like_count"] == 0 and gone.json()["liked"] is False
    assert (await client.delete(url, headers=b["headers"])).json()["like_count"] == 0  # never goes negative


async def test_self_engagement_and_hidden_posts_are_refused(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    mine = (await post(client, a, "my own post"))["id"]
    for verb in ("like", "repost"):
        r = await client.put(f"/api/v1/posts/{mine}/{verb}", headers=a["headers"])
        assert r.status_code == 422 and r.json()["code"] == "own_post"
    secret = (await post(client, a, "private thought", visibility="private"))["id"]
    for verb in ("like", "repost", "bookmark"):
        assert (await client.put(f"/api/v1/posts/{secret}/{verb}", headers=b["headers"])).status_code == 404
    assert (await client.put(f"/api/v1/posts/{mine}/like")).status_code == 401


async def test_many_people_liking_at_once_counts_every_like(client, sms):
    author = await new_phone_user(client, sms)
    pid = (await post(client, author, "race condition check"))["id"]
    fans = [await new_phone_user(client, sms) for _ in range(8)]
    res = await asyncio.gather(*(client.put(f"/api/v1/posts/{pid}/like", headers=f["headers"]) for f in fans))
    assert all(r.status_code == 200 for r in res)
    assert (await explore_item(client, {}, pid))["counts"]["likes"] == 8


async def test_repost_rules_and_bookmarks(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    pid = (await post(client, a, "worth sharing"))["id"]
    r = await client.put(f"/api/v1/posts/{pid}/repost", headers=b["headers"])
    assert r.json()["reposted"] is True and r.json()["repost_count"] == 1
    assert (await client.put(f"/api/v1/posts/{pid}/repost", headers=b["headers"])).json()["repost_count"] == 1
    assert (await client.delete(f"/api/v1/posts/{pid}/repost", headers=b["headers"])).json()["repost_count"] == 0
    # saved posts are private to the saver, newest first, and vanish when the post does
    other = (await post(client, a, "also worth saving"))["id"]
    await client.put(f"/api/v1/posts/{pid}/bookmark", headers=b["headers"])
    await client.put(f"/api/v1/posts/{other}/bookmark", headers=b["headers"])
    saved = (await client.get("/api/v1/me/bookmarks", headers=b["headers"])).json()["items"]
    assert [p["id"] for p in saved] == [other, pid] and all(p["viewer"]["bookmarked"] for p in saved)
    assert (await client.get("/api/v1/me/bookmarks", headers=a["headers"])).json()["items"] == []
    await client.delete(f"/api/v1/posts/{other}", headers=a["headers"])
    assert [p["id"] for p in (await client.get("/api/v1/me/bookmarks", headers=b["headers"])).json()["items"]] == [pid]
    assert (await client.get("/api/v1/me/bookmarks")).status_code == 401


# ------------------------------------------------------------------ comments
async def test_comments_replies_pagination_and_counts(client, sms):
    a, b, c = [await new_phone_user(client, sms) for _ in range(3)]
    pid = (await post(client, a, "discuss this"))["id"]
    url = f"/api/v1/posts/{pid}/comments"
    first = (await client.post(url, json={"body": "first!"}, headers=b["headers"])).json()
    second = (await client.post(url, json={"body": "second one"}, headers=c["headers"])).json()
    reply = (await client.post(url, json={"body": "replying", "parent_id": first["id"]}, headers=a["headers"])).json()
    deep = (await client.post(url, json={"body": "reply to reply", "parent_id": reply["id"]}, headers=c["headers"])).json()
    assert reply["parent_id"] == first["id"] and deep["parent_id"] == first["id"]  # one level deep
    top = (await client.get(f"{url}?limit=1")).json()
    assert [x["body"] for x in top["items"]] == ["first!"] and top["items"][0]["reply_count"] == 2 and top["next_cursor"]
    nxt = (await client.get(f"{url}?limit=1&cursor={top['next_cursor']}")).json()
    assert [x["body"] for x in nxt["items"]] == ["second one"] and nxt["next_cursor"] is None
    replies = (await client.get(f"{url}?parent_id={first['id']}")).json()["items"]
    assert [x["body"] for x in replies] == ["replying", "reply to reply"]
    assert (await explore_item(client, {}, pid))["counts"]["comments"] == 4
    assert second["is_mine"] is True
    assert (await client.get(f"{url}?cursor=junk")).status_code == 400


async def test_comment_validation_and_privacy(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    pid = (await post(client, a, "comment rules"))["id"]
    other = (await post(client, a, "a different post"))["id"]
    url = f"/api/v1/posts/{pid}/comments"
    assert (await client.post(url, json={"body": "x" * 1001}, headers=b["headers"])).json()["code"] == "comment_too_long"
    assert (await client.post(url, json={"body": "  "}, headers=b["headers"])).status_code in (422,)
    assert (await client.post(url, json={"body": "hi"})).status_code == 401
    assert (await client.post(url, json={"body": "same"}, headers=b["headers"])).status_code == 201
    assert (await client.post(url, json={"body": "same"}, headers=b["headers"])).status_code == 409
    c_other = (await client.post(f"/api/v1/posts/{other}/comments", json={"body": "elsewhere"}, headers=b["headers"])).json()
    assert (
        await client.post(url, json={"body": "wrong parent", "parent_id": c_other["id"]}, headers=b["headers"])
    ).status_code == 404
    secret = (await post(client, a, "hidden post", visibility="private"))["id"]
    assert (await client.post(f"/api/v1/posts/{secret}/comments", json={"body": "peek"}, headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/v1/posts/{secret}/comments")).status_code == 404


async def test_deleting_comments(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    pid = (await post(client, a, "delete tests"))["id"]
    url = f"/api/v1/posts/{pid}/comments"
    top = (await client.post(url, json={"body": "top comment"}, headers=b["headers"])).json()
    await client.post(url, json={"body": "a reply", "parent_id": top["id"]}, headers=a["headers"])
    await client.post(url, json={"body": "another top"}, headers=a["headers"])
    assert (await explore_item(client, {}, pid))["counts"]["comments"] == 3
    assert (await client.delete(f"/api/v1/comments/{top['id']}", headers=a["headers"])).status_code == 404  # not theirs
    assert (await client.delete(f"/api/v1/comments/{top['id']}", headers=b["headers"])).status_code == 204
    assert (await explore_item(client, {}, pid))["counts"]["comments"] == 1  # the reply went with it
    assert [x["body"] for x in (await client.get(url)).json()["items"]] == ["another top"]
    assert (await client.get(f"{url}?parent_id={top['id']}")).status_code == 404
    assert (await client.delete(f"/api/v1/comments/{top['id']}", headers=b["headers"])).status_code == 404


# ------------------------------------------------------------------ notifications
async def test_notifications_are_quiet_about_your_own_actions_and_do_not_repeat(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    pid = (await post(client, a, f"notify me about @{b['username']}"))["id"]
    await client.put(f"/api/v1/posts/{pid}/like", headers=b["headers"])
    await client.delete(f"/api/v1/posts/{pid}/like", headers=b["headers"])
    await client.put(f"/api/v1/posts/{pid}/like", headers=b["headers"])  # like, unlike, like: one notification
    await client.post(f"/api/v1/posts/{pid}/comments", json={"body": "nice one"}, headers=b["headers"])
    await client.post(f"/api/v1/posts/{pid}/comments", json={"body": "talking to myself"}, headers=a["headers"])
    got = (await client.get("/api/v1/notifications", headers=a["headers"])).json()["items"]
    assert sorted(n["type"] for n in got) == ["comment", "like"]
    assert all(n["actor"]["username"] == b["username"] and n["read"] is False for n in got)
    assert next(n for n in got if n["type"] == "comment")["snippet"] == "nice one"
    assert (await client.get("/api/v1/notifications/unread-count", headers=a["headers"])).json() == {"count": 2}
    assert (await client.get("/api/v1/notifications/unread-count", headers=b["headers"])).json() == {"count": 0}
    await client.post("/api/v1/notifications/read", json={"ids": [got[0]["id"]]}, headers=a["headers"])
    assert (await client.get("/api/v1/notifications/unread-count", headers=a["headers"])).json() == {"count": 1}
    # someone else's notification ids do nothing
    await client.post("/api/v1/notifications/read", json={"ids": [got[1]["id"]]}, headers=b["headers"])
    assert (await client.get("/api/v1/notifications/unread-count", headers=a["headers"])).json() == {"count": 1}
    await client.post("/api/v1/notifications/read", json={}, headers=a["headers"])
    assert (await client.get("/api/v1/notifications/unread-count", headers=a["headers"])).json() == {"count": 0}
    assert (await client.get("/api/v1/notifications")).status_code == 401


# ------------------------------------------------------------------ follows
async def test_follow_user_counts_and_listing(client, sms):
    a, b = await new_phone_user(client, sms), await new_phone_user(client, sms)
    url = f"/api/v1/follows/user/{a['username']}"
    assert (await client.put(url, headers=b["headers"])).json() == {"following": True}
    assert (await client.put(url, headers=b["headers"])).json() == {"following": True}  # idempotent
    prof = (await client.get(f"/api/v1/users/{a['username']}", headers=b["headers"])).json()
    assert prof["follower_count"] == 1 and prof["is_following"] is True and prof["following_count"] == 0
    assert (await client.get(f"/api/v1/users/{a['username']}")).json()["is_following"] is False
    assert (await client.get(f"/api/v1/users/{b['username']}")).json()["following_count"] == 1
    items = (await client.get("/api/v1/me/following", headers=b["headers"])).json()
    assert items[0]["type"] == "user" and items[0]["username"] == a["username"]
    notes = (await client.get("/api/v1/notifications", headers=a["headers"])).json()["items"]
    assert [n["type"] for n in notes] == ["follow"]
    assert (await client.delete(url, headers=b["headers"])).json() == {"following": False}
    assert (await client.get(f"/api/v1/users/{a['username']}")).json()["follower_count"] == 0
    assert (await client.put(f"/api/v1/follows/user/{b['username']}", headers=b["headers"])).json()["code"] == "own_account"
    assert (await client.put("/api/v1/follows/user/nobody_here_xx", headers=b["headers"])).status_code == 404
    assert (await client.put(url)).status_code == 401
    assert (await client.put("/api/v1/follows/planet/x", headers=b["headers"])).status_code == 422


async def test_follow_places_offices_issues_and_hashtags(client, sms, geo_data, reps_data):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    h = u["headers"]
    assert (await client.put(f"/api/v1/follows/location/{geo_data['T-JH-KOD']}", headers=h)).status_code == 200
    assert (
        await client.put(f"/api/v1/follows/location/{geo_data['T-IN']}", headers=h)
    ).status_code == 404  # the whole country is not a place to follow
    assert (await client.put(f"/api/v1/follows/office/{reps_data['Test District Magistrate']}", headers=h)).status_code == 200
    plain = await post(client, u, "tagged post #FollowableTag")
    assert (await client.put("/api/v1/follows/hashtag/FollowableTag", headers=h)).status_code == 200
    assert (await client.put("/api/v1/follows/hashtag/NeverUsedTagXyz", headers=h)).status_code == 404
    issue = (
        await client.post(
            "/api/v1/issues", json={"title": "Followable issue title", "category": "roads", "body": "details here"}, headers=h
        )
    ).json()
    assert (await client.put(f"/api/v1/follows/issue/{issue['post']['id']}", headers=h)).status_code == 200
    assert (
        await client.put(f"/api/v1/follows/issue/{plain['id']}", headers=h)
    ).status_code == 404  # a plain post is not an issue
    assert (await client.put("/api/v1/follows/office/not-a-uuid", headers=h)).status_code == 404
    kinds = sorted(i["type"] for i in (await client.get("/api/v1/me/following", headers=h)).json())
    assert kinds == ["hashtag", "issue", "location", "office"]


async def test_following_feed_is_chronological_and_covers_people_places_and_tags(client, sms, geo_data):
    me = await new_phone_user(client, sms)
    friend = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    villager = await new_phone_user(client, sms, geo_data["T-JH-KOD-V1"])
    tagger = await new_phone_user(client, sms)
    stranger = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    await client.put(f"/api/v1/follows/user/{friend['username']}", headers=me["headers"])
    await client.put(f"/api/v1/follows/location/{geo_data['T-JH-KOD']}", headers=me["headers"])
    await post(client, tagger, "seed #FeedTagOne")
    await client.put("/api/v1/follows/hashtag/FeedTagOne", headers=me["headers"])
    await post(client, friend, "f-from friend")
    await post(client, villager, "f-from the district")
    await post(client, tagger, "f-with the tag #FeedTagOne")
    await post(client, stranger, "f-from a stranger")
    await post(client, friend, "f-friend private", visibility="private")
    feed = (await client.get("/api/v1/feed/following?limit=50", headers=me["headers"])).json()["items"]
    bodies = [p["body"] for p in feed if p["body"].startswith("f-")]
    assert bodies == ["f-with the tag #FeedTagOne", "f-from the district", "f-from friend"]  # newest first
    assert (await client.get("/api/v1/feed/following")).status_code == 401


async def test_following_feed_pages_across_kinds_without_gaps_or_repeats(client, sms, geo_data):
    me = await new_phone_user(client, sms)
    friend = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    villager = await new_phone_user(client, sms, geo_data["T-JH-KOD-V1"])
    await client.put(f"/api/v1/follows/user/{friend['username']}", headers=me["headers"])
    await client.put(f"/api/v1/follows/location/{geo_data['T-JH-KOD']}", headers=me["headers"])
    for n in range(3):
        await post(client, friend, f"pg-friend {n}")
        await post(client, villager, f"pg-village {n}")
    seen, cursor = [], None
    for _ in range(6):
        url = "/api/v1/feed/following?limit=2" + (f"&cursor={cursor}" if cursor else "")
        page = (await client.get(url, headers=me["headers"])).json()
        seen += [p["body"] for p in page["items"] if p["body"].startswith("pg-")]
        cursor = page["next_cursor"]
        if not cursor:
            break
    expected = [f"pg-{w} {n}" for n in (2, 1, 0) for w in ("village", "friend")]
    assert sorted(seen) == sorted(expected) and len(seen) == len(set(seen))
    order = [int(b[-1]) for b in seen]
    assert order == sorted(order, reverse=True)


async def test_followers_only_posts_are_visible_to_followers_and_nobody_else(client, sms):
    author, fan, stranger = [await new_phone_user(client, sms) for _ in range(3)]
    pid = (await post(client, author, "for followers only", visibility="followers"))["id"]
    assert (await client.get(f"/api/v1/posts/{pid}", headers=fan["headers"])).status_code == 404
    await client.put(f"/api/v1/follows/user/{author['username']}", headers=fan["headers"])
    assert (await client.get(f"/api/v1/posts/{pid}", headers=fan["headers"])).status_code == 200
    assert (await client.get(f"/api/v1/posts/{pid}", headers=stranger["headers"])).status_code == 404
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 404
    assert pid not in [p["id"] for p in (await client.get("/api/v1/feed/explore?limit=50")).json()["items"]]
    assert pid in [p["id"] for p in (await client.get("/api/v1/feed/following?limit=50", headers=fan["headers"])).json()["items"]]
    assert (await client.put(f"/api/v1/posts/{pid}/repost", headers=fan["headers"])).json()["code"] == "not_repostable"
    await client.delete(f"/api/v1/follows/user/{author['username']}", headers=fan["headers"])
    assert (await client.get(f"/api/v1/posts/{pid}", headers=fan["headers"])).status_code == 404


async def test_counters_match_the_underlying_rows(client, sms, engine):
    a = await new_phone_user(client, sms)
    pid = (await post(client, a, "counter integrity"))["id"]
    users = [await new_phone_user(client, sms) for _ in range(3)]
    for i, u in enumerate(users):
        await client.put(f"/api/v1/posts/{pid}/like", headers=u["headers"])
        await client.put(f"/api/v1/posts/{pid}/repost", headers=u["headers"])
        await client.post(f"/api/v1/posts/{pid}/comments", json={"body": f"c{i}"}, headers=u["headers"])
    await client.delete(f"/api/v1/posts/{pid}/like", headers=users[0]["headers"])
    with engine.connect() as c:
        row = c.execute(
            sa.text(
                "select p.like_count, (select count(*) from likes where post_id=p.id), p.repost_count, (select count(*) from reposts where post_id=p.id),"
                " p.comment_count, (select count(*) from comments where post_id=p.id and deleted_at is null) from posts p where p.id=:i"
            ),
            {"i": pid},
        ).one()
    assert row[0] == row[1] == 2 and row[2] == row[3] == 3 and row[4] == row[5] == 3
