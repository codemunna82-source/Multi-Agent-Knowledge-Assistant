import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.models import User
from app.db.models.enums import UserRole, UserStatus
from app.db.session import get_session

UNAUTHENTICATED = AppError("unauthenticated", "Sign in required", 401)


def client_ip(request: Request) -> str | None:
    # Behind ALB: the last X-Forwarded-For entry is the one our load balancer appended.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[-1].strip() or None
    return request.client.host if request.client else None


async def _authenticate(request: Request, session: AsyncSession) -> User:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise UNAUTHENTICATED
    try:
        claims = decode_access_token(token)
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise UNAUTHENTICATED from exc
    user = await session.get(User, user_id)
    if user is None or user.status == UserStatus.deleted:
        raise UNAUTHENTICATED
    return user


async def current_user(request: Request, session: AsyncSession = Depends(get_session)) -> User:
    user = await _authenticate(request, session)
    if user.status != UserStatus.active:
        raise UNAUTHENTICATED
    return user


async def user_even_if_suspended(request: Request, session: AsyncSession = Depends(get_session)) -> User:
    """Only for reading moderation notices and filing an appeal. Everything else uses current_user."""
    return await _authenticate(request, session)


def require_roles(*roles: UserRole) -> Callable:
    allowed = set(roles) | {UserRole.super_admin}

    async def _dep(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise AppError("forbidden", "You do not have permission to do this", 403)
        return user

    return _dep


async def optional_user(request: Request, session: AsyncSession = Depends(get_session)) -> User | None:
    """Like current_user, but anonymous visitors (and bad tokens) simply get None."""
    if not request.headers.get("authorization"):
        return None
    try:
        return await current_user(request, session)
    except AppError:
        return None
