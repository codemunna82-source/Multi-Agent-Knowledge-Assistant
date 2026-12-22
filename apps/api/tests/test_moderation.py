import pytest
import sqlalchemy as sa

from tests.conftest import new_phone_user

KOD, PAT = "T-JH-KOD-B1", "T-BR-PAT-B1"


def uid(engine, username):
    with engine.connect() as c:
        return str(c.execute(sa.text("select user_id from user_profiles where username=:n"), {"n": username}).scalar())


def promote(engine, username, role, scope=None):
    with engine.begin() as c:
        c.execute(
            sa.text(
                "update users set role=:r, admin_scope_location_id=:s where id=(select user_id from user_profiles where username=:n)"
            ),
            {"r": role, "s": scope, "n": username},
        )


async def staff(client, sms, engine, geo, role, scope_code=None, home=KOD):
    u = await new_phone_user(client, sms, geo[home])
    promote(engine, u["username"], role, geo[scope_code] if scope_code else None)
    return u


async def post(client, u, body="A public post that someone will report"):
    r = await client.post("/api/v1/posts", json={"body": body}, headers=u["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def report(client, u, pid, reason="spam", type_="post"):
    return await client.post(
        "/api/v1/reports", json={"target_type": type_, "target_id": pid, "reason": reason}, headers=u["headers"]
    )


async def find(client, mod, target_id, status=None):
    r = await client.get(
        "/api/v1/admin/reports", params={"limit": 50, **({"status": status} if status else {})}, headers=mod["headers"]
    )
    assert r.status_code == 200, r.text
    return [i for i in r.json()["items"] if i["target_id"] == target_id]


async def act(client, mod, rid, action, reason="spam", note="Explained"):
    return await client.post(
        f"/api/v1/admin/reports/{rid}/action",
        json={"action": action, "reason_code": reason, "note": note},
        headers=mod["headers"],
    )


async def notes(client, u):
    r = await client.get("/api/v1/notifications", headers=u["headers"])
    return [n["snippet"] for n in r.json()["items"] if n["type"] == "moderation"]


async def test_reporting_rules(client, sms, geo_data):
    author, other = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    pid = await post(client, author)
    r = await report(client, other, pid)
    assert r.status_code == 201 and r.json()["status"] == "open"
    again = await report(client, other, pid, "hate")
    assert again.status_code == 200 and again.json()["id"] == r.json()["id"]
    assert (await report(client, author, pid)).status_code == 422  # not your own
    private = (
        await client.post("/api/v1/posts", json={"body": "private", "visibility": "private"}, headers=author["headers"])
    ).json()["id"]
    assert (await report(client, other, private)).status_code == 404  # you cannot report what you cannot see
    assert (
        await client.post(
            "/api/v1/reports", json={"target_type": "post", "target_id": pid, "reason": "nonsense"}, headers=other["headers"]
        )
    ).status_code == 422
    assert (
        await client.post("/api/v1/reports", json={"target_type": "post", "target_id": pid, "reason": "spam"})
    ).status_code == 401
    assert (await report(client, other, "00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_queue_is_staff_only_and_scoped(client, sms, geo_data, engine):
    jh, br = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[PAT])
    rep = await new_phone_user(client, sms, geo_data[KOD])
    p_jh, p_br = await post(client, jh, "Jharkhand post to be reported"), await post(client, br, "Bihar post to be reported")
    await report(client, rep, p_jh)
    await report(client, rep, p_br)
    assert (await client.get("/api/v1/admin/reports", headers=rep["headers"])).status_code == 403
    support = await staff(client, sms, engine, geo_data, "support_admin")
    assert (await client.get("/api/v1/admin/reports", headers=support["headers"])).status_code == 403
    cm = await staff(client, sms, engine, geo_data, "content_moderator")
    assert await find(client, cm, p_jh) and await find(client, cm, p_br)
    dm = await staff(client, sms, engine, geo_data, "district_moderator", "T-JH-KOD")
    assert await find(client, dm, p_jh) and not await find(client, dm, p_br)
    sa_br = await staff(client, sms, engine, geo_data, "state_admin", "T-BR", PAT)
    assert await find(client, sa_br, p_br) and not await find(client, sa_br, p_jh)
    unscoped = await staff(client, sms, engine, geo_data, "district_moderator")
    assert not await find(client, unscoped, p_jh)
    item = (await find(client, cm, p_jh))[0]
    assert item["reporter_hidden"] is True and "reporter_id" not in item and item["people_reporting"] == 1
    out_of_scope = await act(client, dm, (await find(client, cm, p_br))[0]["id"], "remove")
    assert out_of_scope.status_code == 404


async def test_remove_hides_content_notifies_and_closes_reports(client, sms, geo_data, engine):
    author, r1, r2 = [await new_phone_user(client, sms, geo_data[KOD]) for _ in range(3)]
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    pid = await post(client, author, "Abusive post that will be removed")
    await report(client, r1, pid, "harassment")
    await report(client, r2, pid, "hate")
    item = (await find(client, mod, pid))[0]
    assert item["people_reporting"] == 2
    r = await act(client, mod, item["id"], "remove", "harassment", "Targets a named person")
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 404  # gone for the public
    assert not await find(client, mod, pid)  # both reports closed by one decision
    assert len(await find(client, mod, pid, "actioned")) == 2
    snippets = await notes(client, author)
    assert any("removed your post" in s and "harassment" in s and "appeal" in s for s in snippets)
    assert str(uid(engine, mod["username"])) not in str(
        await client.get("/api/v1/notifications", headers=author["headers"])
    )  # the moderator is not named
    assert (await act(client, mod, item["id"], "remove")).status_code == 409


async def test_hold_then_restore_and_warn_and_dismiss(client, sms, geo_data, engine):
    author, rep = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    pid = await post(client, author, "Needs a second look before anyone sees it")
    await report(client, rep, pid, "unsupported_allegation")
    rid = (await find(client, mod, pid))[0]["id"]
    assert (await act(client, mod, rid, "hold", "unsupported_allegation")).status_code == 200
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 404
    assert (await find(client, mod, pid, "in_review"))[0]["target_state"] == "held"
    assert (await act(client, mod, rid, "restore", "other", "Checked, fine")).status_code == 200
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 200
    assert await find(client, mod, pid, "dismissed")

    p2 = await post(client, author, "A post that gets only a warning")
    await report(client, rep, p2)
    rid2 = (await find(client, mod, p2))[0]["id"]
    assert (await act(client, mod, rid2, "warn", "other", "Please be careful")).status_code == 200
    assert (await client.get(f"/api/v1/posts/{p2}")).status_code == 200  # a warning removes nothing
    assert any("warning" in s for s in await notes(client, author))

    p3 = await post(client, author, "A post whose report is dismissed")
    await report(client, rep, p3)
    before = len(await notes(client, author))
    assert (await act(client, mod, (await find(client, mod, p3))[0]["id"], "dismiss")).status_code == 200
    assert len(await notes(client, author)) == before  # a dismissed report tells the author nothing
    assert (await act(client, mod, rid2, "suspend_user")).status_code == 409  # already closed
    p4 = await post(client, author, "Another reported post for action checks")
    await report(client, rep, p4)
    rid4 = (await find(client, mod, p4))[0]["id"]
    assert (await act(client, mod, rid4, "suspend_user")).status_code == 422  # a post cannot be suspended
    assert (await act(client, mod, rid4, "restore")).status_code == 409  # already visible


async def test_many_reports_never_remove_anything_by_themselves(client, sms, geo_data):
    author = await new_phone_user(client, sms, geo_data[KOD])
    pid = await post(client, author, "A post that a crowd dislikes but breaks no rule")
    for _ in range(7):
        assert (await report(client, await new_phone_user(client, sms, geo_data[KOD]), pid, "other")).status_code == 201
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 200


async def test_no_acting_on_your_own_content_or_other_staff(client, sms, geo_data, engine):
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    rep = await new_phone_user(client, sms, geo_data[KOD])
    own = await post(client, mod, "A moderator's own post that someone reports")
    await report(client, rep, own)
    r = await act(client, mod, (await find(client, mod, own))[0]["id"], "remove")
    assert r.status_code == 403 and r.json()["code"] == "conflict_of_interest"
    other_mod = await staff(client, sms, engine, geo_data, "content_moderator")
    assert (await act(client, other_mod, (await find(client, other_mod, own))[0]["id"], "remove")).status_code == 200
    admin = await staff(client, sms, engine, geo_data, "state_admin", "T-JH")
    await report(client, rep, uid(engine, admin["username"]), "impersonation", "user")
    rid = (await find(client, mod, uid(engine, admin["username"])))[0]["id"]
    assert (await act(client, mod, rid, "suspend_user")).status_code == 403  # content moderators cannot suspend people
    senior = await staff(client, sms, engine, geo_data, "state_admin", "T-JH")
    forbidden = await act(client, senior, rid, "suspend_user")
    assert forbidden.status_code == 403 and "super admin" in forbidden.json()["message"].lower()


async def test_suspension_and_appeal_flow(client, sms, geo_data, engine):
    bad = await new_phone_user(client, sms, geo_data[KOD])
    rep = await new_phone_user(client, sms, geo_data[KOD])
    state_admin = await staff(client, sms, engine, geo_data, "state_admin", "T-JH")
    other_admin = await staff(client, sms, engine, geo_data, "state_admin", "T-JH")
    bid = uid(engine, bad["username"])
    await report(client, rep, bid, "harassment", "user")
    rid = (await find(client, state_admin, bid))[0]["id"]
    r = await act(client, state_admin, rid, "suspend_user", "harassment", "Repeated threats")
    assert r.status_code == 200, r.text
    texts = [t for _, t in sms.notices if "suspended" in t]
    assert len(texts) == 1 and "harassment" not in texts[0] and "Repeated threats" not in texts[0]  # no reason in an SMS
    assert (await client.get("/api/v1/me", headers=bad["headers"])).status_code == 401  # cannot use the app
    notices = await client.get("/api/v1/me/moderation", headers=bad["headers"])
    assert notices.status_code == 200 and notices.json()["items"][0]["appealable"] is True
    aid = notices.json()["items"][0]["id"]
    short = await client.post(
        "/api/v1/appeals", json={"moderation_action_id": aid, "statement": "too short"}, headers=bad["headers"]
    )
    assert short.status_code == 422
    stranger = await new_phone_user(client, sms, geo_data[KOD])
    assert (
        await client.post(
            "/api/v1/appeals",
            json={"moderation_action_id": aid, "statement": "I am not the person affected by this."},
            headers=stranger["headers"],
        )
    ).status_code == 404
    ok = await client.post(
        "/api/v1/appeals",
        json={"moderation_action_id": aid, "statement": "I did not threaten anyone, please look again."},
        headers=bad["headers"],
    )
    assert ok.status_code == 201, ok.text
    assert (
        await client.post(
            "/api/v1/appeals",
            json={"moderation_action_id": aid, "statement": "I did not threaten anyone, please look again."},
            headers=bad["headers"],
        )
    ).status_code == 409
    apid = ok.json()["id"]
    assert (
        await client.post(f"/api/v1/admin/appeals/{apid}/decide", json={"decision": "overturned"}, headers=state_admin["headers"])
    ).status_code == 403  # not the same reviewer
    queue = (await client.get("/api/v1/admin/appeals", headers=other_admin["headers"])).json()["items"]
    assert any(a["id"] == apid and a["preview"].startswith("@") for a in queue)
    done = await client.post(
        f"/api/v1/admin/appeals/{apid}/decide",
        json={"decision": "overturned", "note": "Insufficient evidence"},
        headers=other_admin["headers"],
    )
    assert done.status_code == 200 and done.json()["status"] == "overturned"
    assert (await client.get("/api/v1/me", headers=bad["headers"])).status_code == 200  # reinstated
    assert (
        await client.post(f"/api/v1/admin/appeals/{apid}/decide", json={"decision": "upheld"}, headers=other_admin["headers"])
    ).status_code == 409
    again = await client.get("/api/v1/me/moderation", headers=bad["headers"])
    assert {i["action"] for i in again.json()["items"]} == {"suspend_user", "restore"}
    login = await new_phone_user(client, sms, geo_data[KOD])  # a suspended person can sign in again (only to appeal)
    with engine.begin() as c:
        c.execute(sa.text("update users set status='suspended' where id=:i"), {"i": uid(engine, login["username"])})
    assert (await client.get("/api/v1/me", headers=login["headers"])).status_code == 401
    assert (await client.get("/api/v1/me/moderation", headers=login["headers"])).status_code == 200


async def test_appeal_upheld_window_and_immutability(client, sms, geo_data, engine):
    author, rep = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    m1, m2 = (
        await staff(client, sms, engine, geo_data, "content_moderator"),
        await staff(client, sms, engine, geo_data, "content_moderator"),
    )
    pid = await post(client, author, "Post removed and then appealed")
    await report(client, rep, pid, "spam")
    await act(client, m1, (await find(client, m1, pid))[0]["id"], "remove")
    aid = (await client.get("/api/v1/me/moderation", headers=author["headers"])).json()["items"][0]["id"]
    ap = (
        await client.post(
            "/api/v1/appeals",
            json={"moderation_action_id": aid, "statement": "This was not spam, it is a real complaint."},
            headers=author["headers"],
        )
    ).json()["id"]
    r = await client.post(f"/api/v1/admin/appeals/{ap}/decide", json={"decision": "upheld"}, headers=m2["headers"])
    assert r.status_code == 200 and r.json()["status"] == "upheld"
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 404  # still removed
    assert any("decision stands" in s for s in await notes(client, author))
    with pytest.raises(sa.exc.DBAPIError, match="append-only"):
        with engine.begin() as c:
            c.execute(sa.text("update moderation_actions set note='edited' where id=:i"), {"i": aid})
    p2 = await post(client, author, "Second removed post for the window check")
    await report(client, rep, p2, "spam")
    await act(client, m1, (await find(client, m1, p2))[0]["id"], "remove")
    aid2 = [
        i for i in (await client.get("/api/v1/me/moderation", headers=author["headers"])).json()["items"] if i["target_id"] == p2
    ][0]["id"]
    with engine.begin() as c:
        c.execute(sa.text("alter table moderation_actions disable trigger moderation_actions_no_change"))
        c.execute(sa.text("update moderation_actions set created_at = now() - interval '40 days' where id=:i"), {"i": aid2})
        c.execute(sa.text("alter table moderation_actions enable trigger moderation_actions_no_change"))
    late = await client.post(
        "/api/v1/appeals",
        json={"moderation_action_id": aid2, "statement": "I would like this to be reviewed please."},
        headers=author["headers"],
    )
    assert late.status_code == 422 and late.json()["code"] == "appeal_window_closed"


async def test_warning_cannot_be_appealed(client, sms, geo_data, engine):
    author, rep = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    pid = await post(client, author, "Post that only gets a warning notice")
    await report(client, rep, pid)
    await act(client, mod, (await find(client, mod, pid))[0]["id"], "warn")
    item = (await client.get("/api/v1/me/moderation", headers=author["headers"])).json()["items"][0]
    assert item["appealable"] is False
    r = await client.post(
        "/api/v1/appeals",
        json={"moderation_action_id": item["id"], "statement": "I disagree with this warning notice."},
        headers=author["headers"],
    )
    assert r.status_code == 422


async def test_corrections_are_reviewed_before_they_show(client, sms, geo_data, engine):
    author, subject = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    pid = await post(client, author, "The panchayat office took bribes last month, says the author")
    body = {
        "statement": "No bribe was taken. The fee is on the public notice board.",
        "evidence_url": "https://example.test/fee-notice",
    }
    assert (
        await client.post(f"/api/v1/posts/{pid}/corrections", json=body, headers=author["headers"])
    ).status_code == 422  # not on your own post
    assert (
        await client.post(
            f"/api/v1/posts/{pid}/corrections", json={**body, "evidence_url": "javascript:alert(1)"}, headers=subject["headers"]
        )
    ).status_code == 422
    r = await client.post(f"/api/v1/posts/{pid}/corrections", json=body, headers=subject["headers"])
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert (await client.get(f"/api/v1/posts/{pid}/corrections")).json() == []  # nothing public yet
    assert (await client.get("/api/v1/admin/corrections", headers=subject["headers"])).status_code == 403
    q = (await client.get("/api/v1/admin/corrections", headers=mod["headers"])).json()["items"]
    assert any(c["id"] == cid for c in q)
    assert (
        await client.post(f"/api/v1/admin/corrections/{cid}/decide", json={"accept": True}, headers=subject["headers"])
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/admin/corrections/{cid}/decide", json={"accept": True}, headers=mod["headers"])
    ).status_code == 204
    shown = (await client.get(f"/api/v1/posts/{pid}/corrections")).json()
    assert len(shown) == 1 and shown[0]["statement"].startswith("No bribe") and "requester" not in str(shown)
    assert any("correction" in s for s in await notes(client, author))
    assert (
        await client.post(f"/api/v1/admin/corrections/{cid}/decide", json={"accept": False}, headers=mod["headers"])
    ).status_code == 409
    c2 = (
        await client.post(
            f"/api/v1/posts/{pid}/corrections",
            json={**body, "statement": "A second request that moderators reject."},
            headers=subject["headers"],
        )
    ).json()["id"]
    await client.post(f"/api/v1/admin/corrections/{c2}/decide", json={"accept": False}, headers=mod["headers"])
    assert len((await client.get(f"/api/v1/posts/{pid}/corrections")).json()) == 1


async def test_dashboard_numbers_and_privacy_by_role(client, sms, geo_data, engine):
    u = await new_phone_user(client, sms, geo_data[KOD])
    for i in range(2):
        r = await client.post(
            "/api/v1/issues",
            json={"title": f"Dashboard issue number {i} here", "category": "roads", "body": f"dashboard body {i} unique"},
            headers=u["headers"],
        )
        assert r.status_code == 201, r.text
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    s = (await client.get("/api/v1/admin/stats", headers=sup["headers"])).json()
    assert s["users_total"] >= 2 and s["users_active_30d"] is not None and s["issues_total"] >= 2
    assert s["issues_by_state"].get("Jharkhand", 0) >= 2 and s["issues_by_district"].get("Koderma", 0) >= 2
    assert "x_configured" in s["integrations"] and "holders_unverified" in s["directory"]
    cm = await staff(client, sms, engine, geo_data, "content_moderator")
    assert (await client.get("/api/v1/admin/stats", headers=cm["headers"])).json()[
        "users_total"
    ] is None  # moderators do not get user counts
    br = await staff(client, sms, engine, geo_data, "state_admin", "T-BR", PAT)
    b = (await client.get("/api/v1/admin/stats", headers=br["headers"])).json()
    assert "Jharkhand" not in b["issues_by_state"] and b["scope"] == "your area"
    assert (await client.get("/api/v1/admin/stats", headers=u["headers"])).status_code == 403


async def test_user_management_roles_and_privacy(client, sms, geo_data, engine):
    target = await new_phone_user(client, sms, geo_data[KOD])
    support = await staff(client, sms, engine, geo_data, "support_admin")
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    cm = await staff(client, sms, engine, geo_data, "content_moderator")
    assert (await client.get("/api/v1/admin/users", headers=cm["headers"])).status_code == 403
    r = await client.get("/api/v1/admin/users", params={"q": target["username"]}, headers=support["headers"])
    row = r.json()["items"][0]
    assert (
        row["username"] == target["username"]
        and row["phone_masked"].startswith("+91 ******")
        and "+919" not in str(r.json())
        and "+916" not in str(r.json())
    )
    tid = row["id"]
    assert (
        await client.post(
            f"/api/v1/admin/users/{tid}/status", json={"status": "suspended", "reason_code": "spam"}, headers=support["headers"]
        )
    ).status_code == 403
    br = await staff(client, sms, engine, geo_data, "state_admin", "T-BR", PAT)
    assert (
        await client.post(
            f"/api/v1/admin/users/{tid}/status", json={"status": "suspended", "reason_code": "spam"}, headers=br["headers"]
        )
    ).status_code == 403  # another state
    ok = await client.post(
        f"/api/v1/admin/users/{tid}/status",
        json={"status": "suspended", "reason_code": "spam", "note": "Spam accounts"},
        headers=sup["headers"],
    )
    assert ok.status_code == 200 and ok.json()["status"] == "suspended"
    assert (
        await client.post(
            f"/api/v1/admin/users/{tid}/status", json={"status": "suspended", "reason_code": "spam"}, headers=sup["headers"]
        )
    ).status_code == 409
    assert (
        await client.post(
            f"/api/v1/admin/users/{tid}/status", json={"status": "active", "reason_code": "other"}, headers=sup["headers"]
        )
    ).json()["status"] == "active"
    assert (
        await client.put(f"/api/v1/admin/users/{tid}/role", json={"role": "content_moderator"}, headers=support["headers"])
    ).status_code == 403
    assert (
        await client.put(f"/api/v1/admin/users/{tid}/role", json={"role": "district_moderator"}, headers=sup["headers"])
    ).status_code == 422  # needs a district
    assert (
        await client.put(
            f"/api/v1/admin/users/{tid}/role",
            json={"role": "district_moderator", "scope_location_id": geo_data["T-JH"]},
            headers=sup["headers"],
        )
    ).status_code == 422  # a state is not a district
    assert (
        await client.put(
            f"/api/v1/admin/users/{tid}/role",
            json={"role": "district_moderator", "scope_location_id": geo_data["T-JH-KOD"]},
            headers=sup["headers"],
        )
    ).status_code == 204
    assert (
        await client.put(
            f"/api/v1/admin/users/{uid(engine, sup['username'])}/role", json={"role": "citizen"}, headers=sup["headers"]
        )
    ).status_code == 403  # never your own


async def test_audit_log_is_super_admin_only_and_hides_ips(client, sms, geo_data, engine):
    author, rep = await new_phone_user(client, sms, geo_data[KOD]), await new_phone_user(client, sms, geo_data[KOD])
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    pid = await post(client, author, "Post for the audit log check")
    await report(client, rep, pid)
    await act(client, mod, (await find(client, mod, pid))[0]["id"], "remove", "spam")
    assert (await client.get("/api/v1/admin/audit", headers=mod["headers"])).status_code == 403
    r = await client.get("/api/v1/admin/audit", params={"action": "moderation."}, headers=sup["headers"])
    items = r.json()["items"]
    assert any(
        i["action"] == "moderation.remove" and i["target_id"] == pid and i["actor_id"] == uid(engine, mod["username"])
        for i in items
    )
    assert all("ip" not in i for i in items)


async def test_a_failing_sms_never_blocks_a_suspension(client, sms, geo_data, engine, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("sms provider down")

    monkeypatch.setattr(sms, "send_notice", boom)
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    victim = await new_phone_user(client, sms, geo_data[KOD])
    r = await client.post(
        f"/api/v1/admin/users/{uid(engine, victim['username'])}/status",
        json={"status": "suspended", "reason_code": "spam", "note": None},
        headers=sup["headers"],
    )
    assert r.status_code == 200 and r.json()["status"] == "suspended"
