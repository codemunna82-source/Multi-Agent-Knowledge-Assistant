"""Outbound calls to social platforms. Kept small and behind one seam (`TRANSPORT`) so tests never touch the network."""

import base64
import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError

TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests replace this
X_SCOPES = "tweet.write users.read offline.access"
X_URL_LEN = 23  # X counts every link as 23 characters
X_MAX = 280


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=TRANSPORT, timeout=10.0, follow_redirects=False)


# ------------------------------------------------------------- token storage
def _fernet() -> Fernet:
    s = get_settings()
    secret = s.social_token_key or s.jwt_secret  # the fallback is only reachable in local/test
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def seal(tokens: dict) -> bytes:
    return _fernet().encrypt(json.dumps(tokens).encode())


def unseal(blob: bytes) -> dict:
    try:
        return json.loads(_fernet().decrypt(blob))
    except (InvalidToken, ValueError) as exc:
        raise AppError("account_unreadable", "Reconnect this account", 409) from exc


# ------------------------------------------------------------- text and share links
def x_length(text: str, url: str) -> int:
    return len(text) + 1 + X_URL_LEN if url else len(text)


def fit_for_x(text: str, url: str) -> str:
    room = X_MAX - 1 - X_URL_LEN
    return text if len(text) <= room else text[: room - 1].rstrip() + "…"


def manual_intent(platform: str, text: str, url: str, instagram_needs_photo: bool = False) -> tuple[str | None, str]:
    """Links the *user* opens. We publish nothing on these platforms."""
    if platform == "x":
        return "https://twitter.com/intent/tweet?" + urlencode(
            {"text": text, "url": url}, quote_via=quote
        ), "Opens X with this text filled in. You press Post yourself."
    if platform == "facebook":
        return "https://www.facebook.com/sharer/sharer.php?" + urlencode(
            {"u": url}, quote_via=quote
        ), "Opens Facebook's share box with the link. You press Post yourself."
    if instagram_needs_photo:
        return (
            None,
            "Instagram posts need a photo, and this one has none that Instagram can reach. Copy the text and post it yourself.",
        )
    return None, "Instagram does not allow posting links from other apps. Copy the text, then paste it into Instagram yourself."


IG_CAPTION_MAX = 2200


# ------------------------------------------------------------- X (OAuth 2.0 with PKCE)
def x_configured() -> bool:
    s = get_settings()
    return bool(s.x_client_id and s.x_client_secret)


def new_pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def x_authorize_url(state: str, challenge: str) -> str:
    s = get_settings()
    q = {
        "response_type": "code",
        "client_id": s.x_client_id,
        "redirect_uri": s.x_redirect_uri,
        "scope": X_SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return "https://x.com/i/oauth2/authorize?" + urlencode(q, quote_via=quote)


def _basic() -> tuple[str, str]:
    s = get_settings()
    return s.x_client_id, s.x_client_secret


async def _token_call(data: dict) -> dict:
    s = get_settings()
    async with client() as c:
        r = await c.post(f"{s.x_api_base}/2/oauth2/token", data=data, auth=_basic())
    if r.status_code != 200:
        raise AppError("x_auth_failed", "X did not accept the sign-in. Try connecting again.", 502)
    body = r.json()
    exp = datetime.now(UTC) + timedelta(seconds=int(body.get("expires_in", 7200)))
    return {"access": body["access_token"], "refresh": body.get("refresh_token"), "expires_at": exp.isoformat()}


async def x_exchange(code: str, verifier: str) -> dict:
    s = get_settings()
    return await _token_call(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": s.x_redirect_uri,
            "code_verifier": verifier,
            "client_id": s.x_client_id,
        }
    )


async def x_refresh(tokens: dict) -> dict:
    if not tokens.get("refresh"):
        raise AppError("account_expired", "Reconnect your X account", 409)
    return await _token_call(
        {"grant_type": "refresh_token", "refresh_token": tokens["refresh"], "client_id": get_settings().x_client_id}
    )


async def x_me(access: str) -> tuple[str, str]:
    s = get_settings()
    async with client() as c:
        r = await c.get(f"{s.x_api_base}/2/users/me", headers={"Authorization": f"Bearer {access}"})
    if r.status_code != 200:
        raise AppError("x_auth_failed", "Could not read your X account", 502)
    d = r.json()["data"]
    return d["id"], d["username"]


