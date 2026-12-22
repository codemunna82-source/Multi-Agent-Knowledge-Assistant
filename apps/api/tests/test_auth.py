import datetime as dt
import uuid

import jwt
import pytest
import sqlalchemy as sa

from app.core.config import get_settings
from app.core.security import InvalidPhone, normalize_indian_phone
from tests.conftest import login

CSRF = {"X-Requested-With": "civic-web"}


@pytest.mark.parametrize(
    "raw",
    ["9876543210", "+91 98765 43210", "919876543210", "09876543210", "98765-43210", " +919876543210 "],
)
def test_phone_normalisation_accepts_common_forms(raw):
    assert normalize_indian_phone(raw) == "+919876543210"


@pytest.mark.parametrize("raw", ["1234567890", "+14155552671", "98765", "98765432101", "abcdefghij", ""])
def test_phone_normalisation_rejects_bad_numbers(raw):
    with pytest.raises(InvalidPhone):
        normalize_indian_phone(raw)


async def test_login_creates_user_and_sets_secure_refresh_cookie(client, sms, phone):
    r = await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200 and r.json()["expires_in"] == 300
    code = sms.codes["+91" + phone]
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": code})
    assert r.status_code == 200
    body = r.json()
    assert body["is_new_user"] is True and body["token_type"] == "bearer"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/v1/auth" in cookie
    assert "refresh" not in body  # never exposed to JavaScript
    # second login is not new
    again = await login(client, sms, phone)
    assert again["body"]["is_new_user"] is False


async def test_codes_and_refresh_tokens_are_stored_hashed(client, sms, phone, engine):
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    code = sms.codes["+91" + phone]
    with engine.connect() as c:
        stored = c.execute(
            sa.text("select code_hash from otp_challenges where phone_e164 = :p"), {"p": "+91" + phone}
        ).scalar_one()
    assert stored != code and len(stored) == 64
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": code})
    refresh_cookie = client.cookies.get("civic_refresh")
    with engine.connect() as c:
        hashes = [x[0] for x in c.execute(sa.text("select token_hash from refresh_tokens"))]
    assert refresh_cookie and refresh_cookie not in hashes and r.status_code == 200


async def test_wrong_code_then_lockout_after_max_attempts(client, sms, phone):
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    good = sms.codes["+91" + phone]
    bad = "000000" if good != "000000" else "111111"
    for _ in range(get_settings().otp_max_attempts):
        r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": bad})
        assert r.status_code == 400 and r.json()["code"] == "invalid_code"
    # even the right code no longer works: the challenge is burned
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": good})
    assert r.status_code == 400


async def test_expired_code_is_rejected(client, sms, phone, engine):
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    with engine.begin() as c:
        c.execute(
            sa.text("update otp_challenges set expires_at = now() - interval '1 minute' where phone_e164 = :p"),
            {"p": "+91" + phone},
        )
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": sms.codes["+91" + phone]})
    assert r.status_code == 400


