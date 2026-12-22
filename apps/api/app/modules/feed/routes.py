import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import current_user, optional_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import Post, User, UserProfile
from app.db.models.enums import PostKind
from app.db.session import get_session
from app.modules.geography import service as geo
from app.modules.posts import service
from app.modules.posts.schemas import FeedPage

router = APIRouter(prefix="/feed", tags=["feed"])
Limit = Query(20, ge=1, le=50)


async def _respond(session, store, viewer, rows, nxt) -> FeedPage:
    return FeedPage(items=await service.hydrate(session, store, rows, viewer.id if viewer else None), next_cursor=nxt)


@router.get("/explore", response_model=FeedPage)
async def explore(
    cursor: str | None = None,
    limit: int = Limit,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    """Newest public posts from everywhere. Chronological: no engagement ranking until trending (phase 7), and never boosting by party."""
    rows, nxt = await service.page(
        session, [Post.kind.in_([PostKind.post, PostKind.issue]), service.visible_to(None)], limit, cursor
    )
    return await _respond(session, store, viewer, rows, nxt)


@router.get("/location/{location_id}", response_model=FeedPage)
async def by_location(
    location_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Limit,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    """Everything posted about this area or anywhere inside it (a district feed includes its blocks and villages)."""
    if await geo.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    rows, nxt = await service.page(session, [service.visible_to(None), service.located_under(location_id)], limit, cursor)
    return await _respond(session, store, viewer, rows, nxt)


@router.get("/home", response_model=FeedPage)
async def home(
    cursor: str | None = None,
    limit: int = Limit,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    """Your district (else state), plus your own posts. People you follow join this in phase 6."""
    profile = await session.get(UserProfile, user.id)
    scope = (profile.district_id or profile.state_id) if profile else None
    mine_or_local = or_(Post.author_id == user.id, service.located_under(scope)) if scope else (Post.author_id == user.id)
    rows, nxt = await service.page(session, [service.visible_to(user.id), mine_or_local], limit, cursor)
    return await _respond(session, store, user, rows, nxt)
