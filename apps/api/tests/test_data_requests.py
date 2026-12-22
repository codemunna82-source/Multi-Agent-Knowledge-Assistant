import sqlalchemy as sa

from tests.conftest import new_phone_user
from tests.test_moderation import post, promote, staff, uid

REASON = {"reason": "Phone request 2026-12-22, identity checked, ticket #123"}


async def test_support_admin_exports_and_only_super_admin_erases(client, sms, geo_data, engine):
    citizen = await new_phone_user(client, sms, geo_data["T-JH-KOD"])
    await post(client, citizen, "my words for the data request")
    cid = uid(engine, citizen["username"])
    support = await staff(client, sms, engine, geo_data, "support_admin")
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    mod = await staff(client, sms, engine, geo_data, "content_moderator")

    # export: support and super may; moderators and citizens may not; a reason is required
    assert (await client.post(f"/api/v1/admin/users/{cid}/export", json=REASON, headers=mod["headers"])).status_code == 403
    assert (await client.post(f"/api/v1/admin/users/{cid}/export", json=REASON, headers=citizen["headers"])).status_code == 403
    assert (
        await client.post(f"/api/v1/admin/users/{cid}/export", json={"reason": "x"}, headers=support["headers"])
    ).status_code == 422
    r = await client.post(f"/api/v1/admin/users/{cid}/export", json=REASON, headers=support["headers"])
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert any("my words" in p["body"] for p in r.json()["posts"])

    # erase: support may not; super may, with the typed word
    body = {**REASON, "confirm": "ERASE"}
    assert (await client.post(f"/api/v1/admin/users/{cid}/erase", json=body, headers=support["headers"])).status_code == 403
    assert (await client.post(f"/api/v1/admin/users/{cid}/erase", json=REASON, headers=sup["headers"])).status_code == 422
    assert (await client.post(f"/api/v1/admin/users/{cid}/erase", json=body, headers=sup["headers"])).status_code == 204
    with engine.connect() as c:
        status = c.execute(sa.text("select status from users where id=:i"), {"i": cid}).scalar()
        logged = c.execute(
            sa.text(
                "select actor_id::text, meta->>'reason' from audit_logs where action='privacy.erase_by_admin' and target_id=:i"
            ),
            {"i": cid},
        ).one()
        exp = c.execute(
            sa.text("select count(*) from audit_logs where action='privacy.export_by_admin' and target_id=:i"), {"i": cid}
        ).scalar()
    assert status == "deleted" and logged[0] == uid(engine, sup["username"]) and "ticket #123" in logged[1] and exp == 1
    # already gone
    assert (await client.post(f"/api/v1/admin/users/{cid}/erase", json=body, headers=sup["headers"])).status_code == 404


async def test_erase_refuses_staff_and_self(client, sms, geo_data, engine):
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    body = {**REASON, "confirm": "ERASE"}
    assert (
        await client.post(f"/api/v1/admin/users/{uid(engine, mod['username'])}/erase", json=body, headers=sup["headers"])
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/admin/users/{uid(engine, sup['username'])}/erase", json=body, headers=sup["headers"])
    ).status_code == 403
    promote(engine, mod["username"], "citizen")
