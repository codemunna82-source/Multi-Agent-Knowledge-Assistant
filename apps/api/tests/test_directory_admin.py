import uuid

import sqlalchemy as sa

from tests.conftest import new_phone_user
from tests.test_moderation import staff, uid

SRC = "https://example.gov.in/members/1"


async def _office(client, mod, geo_data, title="Zqx Sample Officer"):
    title = f"{title} {uuid.uuid4().hex[:8]}"
    r = await client.post(
        "/api/v1/admin/directory/offices",
        json={"title": title, "kind": "appointed", "level": "local", "location_id": geo_data["T-JH-KOD-B1"]},
        headers=mod["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_reviewers_edit_people_and_editing_clears_verification(client, sms, geo_data, engine):
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    citizen = await new_phone_user(client, sms, geo_data["T-JH-KOD"])
    office = await _office(client, mod, geo_data)
    assert (
        await client.post(
            "/api/v1/admin/directory/offices",
            json={"title": "Zqx Nope", "kind": "appointed", "level": "local", "location_id": geo_data["T-JH-KOD"]},
            headers=citizen["headers"],
        )
    ).status_code == 403

    body = {"full_name": "Asha Verma", "term_start": "2024-01-01", "source_url": SRC, "social_links": {"x": "https://x.com/asha"}}
    assert (
        await client.post(
            f"/api/v1/admin/directory/offices/{office}/holders",
            json={**body, "source_url": "javascript:alert(1)"},
            headers=mod["headers"],
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/admin/directory/offices/{office}/holders",
            json={**body, "social_links": {"tiktok": "https://x"}},
            headers=mod["headers"],
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/admin/directory/offices/{office}/holders", json={**body, "term_end": "2023-01-01"}, headers=mod["headers"]
        )
    ).status_code == 422
    hid = (await client.post(f"/api/v1/admin/directory/offices/{office}/holders", json=body, headers=mod["headers"])).json()["id"]

    shown = (await client.get(f"/api/v1/representatives/{office}")).json()
    assert shown["holders"][0]["full_name"] == "Asha Verma" and shown["holders"][0]["verified"] is False

    other = await staff(client, sms, engine, geo_data, "content_moderator")
    assert (await client.post(f"/api/v1/representatives/holders/{hid}/verify", headers=other["headers"])).status_code == 204
    assert (await client.get(f"/api/v1/representatives/{office}")).json()["holders"][0]["verified"] is True

    r = await client.patch(f"/api/v1/admin/directory/holders/{hid}", json={"party": "Independent"}, headers=mod["headers"])
    assert r.status_code == 204
    h = (await client.get(f"/api/v1/representatives/{office}")).json()["holders"][0]
    assert h["party"] == "Independent" and h["verified"] is False  # changed facts must be checked again
    assert (
        await client.patch(f"/api/v1/admin/directory/holders/{hid}", json={"source_url": None}, headers=mod["headers"])
    ).status_code == 422

    with engine.connect() as c:
        meta = c.execute(
            sa.text("select meta from audit_logs where action='directory.holder_edit' and target_id=:i"), {"i": hid}
        ).scalar()
    assert meta["verification_cleared"] is True and meta["before"]["party"] is None


async def test_end_term_moves_person_to_past_holders_and_delete_is_for_mistakes(client, sms, geo_data, engine):
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    office = await _office(client, mod, geo_data, "Zqx Sample Mukhiya")
    body = {"full_name": "Ravi Kumar", "term_start": "2020-01-01", "source_url": SRC}
    hid = (await client.post(f"/api/v1/admin/directory/offices/{office}/holders", json=body, headers=mod["headers"])).json()["id"]
    assert (
        await client.post(
            f"/api/v1/admin/directory/holders/{hid}/end-term", json={"term_end": "2019-01-01"}, headers=mod["headers"]
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/admin/directory/holders/{hid}/end-term", json={"term_end": "2024-12-31"}, headers=mod["headers"]
        )
    ).status_code == 204
    d = (await client.get(f"/api/v1/representatives/{office}")).json()
    assert d["holders"] == [] and d["past_holders"][0]["full_name"] == "Ravi Kumar"
    wrong = (
        await client.post(
            f"/api/v1/admin/directory/offices/{office}/holders", json={**body, "full_name": "Typo Person"}, headers=mod["headers"]
        )
    ).json()["id"]
    assert (await client.delete(f"/api/v1/admin/directory/holders/{wrong}", headers=mod["headers"])).status_code == 204
    assert (await client.delete(f"/api/v1/admin/directory/holders/{wrong}", headers=mod["headers"])).status_code == 404


async def test_places_are_renamed_by_super_admin_only_and_routing_needs_a_source(client, sms, geo_data, engine):
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    block = geo_data["T-JH-KOD-B1"]
    with engine.connect() as c:
        original = c.execute(sa.text("select name_hi, local_label from locations where id=:i"), {"i": block}).one()
    assert (
        await client.patch(f"/api/v1/admin/directory/places/{block}", json={"name_hi": "मरकच्चो"}, headers=mod["headers"])
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/admin/directory/places/{block}",
            json={"name_hi": "मरकच्चो", "local_label": "Prakhand"},
            headers=sup["headers"],
        )
    ).status_code == 204
    assert (await client.get(f"/api/v1/geo/{block}")).json()["name_hi"] == "मरकच्चो"
    assert (
        await client.patch(f"/api/v1/admin/directory/places/{block}", json={"name_en": ""}, headers=sup["headers"])
    ).status_code == 422
    # a district with active blocks cannot be switched off
    r = await client.patch(
        f"/api/v1/admin/directory/places/{geo_data['T-JH-KOD']}", json={"is_active": False}, headers=sup["headers"]
    )
    assert r.status_code == 409 and r.json()["code"] == "has_active_children"

    office = await _office(client, mod, geo_data, "Zqx Sample Water Officer")
    rule = {"category": "water_supply", "location_id": geo_data["T-JH-KOD"], "office_id": office, "source_url": SRC}
    assert (
        await client.post("/api/v1/admin/directory/routing", json={**rule, "source_url": "nope"}, headers=mod["headers"])
    ).status_code == 422
    assert (
        await client.post("/api/v1/admin/directory/routing", json={**rule, "department_id": office}, headers=mod["headers"])
    ).status_code == 422
    rid = (await client.post("/api/v1/admin/directory/routing", json=rule, headers=mod["headers"])).json()["id"]
    assert (await client.delete(f"/api/v1/admin/directory/routing/{rid}", headers=mod["headers"])).status_code == 204
    with engine.connect() as c:
        n = c.execute(
            sa.text("select count(*) from audit_logs where action like 'directory.%' and actor_id=:a"),
            {"a": uid(engine, mod["username"])},
        ).scalar()
    assert n >= 2
    with engine.begin() as c:  # leave the shared fixture exactly as it was
        c.execute(
            sa.text("update locations set name_hi=:h, local_label=:l where id=:i"),
            {"h": original[0], "l": original[1], "i": block},
        )
