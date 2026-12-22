from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.modules.representatives.importer import import_directory
from tests.conftest import new_phone_user

FIX = Path(__file__).parent / "fixtures" / "reps_test"


def titles(offices):
    return [o["title"] for o in offices]


def make_reviewer(engine, u):
    with engine.begin() as c:
        c.execute(
            sa.text("update users set role='content_moderator' where id=(select user_id from user_profiles where username=:n)"),
            {"n": u["username"]},
        )


async def test_directory_lists_every_office_whose_published_area_covers_the_place(client, geo_data, reps_data):
    r = await client.get(f"/api/v1/representatives?location_id={geo_data['T-JH-KOD-V1']}")
    assert r.status_code == 200
    got = titles(r.json()["offices"])
    for t in (
        "Test Member of Parliament",
        "Test Member of Legislative Assembly",
        "Test District Magistrate",
        "Test Block Development Officer",
        "Test Executive Engineer Roads",
    ):
        assert t in got
    levels = [o["level"] for o in r.json()["offices"]]
    assert levels == sorted(levels, key=["national", "state", "district", "local"].index)  # national first
    patna = await client.get(f"/api/v1/representatives?location_id={geo_data['T-BR-PAT-B1']}")
    assert patna.json()["offices"] == []  # no Jharkhand office leaks into Bihar
    assert (await client.get("/api/v1/representatives?location_id=00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_partial_constituencies_are_flagged_not_assumed(client, geo_data, reps_data):
    offices = (await client.get(f"/api/v1/representatives?location_id={geo_data['T-JH-KOD-B1']}")).json()["offices"]
    by = {o["title"]: o for o in offices}
    assert by["Test Border MLA"]["constituency_partial"] is True
    assert by["Test Member of Legislative Assembly"]["constituency_partial"] is False


async def test_holders_are_current_only_with_sources_and_unverified_by_default(client, geo_data, reps_data):
    d = (await client.get(f"/api/v1/representatives/{reps_data['Test Member of Parliament']}")).json()
    assert [h["full_name"] for h in d["holders"]] == ["Test Person One"]
    assert [h["full_name"] for h in d["past_holders"]] == ["Test Person Zero"]
    h = d["holders"][0]
    assert h["source_url"].startswith("https://") and h["verified"] is False and h["is_current"] is True
    assert h["official_contact"] == {"email": "one@example.test", "website": "https://example.test/one"}
    assert d["responsibilities"] and d["responsibilities_source_url"].startswith("https://")
    assert d["constituency"] == "Test Koderma Lok Sabha"
    assert (await client.get("/api/v1/representatives/00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_only_reviewers_verify_and_the_verifier_is_recorded(client, sms, engine, reps_data):
    holder = (await client.get(f"/api/v1/representatives/{reps_data['Test Member of Legislative Assembly']}")).json()["holders"][
        0
    ]
    cit = await new_phone_user(client, sms)
    assert (
        await client.post(f"/api/v1/representatives/holders/{holder['id']}/verify", headers=cit["headers"])
    ).status_code == 403
    assert (await client.post(f"/api/v1/representatives/holders/{holder['id']}/verify")).status_code == 401
    rev = await new_phone_user(client, sms)
    make_reviewer(engine, rev)
    assert (
        await client.post(f"/api/v1/representatives/holders/{holder['id']}/verify", headers=rev["headers"])
    ).status_code == 204
    after = (await client.get(f"/api/v1/representatives/{reps_data['Test Member of Legislative Assembly']}")).json()["holders"][0]
    assert after["verified"] is True and after["verified_at"]
    with engine.connect() as c:
        assert c.execute(
            sa.text("select verified_by_id is not null from office_holders where id=:i"), {"i": holder["id"]}
        ).scalar()
    assert (
        await client.post("/api/v1/representatives/holders/00000000-0000-0000-0000-000000000000/verify", headers=rev["headers"])
    ).status_code == 404


async def test_search_by_name_or_title(client, reps_data):
    r = await client.get("/api/v1/representatives/search?q=Person Two")
    assert titles(r.json()) == ["Test Member of Legislative Assembly"]
    assert "Test District Magistrate" in titles((await client.get("/api/v1/representatives/search?q=magistrate")).json())
    assert (await client.get("/api/v1/representatives/search?q=a")).status_code == 422
    assert (await client.get("/api/v1/representatives/search?q=%25%25")).json() == []  # wildcards are not interpreted


async def test_routing_rules_are_listed_most_specific_first_with_sources(client, geo_data, reps_data):
    rules = (await client.get(f"/api/v1/representatives/routing?location_id={geo_data['T-JH-KOD-B1']}&category=roads")).json()
    assert [r["office"] or r["department"] for r in rules] == ["Test District Magistrate", "Test Public Works Department"]
    assert all(r["source_url"].startswith("https://") for r in rules)
    assert (
        await client.get(f"/api/v1/representatives/routing?location_id={geo_data['T-BR-PAT-B1']}&category=roads")
    ).json() == []


# ------------------------------------------------------------------ issues pick up responsibility
BODY = {"category": "roads", "body": "x"}


async def report(client, u, title, **kw):
    r = await client.post(
        "/api/v1/issues", json={"title": title, "body": f"Details for {title}", "category": "roads", **kw}, headers=u["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_issue_is_routed_by_the_most_specific_published_rule_only(client, sms, geo_data, reps_data):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    roads = await report(client, kod, "Routing check for roads")
    assert roads["responsibility"]["office"] == "Test District Magistrate" and roads["responsibility"]["basis"] == "routing_rule"
    assert roads["responsibility"]["source_url"] == "https://example.test/routing/roads-district"
    garbage = await report(client, kod, "Routing check for garbage", category="garbage_sanitation")
    assert garbage["responsibility"]["office"] == "Test Block Development Officer"
    none = await report(client, kod, "Routing check with no rule", category="agriculture")
    assert none["responsibility"] is None
    pat = await new_phone_user(client, sms, geo_data["T-BR-PAT-B1"])
    assert (await report(client, pat, "Routing check in Patna"))["responsibility"] is None


async def test_ambiguous_rules_leave_responsibility_empty(client, sms, geo_data, reps_data, engine):
    with engine.begin() as c:
        for who in ("Test District Magistrate", "Test Block Development Officer"):
            c.execute(
                sa.text(
                    "insert into category_routing (id, category, location_id, office_id, source_url) select gen_random_uuid(), 'education', :l, id, 'https://example.test/r' from offices where title=:t"
                ),
                {"l": geo_data["T-JH-KOD-B1"], "t": who},
            )
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    assert (await report(client, kod, "Two rules tie for education", category="education"))["responsibility"] is None


async def test_reviewer_can_set_responsibility_and_it_is_recorded(client, sms, geo_data, reps_data, engine):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = (await report(client, kod, "Reviewer sets responsibility", category="employment"))["post"]["id"]
    url = f"/api/v1/issues/{pid}/responsibility"
    body = {"office_id": reps_data["Test Block Development Officer"]}
    assert (await client.put(url, json=body, headers=kod["headers"])).status_code == 403
    rev = await new_phone_user(client, sms)
    make_reviewer(engine, rev)
    r = await client.put(url, json=body, headers=rev["headers"])
    assert (
        r.status_code == 200
        and r.json()["responsibility"]["basis"] == "reviewer"
        and r.json()["responsibility"]["office"] == "Test Block Development Officer"
    )
    assert (await client.put(url, json={}, headers=rev["headers"])).status_code == 422
    assert (
        await client.put(url, json={"office_id": "00000000-0000-0000-0000-000000000000"}, headers=rev["headers"])
    ).status_code == 404
    with engine.connect() as c:
        assert c.execute(sa.text("select responsibility_set_by_id is not null from issues where post_id=:i"), {"i": pid}).scalar()


async def test_verified_office_holder_can_answer_officially_but_only_for_their_office(client, sms, geo_data, reps_data, engine):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = (await report(client, kod, "Official response check"))["post"]["id"]  # routed to the District Magistrate
    dm = await new_phone_user(client, sms)
    url = f"/api/v1/issues/{pid}/updates"
    assert (await client.post(url, json={"body": "We are on it"}, headers=dm["headers"])).status_code == 403  # not linked yet
    with engine.begin() as c:  # an admin links the account to the holder, unverified at first
        c.execute(
            sa.text(
                "update office_holders set claimed_user_id=(select user_id from user_profiles where username=:n), verified_at=null where full_name='Test Officer Three'"
            ),
            {"n": dm["username"]},
        )
    assert (
        await client.post(url, json={"body": "We are on it"}, headers=dm["headers"])
    ).status_code == 403  # unverified link does nothing
    with engine.begin() as c:
        c.execute(sa.text("update office_holders set verified_at=now() where full_name='Test Officer Three'"))
    r = await client.post(url, json={"body": "Team assigned", "new_status": "acknowledged"}, headers=dm["headers"])
    assert r.status_code == 201, r.text
    up = r.json()["updates"][-1]
    assert up["is_official_response"] is True and up["new_status"] == "acknowledged" and r.json()["status"] == "acknowledged"
    assert "closed" not in r.json()["allowed_statuses"] and "in_progress" in r.json()["allowed_statuses"]
    assert (await client.post(url, json={"body": "done", "new_status": "closed"}, headers=dm["headers"])).status_code == 422
    assert (
        await client.post(url, json={"body": "fact", "claim_type": "verified_fact"}, headers=dm["headers"])
    ).status_code == 403
    # an issue routed elsewhere is out of their hands
    other = (await report(client, kod, "Not the magistrate's issue", category="garbage_sanitation"))["post"]["id"]
    assert (await client.post(f"/api/v1/issues/{other}/updates", json={"body": "ours"}, headers=dm["headers"])).status_code == 403
    # the reporter still sees honest labelling: the official response is flagged, the reporter's allegation is unchanged
    d = (await client.get(f"/api/v1/issues/{pid}")).json()
    assert d["post"]["claim_type"] == "user_allegation"


async def test_expired_terms_lose_official_standing(client, sms, geo_data, reps_data, engine):
    kod = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = (await report(client, kod, "Expired term check"))["post"]["id"]
    dm = await new_phone_user(client, sms)
    with engine.begin() as c:
        c.execute(
            sa.text(
                "update office_holders set claimed_user_id=(select user_id from user_profiles where username=:n), verified_at=now(), term_end='2025-06-01' where full_name='Test Officer Three'"
            ),
            {"n": dm["username"]},
        )
    assert (await client.post(f"/api/v1/issues/{pid}/updates", json={"body": "hello"}, headers=dm["headers"])).status_code == 403
    with engine.begin() as c:
        c.execute(sa.text("update office_holders set term_end=null where full_name='Test Officer Three'"))


# ------------------------------------------------------------------ importer
def test_importer_is_idempotent_and_rejects_unsourced_rows(engine, geo_data, reps_data, tmp_path):
    with Session(engine) as s:
        again = import_directory(s, FIX)
    assert again.errors == [] and again.created == 0 and again.unchanged > 0

    (tmp_path / "offices.csv").write_text(
        "title,kind,level,location_lgd,constituency_kind,constituency_state_lgd,constituency_code,department,responsibilities,responsibilities_source_url\nImporter Test Office,appointed,district,T-JH-KOD,,,,,,\n"
    )
    (tmp_path / "holders.csv").write_text(
        "office_title,office_area,full_name,party,term_start,term_end,source_url,email,phone,website,photo_url\n"
        "Importer Test Office,,No Source,,2025-01-01,,,,,,\n"
        "Importer Test Office,,Bad Url,,2025-01-01,,javascript:alert(1),,,,\n"
        "Importer Test Office,,Bad Dates,,2025-01-01,2024-01-01,https://example.test/x,,,,\n"
        "Missing Office,,Someone,,2025-01-01,,https://example.test/x,,,,\n"
    )
    with Session(engine) as s:
        rep = import_directory(s, tmp_path)
        assert len(rep.errors) == 4 and rep.created == 0  # nothing is written when any row is bad
        assert s.scalar(sa.text("select count(*) from offices where title='Importer Test Office'")) == 0


def test_importer_refuses_unknown_locations_and_unsourced_routing(engine, geo_data, reps_data, tmp_path):
    (tmp_path / "routing.csv").write_text(
        "category,location_lgd,office_title,office_area,department,source_url\nroads,T-NOPE,Test District Magistrate,,,https://example.test/x\nroads,T-JH,Test District Magistrate,,,\n"
    )
    with Session(engine) as s:
        rep = import_directory(s, tmp_path)
    assert len(rep.errors) >= 2


def test_fixture_files_exist():
    assert (FIX / "holders.csv").exists()
    pytest.importorskip("csv")
