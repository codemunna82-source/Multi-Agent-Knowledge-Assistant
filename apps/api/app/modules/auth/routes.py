from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.deps import client_ip
from app.core.errors import AppError
from app.core.security import InvalidPhone, normalize_indian_phone
from app.db.session import get_session
from app.modules.auth import service
from app.modules.auth.schemas import OtpRequestIn, OtpRequestOut, OtpVerifyIn, TokenOut
from app.modules.auth.sms import SmsSender, get_sms_sender

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "civic_refresh"
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "civic-web"


def _phone(raw: str) -> str:
    try:
        return normalize_indian_phone(raw)
    except InvalidPhone as exc:
        raise AppError("invalid_phone", str(exc), 422, {"phone": str(exc)}) from exc


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE,
        token,
        max_age=s.refresh_ttl_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path="/api/v1/auth",
    )


def _require_csrf_header(value: str | None) -> None:
    """Cookie-authenticated POSTs must carry a custom header. Browsers cannot add it cross-site without a CORS preflight,
    which our allow-list rejects. Combined with SameSite=Strict this blocks CSRF on refresh/logout."""
    if value != CSRF_VALUE:
        raise AppError("csrf_check_failed", "Request blocked", 403)


@router.post("/otp/request", response_model=OtpRequestOut)
async def request_otp(
    body: OtpRequestIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    sms: SmsSender = Depends(get_sms_sender),
) -> OtpRequestOut:
    phone = _phone(body.phone)
    ip = client_ip(request) or "unknown"
    await rate_limit.hit(f"rl:otp:phone:{phone}", limit=3, window_seconds=600)
    await rate_limit.hit(f"rl:otp:ip:{ip}", limit=20, window_seconds=3600)
    # Same response whether or not the number is registered: no account enumeration.
    expires = await service.start_otp(session, sms, phone)
    return OtpRequestOut(expires_in=expires)


@router.post("/otp/verify", response_model=TokenOut)
async def verify_otp(
    body: OtpVerifyIn, request: Request, response: Response, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    phone = _phone(body.phone)
    ip = client_ip(request)
    await rate_limit.hit(f"rl:verify:phone:{phone}", limit=10, window_seconds=600)
    await rate_limit.hit(f"rl:verify:ip:{ip or 'unknown'}", limit=60, window_seconds=3600)
    user, is_new = await service.verify_otp(session, phone, body.code, ip)
    access, ttl, refresh = await service.issue_tokens(session, user, user_agent=request.headers.get("user-agent"))
    await session.commit()
    _set_cookie(response, refresh)
    return TokenOut(access_token=access, expires_in=ttl, is_new_user=is_new)


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    request: Request,
    response: Response,
    civic_refresh: str | None = Cookie(default=None),
    x_requested_with: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    _require_csrf_header(x_requested_with)
    if not civic_refresh:
        raise AppError("invalid_session", "Please sign in again", 401)
    user, access, ttl, new_refresh = await service.rotate_refresh(
        session, civic_refresh, client_ip(request), request.headers.get("user-agent")
    )
    await session.commit()
    _set_cookie(response, new_refresh)
    return TokenOut(access_token=access, expires_in=ttl, is_new_user=False)


@router.post("/logout", status_code=204)
async def logout(
    response: Response,
    civic_refresh: str | None = Cookie(default=None),
    x_requested_with: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> None:
    _require_csrf_header(x_requested_with)
    if civic_refresh:
        await service.revoke_family(session, civic_refresh)
        await session.commit()
    response.delete_cookie(COOKIE, path="/api/v1/auth")