async def x_post(access: str, text: str) -> tuple[int, str | None]:
    """Returns (http_status, tweet id). Never raises on an HTTP error: the caller records it."""
    s = get_settings()
    async with client() as c:
        r = await c.post(f"{s.x_api_base}/2/tweets", json={"text": text}, headers={"Authorization": f"Bearer {access}"})
    if r.status_code in (200, 201):
        return r.status_code, str(r.json()["data"]["id"])
    return r.status_code, None


# ------------------------------------------------------------- Facebook Pages and Instagram (Meta Graph API)
# Meta does not let apps post to personal profiles. What it does allow, after app review: posting to a Facebook *Page* the person
# manages, and publishing an *image* to an Instagram professional account linked to that Page.
META_SCOPES = "pages_show_list,pages_manage_posts,instagram_basic,instagram_content_publish"


def meta_configured() -> bool:
    s = get_settings()
    return bool(s.meta_app_id and s.meta_app_secret)


def meta_authorize_url(state: str) -> str:
    s = get_settings()
    base = s.meta_graph_base.replace("graph.facebook.com", "www.facebook.com")
    q = {
        "client_id": s.meta_app_id,
        "redirect_uri": s.meta_redirect_uri,
        "state": state,
        "scope": META_SCOPES,
        "response_type": "code",
    }
    return f"{base}/dialog/oauth?" + urlencode(q, quote_via=quote)


async def _graph(method: str, path: str, **kw) -> tuple[int, dict]:
    async with client() as c:
        r = await c.request(method, f"{get_settings().meta_graph_base}/{path.lstrip('/')}", **kw)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


async def meta_exchange(code: str) -> str:
    """Code -> short-lived user token -> long-lived user token. Only used to list the person's Pages, then discarded."""
    s = get_settings()
    st, d = await _graph(
        "GET",
        "oauth/access_token",
        params={
            "client_id": s.meta_app_id,
            "client_secret": s.meta_app_secret,
            "redirect_uri": s.meta_redirect_uri,
            "code": code,
        },
    )
    if st != 200 or "access_token" not in d:
        raise AppError("meta_auth_failed", "Facebook did not accept the sign-in. Try connecting again.", 502)
    st, d2 = await _graph(
        "GET",
        "oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": s.meta_app_id,
            "client_secret": s.meta_app_secret,
            "fb_exchange_token": d["access_token"],
        },
    )
    return d2["access_token"] if st == 200 and "access_token" in d2 else d["access_token"]


async def meta_pages(user_token: str) -> list[dict]:
    st, d = await _graph(
        "GET",
        "me/accounts",
        params={
            "fields": "id,name,access_token,instagram_business_account{id,username}",
            "access_token": user_token,
            "limit": 25,
        },
    )
    if st != 200:
        raise AppError("meta_auth_failed", "Could not read your Facebook Pages", 502)
    out = []
    for p in d.get("data", []):
        ig = p.get("instagram_business_account") or {}
        out.append(
            {
                "id": p["id"],
                "name": p["name"],
                "token": p["access_token"],
                "ig_id": ig.get("id"),
                "ig_username": ig.get("username"),
            }
        )
    return out


async def fb_post(page_token: str, page_id: str, message: str, link: str) -> tuple[int, str | None]:
    st, d = await _graph("POST", f"{page_id}/feed", data={"message": message, "link": link, "access_token": page_token})
    return st, (str(d["id"]) if st == 200 and "id" in d else None)


async def ig_post(page_token: str, ig_id: str, image_url: str, caption: str) -> tuple[int, str | None, str | None]:
    """Two steps by Meta's design: create a media container from a public image URL, then publish it."""
    st, d = await _graph("POST", f"{ig_id}/media", data={"image_url": image_url, "caption": caption, "access_token": page_token})
    if st != 200 or "id" not in d:
        return st, None, None
    st, d = await _graph("POST", f"{ig_id}/media_publish", data={"creation_id": d["id"], "access_token": page_token})
    if st != 200 or "id" not in d:
        return st, None, None
    media_id = str(d["id"])
    pst, pd = await _graph("GET", media_id, params={"fields": "permalink", "access_token": page_token})
    return st, media_id, (pd.get("permalink") if pst == 200 else None)
