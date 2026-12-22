import hmac
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_otp,
    hash_refresh_token,
    new_otp,
    new_refresh_token,
)
from app.db.models import AuditLog, OtpChallenge, RefreshToken, User
from app.db.models.enums import UserStatus
from app.modules.auth.sms import SmsSender

BAD_CODE = AppError("invalid_code", "That code is incorrect or has expired", 400)


def _now() -> datetime:
    return datetime.now(UTC)


async def audit(session: AsyncSession, action: str, actor_id: uuid.UUID | None, ip: str | None, **meta) -> None:
    session.add(AuditLog(actor_id=actor_id, action=action, ip=ip, meta=meta or None))


async def start_otp(session: AsyncSession, sms: SmsSender, phone: str) -> int:
    s = get_settings()
    code = new_otp()
    # Invalidate earlier unconsumed codes so only the newest works.
    await session.execute(
        update(OtpChallenge)
        .where(OtpChallenge.phone_e164 == phone, OtpChallenge.consumed_at.is_(None))
        .values(consumed_at=_now())
    )
    session.add(
        OtpChallenge(phone_e164=phone, code_hash=hash_otp(phone, code), expires_at=_now() + timedelta(minutes=s.otp_ttl_minutes))
    )
    await session.commit()
    await sms.send_otp(phone, code)
    return s.otp_ttl_minutes * 60


async def verify_otp(session: AsyncSession, phone: str, code: str, ip: str | None) -> tuple[User, bool]:
    s = get_settings()
    ch = (
        await session.execute(
            select(OtpChallenge)
            .where(OtpChallenge.phone_e164 == phone, OtpChallenge.consumed_at.is_(None))
            .order_by(OtpChallenge.created_at.desc())
            .limit(1)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if ch is None or ch.expires_at <= _now():
        raise BAD_CODE
    if ch.attempts >= s.otp_max_attempts:
        ch.consumed_at = _now()
        await session.commit()
        raise BAD_CODE
    ch.attempts += 1
    if not hmac.compare_digest(ch.code_hash, hash_otp(phone, code)):
        if ch.attempts >= s.otp_max_attempts:
            ch.consumed_at = _now()
        await session.commit()
        raise BAD_CODE
    ch.consumed_at = _now()

    user = (await session.execute(select(User).where(User.phone_e164 == phone))).scalar_one_or_none()
    is_new = user is None
    if user is None:
        user = User(phone_e164=phone)
        session.add(user)
        await session.flush()
    if user.status == UserStatus.deleted:  # a suspended person may still sign in, only to read notices and appeal
        await session.commit()
        raise AppError("account_unavailable", "This account cannot sign in", 403)
    user.last_seen_at = _now()
    await audit(session, "auth.login", user.id, ip, new_user=is_new)
    return user, is_new


async def issue_tokens(
    session: AsyncSession, user: User, *, family_id: uuid.UUID | None = None, user_agent: str | None = None
) -> tuple[str, int, str]:
    """Returns (access_token, expires_in, refresh_token). Caller commits."""
    s = get_settings()
    refresh = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_refresh_token(refresh),
            expires_at=_now() + timedelta(days=s.refresh_ttl_days),
            user_agent=(user_agent or "")[:200] or None,
        )
    )
    access, ttl = create_access_token(user.id, user.role.value)
    return access, ttl, refresh


async def rotate_refresh(session: AsyncSession, token: str, ip: str | None, user_agent: str | None) -> tuple[User, str, int, str]:
    row = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token)).with_for_update())
    ).scalar_one_or_none()
    invalid = AppError("invalid_session", "Please sign in again", 401)
    if row is None:
        raise invalid
    if row.revoked_at is not None:
        # A rotated-out token was replayed: assume theft and kill every session in this family.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_now())
        )
        await audit(session, "auth.refresh_reuse_detected", row.user_id, ip, family_id=str(row.family_id))
        await session.commit()
        raise invalid
    if row.expires_at <= _now():
        raise invalid
    user = await session.get(User, row.user_id)
    if user is None or user.status == UserStatus.deleted:
        raise invalid
    row.revoked_at = _now()
    access, ttl, refresh = await issue_tokens(session, user, family_id=row.family_id, user_agent=user_agent)
    return user, access, ttl, refresh


async def revoke_family(session: AsyncSession, token: str) -> None:
    row = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token)))
    ).scalar_one_or_none()
    if row:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_now())
        )
