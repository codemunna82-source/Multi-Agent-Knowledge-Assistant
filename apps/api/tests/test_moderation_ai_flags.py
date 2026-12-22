from app.modules.ai import client as ai_client
from tests.conftest import new_phone_user
from tests.test_moderation import KOD, find, post, report, staff


class Fake:
    model_id = "fake"

    async def complete(self, system, user, max_tokens=500):
        return '{"flags": ["spam", "made_up_kind"]}'

    async def embed(self, text):
        return [0.0] * 1024


async def _reported(client, sms, geo_data, engine, body):
    author = await new_phone_user(client, sms, geo_data[KOD])
    pid = await post(client, author, body)
    reporter = await new_phone_user(client, sms, geo_data[KOD])
    assert (await report(client, reporter, pid)).status_code == 201
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    rid = (await find(client, mod, pid))[0]["id"]
    return mod, rid, author


async def test_moderator_sees_rule_and_ai_suggestions_that_never_act(client, sms, geo_data, engine):
    mod, rid, author = await _reported(client, sms, geo_data, engine, "Call me on 9876543210 for cheap offers")
    r = await client.get(f"/api/v1/admin/reports/{rid}/ai-flags", headers=mod["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["ai_enabled"] is False and {f["kind"] for f in body["flags"]} == {"phone_number"}  # rules work without AI
    assert "Automatic suggestions" in body["notice"]

    ai_client.set_backend(Fake())
    try:
        kinds = {
            f["kind"]: f["source"]
            for f in (await client.get(f"/api/v1/admin/reports/{rid}/ai-flags", headers=mod["headers"])).json()["flags"]
        }
    finally:
        ai_client.set_backend(None)
    assert kinds == {"phone_number": "rule", "spam": "ai"}  # unknown labels from the model are dropped
    # nothing changed: the report is still open
    still = await client.get("/api/v1/admin/reports", params={"limit": 50}, headers=mod["headers"])
    assert any(i["id"] == rid and i["status"] == "open" for i in still.json()["items"])


async def test_ai_flags_are_staff_only_and_scoped(client, sms, geo_data, engine):
    mod, rid, author = await _reported(client, sms, geo_data, engine, "an ordinary reported post")
    assert (await client.get(f"/api/v1/admin/reports/{rid}/ai-flags", headers=author["headers"])).status_code == 403
    far = await staff(client, sms, engine, geo_data, "district_moderator", "T-BR-PAT", home="T-BR-PAT")
    assert (await client.get(f"/api/v1/admin/reports/{rid}/ai-flags", headers=far["headers"])).status_code == 404
