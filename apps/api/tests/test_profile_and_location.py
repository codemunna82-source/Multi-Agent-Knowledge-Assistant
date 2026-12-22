import sqlalchemy as sa

from app.core.config import get_settings
from tests.conftest import login

NOTICE = get_settings().notice_version


def _profile(username="asha_k", **kw):
    return {"username": username, "display_name": "Asha Kumari", "accept_notice_version": NOTICE, **kw}


async def test_create_profile_records_consent_and_normalises_username(client, sms, phone, engine):
    ok = await login(client, sms, phone)
    r = await client.post("/api/v1/me/profile", json=_profile(f"  Asha_{phone[-5:]}  "), headers=ok["headers"])
    assert r.status_code == 201
    assert r.json()["profile"]["username"] == f"asha_{phone[-5:]}"
    with engine.connect() as c:
        row = c.execute(
            sa.text(
                "select purpose, notice_version, granted from consents c join users u on u.id=c.user_id where u.phone_e164=:p"
            ),
            {"p": "+91" + phone},
        ).one()
    assert tuple(row) == ("account", NOTICE, True)


async def test_profile_requires_current_notice_and_valid_username(client, sms, phone):
    ok = await login(client, sms, phone)
    h = ok["headers"]
    assert (await client.post("/api/v1/me/profile", json=_profile(accept_notice_version="old"), headers=h)).status_code == 409
    for bad in ("ab", "has space", "UPPER-dash", "admin", "x" * 31):
        r = await client.post("/api/v1/me/profile", json=_profile(bad), headers=h)
        assert r.status_code == 422, bad


async def test_username_must_be_unique_case_insensitively(client, sms, phone):
    a = await login(client, sms, phone)
    other = "9" + phone[1:-1] + ("1" if phone[-1] != "1" else "2")
    b = await login(client, sms, other)
    name = f"u{phone[-8:]}"
    assert (await client.post("/api/v1/me/profile", json=_profile(name), headers=a["headers"])).status_code == 201
    r = await client.post("/api/v1/me/profile", json=_profile(name.upper()), headers=b["headers"])
    assert r.status_code == 409 and r.json()["code"] == "username_taken"


async def test_set_location_requires_profile_and_auth(client, sms, phone, geo_data):
    body = {"location_id": geo_data["T-JH"]}
    assert (await client.put("/api/v1/me/location", json=body)).status_code == 401
    ok = await login(client, sms, phone)
    assert (await client.put("/api/v1/me/location", json=body, headers=ok["headers"])).status_code == 409


async def test_set_location_fills_ancestor_ids_and_returns_path(client, sms, phone, geo_data, engine):
    ok = await login(client, sms, phone)
    await client.post("/api/v1/me/profile", json=_profile(f"v{phone[-8:]}"), headers=ok["headers"])
    r = await client.put("/api/v1/me/location", json={"location_id": geo_data["T-JH-KOD-V1"]}, headers=ok["headers"])
    assert r.status_code == 200
    path = [(x["level"], x["name_en"]) for x in r.json()["location_path"]]
    assert path == [
        ("country", "India"),
        ("state", "Jharkhand"),
        ("division", "North Chotanagpur"),
        ("district", "Koderma"),
        ("subdivision", "Koderma Sadar"),
        ("block", "Markacho"),
        ("local_body", "Test Panchayat"),
        ("village", "Markacho Village"),
    ]
    with engine.connect() as c:
        row = c.execute(
            sa.text(
                "select state_id, district_id, block_id, home_location_id from user_profiles p join users u on u.id=p.user_id where u.phone_e164=:p"
            ),
            {"p": "+91" + phone},
        ).one()
    assert [str(x) for x in row] == [geo_data["T-JH"], geo_data["T-JH-KOD"], geo_data["T-JH-KOD-B1"], geo_data["T-JH-KOD-V1"]]


async def test_set_location_rejects_country_and_unknown(client, sms, phone, geo_data):
    ok = await login(client, sms, phone)
    await client.post("/api/v1/me/profile", json=_profile(f"w{phone[-8:]}"), headers=ok["headers"])
    for loc in (geo_data["T-IN"], "00000000-0000-0000-0000-000000000000"):
        r = await client.put("/api/v1/me/location", json={"location_id": loc}, headers=ok["headers"])
        assert r.status_code == 422 and r.json()["code"] == "invalid_location"
    assert (await client.put("/api/v1/me/location", json={"location_id": "not-a-uuid"}, headers=ok["headers"])).status_code == 422


async def test_changing_to_a_shallower_location_clears_deeper_ids(client, sms, phone, geo_data):
    ok = await login(client, sms, phone)
    await client.post("/api/v1/me/profile", json=_profile(f"x{phone[-8:]}"), headers=ok["headers"])
    await client.put("/api/v1/me/location", json={"location_id": geo_data["T-JH-KOD-B1"]}, headers=ok["headers"])
    r = await client.put("/api/v1/me/location", json={"location_id": geo_data["T-BR"]}, headers=ok["headers"])
    assert [x["name_en"] for x in r.json()["location_path"]] == ["India", "Bihar"]