async def test_new_code_invalidates_previous_and_code_is_single_use(client, sms, phone):
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    first = sms.codes["+91" + phone]
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    second = sms.codes["+91" + phone]
    if first != second:
        assert (await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": first})).status_code == 400
    assert (await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": second})).status_code == 200
    assert (await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": second})).status_code == 400


async def test_otp_request_is_rate_limited_per_phone(client, sms, phone):
    codes = [(await client.post("/api/v1/auth/otp/request", json={"phone": phone})).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert sms.sent == 3  # the blocked request sent no SMS


async def test_otp_request_does_not_reveal_whether_number_is_registered(client, sms, phone):
    await login(client, sms, phone)
    other = "9" + str(uuid.uuid4().int)[:9]
    known = await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    unknown = await client.post("/api/v1/auth/otp/request", json={"phone": other})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()


async def test_invalid_phone_gets_field_error(client):
    r = await client.post("/api/v1/auth/otp/request", json={"phone": "1234567890"})
    assert r.status_code == 422 and "phone" in r.json()["field_errors"]


async def test_refresh_requires_csrf_header_and_rotates(client, sms, phone):
    await login(client, sms, phone)
    assert (await client.post("/api/v1/auth/refresh")).status_code == 403
    old_cookie = client.cookies.get("civic_refresh")
    r = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.cookies.get("civic_refresh") != old_cookie


async def test_replayed_refresh_token_kills_the_whole_family(client, sms, phone, engine):
    await login(client, sms, phone)
    stolen = client.cookies.get("civic_refresh")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 200  # legit rotation
    # attacker replays the old token
    client.cookies.clear()
    client.cookies.set("civic_refresh", stolen, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401
    with engine.connect() as c:
        live = c.execute(
            sa.text(
                "select count(*) from refresh_tokens where revoked_at is null and user_id = (select id from users where phone_e164=:p)"
            ),
            {"p": "+91" + phone},
        ).scalar_one()
        audit = c.execute(sa.text("select count(*) from audit_logs where action = 'auth.refresh_reuse_detected'")).scalar_one()
    assert live == 0 and audit >= 1


async def test_logout_revokes_session(client, sms, phone):
    await login(client, sms, phone)
    token = client.cookies.get("civic_refresh")
    assert (await client.post("/api/v1/auth/logout", headers=CSRF)).status_code == 204
    client.cookies.set("civic_refresh", token, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401


async def test_me_requires_a_valid_access_token(client, sms, phone):
    assert (await client.get("/api/v1/me")).status_code == 401
    assert (await client.get("/api/v1/me", headers={"Authorization": "Bearer nonsense"})).status_code == 401
    s = get_settings()
    now = dt.datetime.now(dt.UTC)
    base = {"sub": str(uuid.uuid4()), "typ": "access", "exp": now + dt.timedelta(minutes=5)}
    expired = jwt.encode({**base, "exp": now - dt.timedelta(minutes=1)}, s.jwt_secret, algorithm="HS256")
    wrong_key = jwt.encode(base, "x" * 40, algorithm="HS256")
    no_alg = jwt.encode(base, None, algorithm="none")
    refresh_typed = jwt.encode({**base, "typ": "refresh"}, s.jwt_secret, algorithm="HS256")
    for bad in (expired, wrong_key, no_alg, refresh_typed):
        r = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {bad}"})
        assert r.status_code == 401, bad
    ok = await login(client, sms, phone)
    r = await client.get("/api/v1/me", headers=ok["headers"])
    assert r.status_code == 200 and r.json()["profile"] is None and r.json()["phone_last4"] == phone[-4:]


async def test_suspended_user_cannot_use_existing_token(client, sms, phone, engine):
    ok = await login(client, sms, phone)
    with engine.begin() as c:
        c.execute(sa.text("update users set status='suspended' where phone_e164=:p"), {"p": "+91" + phone})
    assert (await client.get("/api/v1/me", headers=ok["headers"])).status_code == 401


async def test_role_guard(client, sms, phone, engine):
    from fastapi import Depends

    from app.core.deps import require_roles
    from app.db.models import User
    from app.db.models.enums import UserRole

    @client.app.get("/api/v1/_test/admin")
    async def _admin(user: User = Depends(require_roles(UserRole.state_admin))):
        return {"ok": True}

    ok = await login(client, sms, phone)
    assert (await client.get("/api/v1/_test/admin", headers=ok["headers"])).status_code == 403
    with engine.begin() as c:
        c.execute(sa.text("update users set role='state_admin' where phone_e164=:p"), {"p": "+91" + phone})
    assert (await client.get("/api/v1/_test/admin", headers=ok["headers"])).status_code == 200
    with engine.begin() as c:
        c.execute(sa.text("update users set role='content_moderator' where phone_e164=:p"), {"p": "+91" + phone})
    assert (await client.get("/api/v1/_test/admin", headers=ok["headers"])).status_code == 403
    with engine.begin() as c:
        c.execute(sa.text("update users set role='super_admin' where phone_e164=:p"), {"p": "+91" + phone})
    assert (await client.get("/api/v1/_test/admin", headers=ok["headers"])).status_code == 200


async def test_login_is_audited(client, sms, phone, engine):
    await login(client, sms, phone)
    with engine.connect() as c:
        n = c.execute(
            sa.text(
                "select count(*) from audit_logs a join users u on u.id=a.actor_id where a.action='auth.login' and u.phone_e164=:p"
            ),
            {"p": "+91" + phone},
        ).scalar_one()
    assert n == 1


def test_runtime_refuses_weak_production_config(monkeypatch):
    from app.core.config import Settings

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(env="production").validate_for_runtime()
    with pytest.raises(RuntimeError, match="console SMS"):
        Settings(env="production", jwt_secret="x" * 40, cookie_secure=True).validate_for_runtime()
    with pytest.raises(RuntimeError, match="media storage"):
        Settings(env="production", jwt_secret="x" * 40, cookie_secure=True, sms_backend="sns").validate_for_runtime()
    prod = {"env": "production", "jwt_secret": "x" * 40, "cookie_secure": True, "sms_backend": "sns", "media_backend": "s3"}
    with pytest.raises(RuntimeError, match="VIDEO_BACKEND"):
        Settings(**prod).validate_for_runtime()
    prod["video_backend"] = "ffmpeg"
    with pytest.raises(RuntimeError, match="SOCIAL_TOKEN_KEY"):
        Settings(**prod).validate_for_runtime()
    with pytest.raises(RuntimeError, match="PUBLIC_BASE_URL"):
        Settings(**prod, social_token_key="k" * 40).validate_for_runtime()
    Settings(**prod, social_token_key="k" * 40, public_base_url="https://nagrik.example").validate_for_runtime()
