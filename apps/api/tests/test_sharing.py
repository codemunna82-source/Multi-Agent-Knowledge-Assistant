import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import sqlalchemy as sa

from app.core.config import get_settings
from app.modules.sharing import providers
from tests.conftest import new_phone_user


class FakeX:
    """Stands in for X. Records every request so tests can prove what was (not) sent."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.tweet_status = 201
        self.token_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        if path == "/2/oauth2/token":
            if self.token_status != 200:
                return httpx.Response(self.token_status, json={})
            return httpx.Response(
                200, json={"access_token": "ACCESS-SECRET-1", "refresh_token": "REFRESH-SECRET-1", "expires_in": 7200}
            )
        if path == "/2/users/me":
            return httpx.Response(200, json={"data": {"id": "x-1001", "username": "asha_in"}})
        if path == "/2/tweets":
            if self.tweet_status != 201:
                return httpx.Response(self.tweet_status, json={"title": "nope"})
            return httpx.Response(201, json={"data": {"id": f"tw{len(self.tweets())}"}})
        return httpx.Response(404)

    def tweets(self):
        return [c for c in self.calls if c.url.path == "/2/tweets"]


@pytest.fixture
def x(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "x_client_id", "cid")
    monkeypatch.setattr(s, "x_client_secret", "csecret")
    fake = FakeX()
    monkeypatch.setattr(providers, "TRANSPORT", httpx.MockTransport(fake))
    return fake


@pytest.fixture
def no_x(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "x_client_id", "")
    monkeypatch.setattr(s, "x_client_secret", "")
    fake = FakeX()
    monkeypatch.setattr(providers, "TRANSPORT", httpx.MockTransport(fake))
    return fake


async def connect(client, u):
    r = await client.post("/api/v1/share/connect/x", headers=u["headers"])
    assert r.status_code == 200, r.text
    state = parse_qs(urlparse(r.json()["authorize_url"]).query)["state"][0]
    cb = await client.get("/api/v1/share/callback/x", params={"state": state, "code": "abc"}, follow_redirects=False)
    assert cb.status_code == 302 and cb.headers["location"].endswith("share=connected"), cb.headers
    return state


async def public_post(client, u, body="Water supply failed in our lane"):
    r = await client.post("/api/v1/posts", json={"body": body, "claim_type": "opinion"}, headers=u["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def preview(client, u, post_id, platform="x", **kw):
    return await client.post(
        "/api/v1/share/preview", json={"subject": "post", "id": post_id, "platform": platform, **kw}, headers=u["headers"]
    )


async def test_without_x_everything_is_manual_and_nothing_is_sent(client, sms, geo_data, no_x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    pid = await public_post(client, u)
    cfg = (await client.get("/api/v1/share/config")).json()
    assert cfg["platforms"] == {"x": "manual", "facebook": "manual", "instagram": "manual"}
    for platform in ("x", "facebook", "instagram"):
        r = await preview(client, u, pid, platform)
        assert r.status_code == 201, r.text
        job = r.json()
        assert job["mode"] == "manual" and job["state"] == "unsupported" and job["external_url"] is None
        assert job["share_url"].endswith(f"/post/{pid}")
    fb = (await preview(client, u, pid, "facebook")).json()
    assert fb["intent_url"].startswith("https://www.facebook.com/sharer/sharer.php?u=")
    ig = (await preview(client, u, pid, "instagram")).json()
    assert ig["intent_url"] is None and "Copy the text" in ig["manual_note"]
    tw = (await preview(client, u, pid, "x")).json()
    assert tw["intent_url"].startswith("https://twitter.com/intent/tweet?text=")
    assert no_x.calls == []  # we never contacted a platform
    # a manual job cannot be "confirmed" into a publish
    r = await client.post(f"/api/v1/share/jobs/{tw['id']}/confirm", json={"preview_sha": tw["preview_sha"]}, headers=u["headers"])
    assert r.status_code == 409


async def test_only_public_things_can_be_shared(client, sms, geo_data, no_x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    other = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    private = (
        await client.post("/api/v1/posts", json={"body": "my private note", "visibility": "private"}, headers=u["headers"])
    ).json()["id"]
    r = await preview(client, u, private)
    assert r.status_code == 422 and r.json()["code"] == "not_shareable"
    pid = await public_post(client, u, "A public post about the well")
    assert (await preview(client, other, pid)).status_code == 201  # anyone may share what anyone can read
    r = await client.post("/api/v1/share/preview", json={"subject": "post", "id": pid, "platform": "x"})
    assert r.status_code == 401
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await preview(client, u, missing)).status_code == 422
    assert (
        await client.post(
            "/api/v1/share/preview", json={"subject": "campaign", "id": missing, "platform": "x"}, headers=u["headers"]
        )
    ).status_code == 422


async def test_issue_share_uses_title_and_never_location(client, sms, geo_data, no_x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    r = await client.post(
        "/api/v1/issues",
        json={
            "title": "Broken culvert near the school",
            "category": "roads",
            "body": "Detailed private-ish description with a landmark",
            "latitude": 24.4672,
            "longitude": 85.5917,
        },
        headers=u["headers"],
    )
    assert r.status_code == 201, r.text
    job = (await preview(client, u, r.json()["post"]["id"], "facebook")).json()
    assert job["preview_text"] == "Broken culvert near the school"
    blob = json.dumps(job)
    assert "24.46" not in blob and "85.59" not in blob


async def test_campaign_share_text(client, sms, geo_data, no_x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    c = (
        await client.post(
            "/api/v1/campaigns",
            json={
                "title": "Light up Markacho",
                "description": "Streetlights",
                "hashtag": "LightUpMarkacho",
                "location_id": geo_data["T-JH-KOD"],
            },
            headers=u["headers"],
        )
    ).json()
    r = await client.post(
        "/api/v1/share/preview", json={"subject": "campaign", "id": c["id"], "platform": "x"}, headers=u["headers"]
    )
    assert r.status_code == 201
    assert r.json()["preview_text"] == "Light up Markacho #LightUpMarkacho" and r.json()["share_url"].endswith(
        f"/campaigns/{c['id']}"
    )


async def test_connect_then_publish_only_after_confirmation(client, sms, geo_data, x, engine):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect(client, u)
    accts = (await client.get("/api/v1/share/accounts", headers=u["headers"])).json()
    assert len(accts) == 1 and accts[0]["handle"] == "asha_in"
    assert "ACCESS-SECRET" not in json.dumps(accts)
    with engine.connect() as c:  # tokens are encrypted at rest
        blob = c.execute(
            sa.text("select token_ciphertext from connected_social_accounts where id=:i"), {"i": accts[0]["id"]}
        ).scalar()
    assert b"ACCESS-SECRET" not in bytes(blob)

    pid = await public_post(client, u, "Drinking water is unsafe in ward 4")
    job = (await preview(client, u, pid, text="Drinking water is unsafe in ward 4. Please look into it.")).json()
    assert job["mode"] == "api" and job["state"] == "awaiting_confirmation" and job["confirmed_at"] is None
    assert x.tweets() == []  # a preview posts nothing

    bad = await client.post(f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": "0" * 64}, headers=u["headers"])
    assert bad.status_code == 409 and bad.json()["code"] == "preview_changed" and x.tweets() == []

    ok = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert ok.status_code == 200, ok.text
    done = ok.json()
    assert (
        done["state"] == "published" and done["external_url"].startswith("https://x.com/i/web/status/") and done["confirmed_at"]
    )
    sent = json.loads(x.tweets()[0].content)["text"]
    assert sent == f"{job['preview_text']}\n{job['share_url']}"
    assert x.tweets()[0].headers["authorization"] == "Bearer ACCESS-SECRET-1"

    again = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert again.status_code == 200 and again.json()["state"] == "published"
    assert len(x.tweets()) == 1  # a repeated tap does not post twice
    with engine.connect() as c:
        events = (
            c.execute(sa.text("select event from social_publish_logs where job_id=:j order by created_at"), {"j": job["id"]})
            .scalars()
            .all()
        )
        audit = c.execute(
            sa.text("select count(*) from audit_logs where action='share.confirm' and target_id=:j"), {"j": job["id"]}
        ).scalar()
    assert events == ["previewed", "confirmed", "published"] and audit == 1
    assert [j["state"] for j in (await client.get("/api/v1/share/jobs", headers=u["headers"])).json()["items"]][0] == "published"


async def test_cancel_and_other_people_cannot_confirm(client, sms, geo_data, x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    other = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect(client, u)
    pid = await public_post(client, u, "Cancel test post about the drain")
    job = (await preview(client, u, pid)).json()
    stolen = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=other["headers"]
    )
    assert stolen.status_code == 404
    assert (await client.post(f"/api/v1/share/jobs/{job['id']}/cancel", headers=u["headers"])).json()["state"] == "cancelled"
    late = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert late.status_code == 409
    assert x.tweets() == []


async def test_platform_rejection_is_recorded_without_secrets(client, sms, geo_data, x, engine):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect(client, u)
    pid = await public_post(client, u, "Rejected post about the pump")
    job = (await preview(client, u, pid)).json()
    x.tweet_status = 403
    r = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert r.status_code == 200 and r.json()["state"] == "failed"
    with engine.connect() as c:
        row = c.execute(
            sa.text("select http_status, detail::text from social_publish_logs where job_id=:j and event='failed'"),
            {"j": job["id"]},
        ).one()
    assert row[0] == 403 and "SECRET" not in row[1] and "platform_rejected" in row[1]
    retry = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert retry.status_code == 409  # a failed share is not silently retried; the person starts a new preview


async def test_expired_token_is_refreshed(client, sms, geo_data, x, engine):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect(client, u)
    aid = (await client.get("/api/v1/share/accounts", headers=u["headers"])).json()[0]["id"]
    with engine.begin() as c:
        blob = c.execute(sa.text("select token_ciphertext from connected_social_accounts where id=:i"), {"i": aid}).scalar()
        t = providers.unseal(bytes(blob))
        t["expires_at"] = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
        c.execute(
            sa.text("update connected_social_accounts set token_ciphertext=:b where id=:i"), {"b": providers.seal(t), "i": aid}
        )
    pid = await public_post(client, u, "Refresh test post about the road")
    job = (await preview(client, u, pid)).json()
    r = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert r.json()["state"] == "published"
    grants = [parse_qs(c.content.decode()).get("grant_type") for c in x.calls if c.url.path == "/2/oauth2/token"]
    assert ["refresh_token"] in grants


async def test_disconnect_destroys_token_and_cancels_pending(client, sms, geo_data, x, engine):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect(client, u)
    aid = (await client.get("/api/v1/share/accounts", headers=u["headers"])).json()[0]["id"]
    pid = await public_post(client, u, "Disconnect test post about the hand pump")
    job = (await preview(client, u, pid)).json()
    assert (await client.delete(f"/api/v1/share/accounts/{aid}", headers=u["headers"])).status_code == 204
    with engine.connect() as c:
        assert c.execute(
            sa.text("select token_ciphertext is null and revoked_at is not null from connected_social_accounts where id=:i"),
            {"i": aid},
        ).scalar()
    assert (await client.get("/api/v1/share/accounts", headers=u["headers"])).json() == []
    r = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert r.status_code == 409 and x.tweets() == []
    assert (await preview(client, u, pid)).json()["mode"] == "manual"  # back to manual sharing
    assert (
        await client.delete(
            f"/api/v1/share/accounts/{aid}", headers=(await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"]))["headers"]
        )
    ).status_code == 404


async def test_oauth_state_is_single_use_and_cancel_is_handled(client, sms, geo_data, x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    state = await connect(client, u)
    replay = await client.get("/api/v1/share/callback/x", params={"state": state, "code": "abc"}, follow_redirects=False)
    assert replay.headers["location"].endswith("share=failed")
    forged = await client.get("/api/v1/share/callback/x", params={"state": "nope", "code": "abc"}, follow_redirects=False)
    assert forged.headers["location"].endswith("share=failed")
    denied = await client.get("/api/v1/share/callback/x", params={"state": "whatever"}, follow_redirects=False)
    assert denied.headers["location"].endswith("share=cancelled")
    x.token_status = 400
    r = await client.post("/api/v1/share/connect/x", headers=u["headers"])
    st = parse_qs(urlparse(r.json()["authorize_url"]).query)["state"][0]
    bad = await client.get("/api/v1/share/callback/x", params={"state": st, "code": "abc"}, follow_redirects=False)
    assert bad.headers["location"].endswith("share=failed")
    q = parse_qs(urlparse(r.json()["authorize_url"]).query)
    assert q["code_challenge_method"] == ["S256"] and "client_secret" not in q


async def test_connect_unavailable_without_credentials(client, sms, geo_data, no_x):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    r = await client.post("/api/v1/share/connect/x", headers=u["headers"])
    assert r.status_code == 503


def test_x_text_fits_and_tokens_round_trip():
    long = "a" * 400
    assert len(providers.fit_for_x(long, "https://x.test/p/1")) + 1 + providers.X_URL_LEN <= providers.X_MAX
    assert providers.fit_for_x("short", "u") == "short"
    assert providers.unseal(providers.seal({"access": "t"})) == {"access": "t"}
