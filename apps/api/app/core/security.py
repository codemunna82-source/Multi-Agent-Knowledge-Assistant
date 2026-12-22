import hashlib
import hmac
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

_PHONE_RE = re.compile(r"^[6-9]\d{9}$")


class InvalidPhone(ValueError):
    pass


def normalize_indian_phone(raw: str) -> str:
    """Accepts 9876543210, 09876543210, 919876543210, +91 98765 43210. Returns +919876543210."""
    digits = re.sub(r"[\s\-()]", "", raw.strip())
    if digits.startswith("+"):
        if not digits.startswith("+91"):
            raise InvalidPhone("Only Indian mobile numbers are supported")
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not _PHONE_RE.match(digits):
        raise InvalidPhone("Enter a valid 10-digit Indian mobile number")
    return f"+91{digits}"


def _hmac(value: str) -> str:
    return hmac.new(get_settings().jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def hash_otp(phone: str, code: str) -> str:
    return _hmac(f"otp:{phone}:{code}")


def hash_refresh_token(token: str) -> str:
    return _hmac(f"refresh:{token}")


def new_otp(length: int = 6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def create_access_token(user_id: uuid.UUID, role: str) -> tuple[str, int]:
    s = get_settings()
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=s.access_ttl_minutes)
    payload = {"sub": str(user_id), "role": role, "typ": "access", "iat": now, "exp": exp, "jti": uuid.uuid4().hex}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256"), s.access_ttl_minutes * 60


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError on any problem. Algorithm is pinned; 'none' and RS/HS confusion are rejected."""
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub", "typ"]})
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload
