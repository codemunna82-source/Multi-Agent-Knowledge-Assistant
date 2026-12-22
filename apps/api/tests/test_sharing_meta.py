from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.core.config import get_settings
from app.modules.sharing import providers, service
from tests.conftest import new_phone_user
from tests.test_sharing import preview, public_post


class FakeMeta:
    """Stands in for the Facebook Graph API and records every call."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.feed_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        if path.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": "USER-TOKEN"})
        if path.endswith("/me/accounts"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "PAGE1",
                            "name": "Markacho Watch",
                            "access_token": "PAGE-SECRET",
                            "instagram_business_account": {"id": "IG1", "username": "markacho_watch"},
                        }
                    ]
                },
            )
        if path.endswith("/PAGE1/feed"):
            return httpx.Response(
                self.feed_status, json={"id": "PAGE1_999"} if self.feed_status == 200 else {"error": {"code": 190}}
            )
        if path.endswith("/IG1/media"):
            return httpx.Response(200, json={"id": "CONTAINER1"})
        if path.endswith("/IG1/media_publish"):
            return httpx.Response(200, json={"id": "IGMEDIA1"})
        if path.endswith("/IGMEDIA1"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/p/Cabc123/"})
        return httpx.Response(404)

    def to(self, suffix):
        return [c for c in self.calls if c.url.path.endswith(suffix)]


@pytest.fixture
def meta(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "meta_app_id", "appid")
    monkeypatch.setattr(s, "meta_app_secret", "appsecret")
    fake = FakeMeta()
    monkeypatch.setattr(providers, "TRANSPORT", httpx.MockTransport(fake))
    return fake


async def connect_page(client, u, with_instagram=True):
    r = await client.post("/api/v1/share/connect/meta", headers=u["headers"])
    assert r.status_code == 200, r.text
    state = parse_qs(urlparse(r.json()["authorize_url"]).query)["state"][0]
    cb = await client.get("/api/v1/share/callback/meta", params={"state": state, "code": "abc"}, follow_redirects=False)
    assert cb.status_code == 302 and cb.headers["location"].endswith("share=choose_page")
    return state


async def test_connecting_lists_pages_then_connects_only_the_chosen_one(client, sms, geo_data, meta):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    assert (await client.post("/api/v1/share/connect/meta")).status_code == 401
    state = await connect_page(client, u)
    # the state is single use
    again = await client.get("/api/v1/share/callback/meta", params={"state": state, "code": "abc"}, follow_redirects=False)
    assert again.headers["location"].endswith("share=failed")
    # nothing is connected until the person chooses
    assert (await client.get("/api/v1/share/accounts", headers=u["headers"])).json() == []
    pages = (await client.get("/api/v1/share/meta/pages", headers=u["headers"])).json()
    assert pages == [{"id": "PAGE1", "name": "Markacho Watch", "instagram_username": "markacho_watch"}]
    assert "PAGE-SECRET" not in str(pages)
    bad = await client.post("/api/v1/share/meta/pages", json={"page_id": "OTHER"}, headers=u["headers"])
    assert bad.status_code == 404
    ok = await client.post("/api/v1/share/meta/pages", json={"page_id": "PAGE1", "with_instagram": True}, headers=u["headers"])
    assert ok.status_code == 200 and {a["platform"] for a in ok.json()} == {"facebook", "instagram"}
    assert "PAGE-SECRET" not in ok.text
    assert (await client.get("/api/v1/share/meta/pages", headers=u["headers"])).json() == []  # the Page list is not kept
    # another person cannot see or use someone else's pending list
    other = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    assert (await client.get("/api/v1/share/meta/pages", headers=other["headers"])).json() == []


async def test_facebook_page_post_needs_preview_and_confirmation_and_never_repeats(client, sms, geo_data, meta):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect_page(client, u)
    await client.post("/api/v1/share/meta/pages", json={"page_id": "PAGE1"}, headers=u["headers"])
    pid = await public_post(client, u)
    job = (await preview(client, u, pid, "facebook")).json()
    assert job["mode"] == "api" and job["state"] == "awaiting_confirmation"
    assert meta.to("/PAGE1/feed") == []  # a preview posts nothing
    wrong = await client.post(f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": "0" * 64}, headers=u["headers"])
    assert wrong.status_code == 409 and meta.to("/PAGE1/feed") == []
    done = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert done.status_code == 200 and done.json()["state"] == "published"
    assert done.json()["external_url"] == "https://www.facebook.com/PAGE1_999"
    sent = meta.to("/PAGE1/feed")
    assert len(sent) == 1
    body = parse_qs(sent[0].content.decode())
    assert (
        body["access_token"] == ["PAGE-SECRET"]
        and body["link"][0].endswith(f"/post/{pid}")
        and "Water supply" in body["message"][0]
    )
    await client.post(f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"])
    assert len(meta.to("/PAGE1/feed")) == 1  # a repeated tap never posts twice


async def test_a_rejected_facebook_post_is_recorded_as_failed(client, sms, geo_data, meta):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect_page(client, u)
    await client.post("/api/v1/share/meta/pages", json={"page_id": "PAGE1"}, headers=u["headers"])
    pid = await public_post(client, u)
    job = (await preview(client, u, pid, "facebook")).json()
    meta.feed_status = 400
    r = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert r.json()["state"] == "failed"


async def test_instagram_needs_a_photo_and_publishes_in_two_steps(client, sms, geo_data, meta, monkeypatch):
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    await connect_page(client, u)
    await client.post("/api/v1/share/meta/pages", json={"page_id": "PAGE1", "with_instagram": True}, headers=u["headers"])
    pid = await public_post(client, u)
    text_only = (await preview(client, u, pid, "instagram")).json()
    assert text_only["mode"] == "manual" and "need a photo" in text_only["manual_note"]

    async def fake_image(session, post_id):
        return "https://cdn.example.test/public/abc.jpg"

    monkeypatch.setattr(service, "_first_image_url", fake_image)
    job = (await preview(client, u, pid, "instagram")).json()
    assert job["mode"] == "api" and meta.to("/IG1/media") == []
    done = await client.post(
        f"/api/v1/share/jobs/{job['id']}/confirm", json={"preview_sha": job["preview_sha"]}, headers=u["headers"]
    )
    assert done.json()["state"] == "published" and done.json()["external_url"] == "https://www.instagram.com/p/Cabc123/"
    create = parse_qs(meta.to("/IG1/media")[0].content.decode())
    assert create["image_url"] == ["https://cdn.example.test/public/abc.jpg"] and "Water supply" in create["caption"][0]
    assert parse_qs(meta.to("/IG1/media_publish")[0].content.decode())["creation_id"] == ["CONTAINER1"]


async def test_without_meta_settings_facebook_and_instagram_stay_manual(client, sms, geo_data, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "meta_app_id", "")
    monkeypatch.setattr(s, "meta_app_secret", "")
    u = await new_phone_user(client, sms, geo_data["T-JH-KOD-B1"])
    assert (await client.get("/api/v1/share/config")).json()["platforms"]["facebook"] == "manual"
    assert (await client.post("/api/v1/share/connect/meta", headers=u["headers"])).status_code == 503
