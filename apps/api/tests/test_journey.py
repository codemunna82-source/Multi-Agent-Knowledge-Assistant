"""One story through every module, the way a real neighbourhood would use it. If this passes, the pieces fit together."""

import json

import pytest
import sqlalchemy as sa

from app.core.config import get_settings
from tests.conftest import new_phone_user
from tests.test_moderation import act, find, report, staff
from tests.test_trending import aged_users, like_all, spread, trend

KOD, PAT = "T-JH-KOD-B1", "T-BR-PAT-B1"


@pytest.fixture(autouse=True)
def fresh_trends(monkeypatch):
    monkeypatch.setattr(get_settings(), "trend_max_age_seconds", 0)


async def test_a_neighbourhood_story(client, sms, geo_data, engine):
    # 1. A resident reports a broken road. It is public, labelled as their allegation, and nobody is blamed by default.
    asha = await new_phone_user(client, sms, geo_data[KOD])
    r = await client.post(
        "/api/v1/issues",
        json={
            "title": "Culvert collapsed on the school road",
            "category": "roads",
            "body": "The culvert near the school has fallen in. Children cannot cross safely.",
        },
        headers=asha["headers"],
    )
    assert r.status_code == 201, r.text
    issue = r.json()["post"]["id"]
    assert r.json()["post"]["claim_type"] == "user_allegation" and not r.json()["post"]["issue"].get("responsible_office")

    # 2. A neighbour searching for the same problem is pointed at the existing report instead of filing a duplicate.
    ravi = await new_phone_user(client, sms, geo_data[KOD])
    sim = await client.get(
        "/api/v1/issues/similar",
        params={"title": "Culvert collapsed school road", "location_id": geo_data[KOD]},
        headers=ravi["headers"],
    )
    assert any(s["post_id"] == issue for s in sim.json())

    # 3. A campaign is started for the cause and linked to the issue.
    c = await client.post(
        "/api/v1/campaigns",
        json={
            "title": "Rebuild the school culvert",
            "description": "Fix it before the monsoon.",
            "hashtag": "RebuildMarkachoCulvert",
            "location_id": geo_data["T-JH-KOD"],
            "issue_ids": [issue],
        },
        headers=asha["headers"],
    )
    assert c.status_code == 201, c.text
    camp = c.json()["id"]

    # 4. Six long-standing residents from different places join in. The issue and the campaign both trend, with the reason shown.
    crowd = await aged_users(client, sms, engine, [geo_data[KOD], geo_data[PAT], geo_data["T-JH-KOD"]] * 2)
    await like_all(client, issue, crowd)
    for i, u in enumerate(crowd[:3]):
        await client.post(f"/api/v1/posts/{issue}/comments", json={"body": f"Same problem for us {i}"}, headers=u["headers"])
    for u in crowd:
        await client.put(f"/api/v1/campaigns/{camp}/membership", headers=u["headers"])
        await client.post(
            "/api/v1/posts", json={"body": f"Please fix it, from {u['username']} #RebuildMarkachoCulvert"}, headers=u["headers"]
        )
    spread(engine, issue, [1, 2, 3, 5, 8, 11])
    with engine.begin() as cx:
        cx.execute(
            sa.text("update campaign_members set joined_at = now() - (random() * interval '10 hours') where campaign_id=:i"),
            {"i": camp},
        )
        cx.execute(
            sa.text(
                "update posts set created_at = now() - (random() * interval '10 hours') where body like '%#RebuildMarkachoCulvert'"
            )
        )
    issues = await trend(client, geo_data["T-JH-KOD"])
    assert issue in [i["post_id"] for i in issues["items"]]
    camps = await trend(client, geo_data["T-JH-KOD"], subject="campaign")
    assert camp in [i["campaign_id"] for i in camps["items"]]
    assert (await client.get("/api/v1/trending/methodology")).status_code == 200

    # 5. Someone posts an unfair, unsupported accusation about a named person; a moderator puts it on hold after a report, and the author appeals.
    troll = await new_phone_user(client, sms, geo_data[KOD])
    mod = await staff(client, sms, engine, geo_data, "content_moderator")
    mod2 = await staff(client, sms, engine, geo_data, "content_moderator")
    bad = (
        await client.post(
            "/api/v1/posts", json={"body": "Ramesh the clerk is a thief #RebuildMarkachoCulvert"}, headers=troll["headers"]
        )
    ).json()["id"]
    await report(client, ravi, bad, "unsupported_allegation")
    rid = (await find(client, mod, bad))[0]["id"]
    assert (await act(client, mod, rid, "hold", "unsupported_allegation", "Please add evidence or rephrase")).status_code == 200
    assert (await client.get(f"/api/v1/posts/{bad}")).status_code == 404
    notice = (await client.get("/api/v1/me/moderation", headers=troll["headers"])).json()["items"][0]
    ap = await client.post(
        "/api/v1/appeals",
        json={"moderation_action_id": notice["id"], "statement": "I saw him take money and have a witness who will confirm."},
        headers=troll["headers"],
    )
    assert ap.status_code == 201
    assert (
        await client.post(f"/api/v1/admin/appeals/{ap.json()['id']}/decide", json={"decision": "upheld"}, headers=mod2["headers"])
    ).status_code == 200  # a second moderator reads it and keeps the hold

    # 6. Someone affected asks for a reply on the issue; it appears only after review, and it does not change the original.
    official = await new_phone_user(client, sms, geo_data[KOD])
    cr = await client.post(
        f"/api/v1/posts/{issue}/corrections",
        json={"statement": "The culvert belongs to the district road division; a repair order was issued on 12 December."},
        headers=official["headers"],
    )
    assert cr.status_code == 201
    assert (await client.get(f"/api/v1/posts/{issue}/corrections")).json() == []
    assert (
        await client.post(f"/api/v1/admin/corrections/{cr.json()['id']}/decide", json={"accept": True}, headers=mod["headers"])
    ).status_code == 204
    shown = (await client.get(f"/api/v1/posts/{issue}/corrections")).json()
    assert len(shown) == 1 and (await client.get(f"/api/v1/posts/{issue}")).json()["body"].startswith("The culvert")

    # 7. The issue is shared: with no X account connected, the person gets a link they post themselves. Nothing is sent for them.
    share = await client.post(
        "/api/v1/share/preview", json={"subject": "campaign", "id": camp, "platform": "x"}, headers=asha["headers"]
    )
    assert share.json()["mode"] == "manual" and share.json()["state"] == "unsupported"

    # 8. The reporter leaves: their data is exported, then erased. The campaign and the public record stay, without them.
    exp = json.loads((await client.get("/api/v1/me/export", headers=asha["headers"])).text)
    assert {p["id"] for p in exp["posts"]} >= {issue} and exp["campaigns_created"][0]["title"] == "Rebuild the school culvert"
    assert (await client.post("/api/v1/me/delete", json={"confirm": "DELETE"}, headers=asha["headers"])).status_code == 204
    assert (await client.get(f"/api/v1/posts/{issue}")).status_code == 404
    detail = (await client.get(f"/api/v1/campaigns/{camp}")).json()
    assert detail["title"] == "Rebuild the school culvert" and detail["creator"]["display_name"] == "Deleted user"
    # 9. Staff can see all of it happened, without anyone's phone number.
    sup = await staff(client, sms, engine, geo_data, "super_admin")
    log = (await client.get("/api/v1/admin/audit", params={"limit": 100}, headers=sup["headers"])).text
    assert "moderation.hold" in log and "privacy.erase" in log and "+91" not in log
    stats = (await client.get("/api/v1/admin/stats", headers=sup["headers"])).json()
    assert stats["open_reports"] >= 0 and stats["users_total"] >= 1
