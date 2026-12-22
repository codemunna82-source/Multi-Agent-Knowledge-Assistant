import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import current_user, optional_user
from app.core.storage import ObjectStore, get_store
from app.db.models import User
from app.db.session import get_session
from app.modules.posts import service as posts
from app.modules.posts.schemas import FeedPage
from app.modules.social import service
from app.modules.social.schemas import (
    CommentIn,
    CommentOut,
    CommentPage,
    EngagementOut,
    FollowItem,
    FollowOut,
    MarkReadIn,
    NotificationPage,
    UnreadOut,
)

Limit = Query(20, ge=1, le=50)
engage = APIRouter(prefix="/posts", tags=["engagement"])
comments = APIRouter(tags=["comments"])
follows = APIRouter(prefix="/follows", tags=["follows"])
mine = APIRouter(tags=["me"])
notes = APIRouter(prefix="/notifications", tags=["notifications"])


async def _burst(user: User, what: str, limit: int) -> None:
    await rate_limit.hit(f"rl:{what}:{user.id}", limit=limit, window_seconds=3600)


# ------------------------------------------------------------------ likes / reposts / bookmarks
@engage.put("/{post_id}/like", response_model=EngagementOut)
async def like(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> EngagementOut:
    await _burst(user, "like", 200)
    return await service.like(session, user, post_id, True)


@engage.delete("/{post_id}/like", response_model=EngagementOut)
async def unlike(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> EngagementOut:
    await _burst(user, "like", 200)
    return await service.like(session, user, post_id, False)


@engage.put("/{post_id}/repost", response_model=EngagementOut)
async def repost(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> EngagementOut:
    await _burst(user, "repost", 60)
    return await service.repost(session, user, post_id, True)


@engage.delete("/{post_id}/repost", response_model=EngagementOut)
async def unrepost(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> EngagementOut:
    await _burst(user, "repost", 60)
    return await service.repost(session, user, post_id, False)


@engage.put("/{post_id}/bookmark", response_model=EngagementOut)
async def bookmark(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> EngagementOut:
    return await service.bookmark(session, user, post_id, True)


@engage.delete("/{post_id}/bookmark", response_model=EngagementOut)
async def unbookmark(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> EngagementOut:
    return await service.bookmark(session, user, post_id, False)


# ------------------------------------------------------------------ comments
@engage.get("/{post_id}/comments", response_model=CommentPage)
async def list_comments(
    post_id: uuid.UUID,
    parent_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: int = Limit,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CommentPage:
    """Oldest first, so a conversation reads in order. Pass parent_id for the replies to one comment."""
    items, nxt = await service.list_comments(session, store, viewer, post_id, parent_id, limit, cursor)
    return CommentPage(items=items, next_cursor=nxt)


@engage.post("/{post_id}/comments", response_model=CommentOut, status_code=201)
async def add_comment(
    post_id: uuid.UUID,
    body: CommentIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CommentOut:
    await _burst(user, "comment", 40)
    return await service.add_comment(session, store, user, post_id, body.body, body.parent_id)


@comments.delete("/comments/{comment_id}", status_code=204)
async def delete_comment(
    comment_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    await service.delete_comment(session, user, comment_id)


# ------------------------------------------------------------------ follows
@follows.put("/{kind}/{key}", response_model=FollowOut)
async def follow(
    kind: service.FollowKindT, key: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> FollowOut:
    await _burst(user, "follow", 100)
    return FollowOut(following=await service.set_follow(session, user, kind, key, True))


@follows.delete("/{kind}/{key}", response_model=FollowOut)
async def unfollow(
    kind: service.FollowKindT, key: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> FollowOut:
    await _burst(user, "follow", 100)
    return FollowOut(following=await service.set_follow(session, user, kind, key, False))


@mine.get("/me/following", response_model=list[FollowItem])
async def following(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> list[FollowItem]:
    return await service.following_list(session, user)


@mine.get("/me/bookmarks", response_model=FeedPage)
async def bookmarks(
    cursor: str | None = None,
    limit: int = Limit,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    rows, nxt = await service.my_bookmarks(session, user, limit, cursor)
    return FeedPage(items=await posts.hydrate(session, store, rows, user.id), next_cursor=nxt)


@mine.get("/feed/following", response_model=FeedPage, tags=["feed"])
async def following_feed(
    cursor: str | None = None,
    limit: int = Limit,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    """Chronological posts from what you follow. No ranking."""
    rows, nxt = await service.following_page(session, user.id, limit, cursor)
    return FeedPage(items=await posts.hydrate(session, store, rows, user.id), next_cursor=nxt)


# ------------------------------------------------------------------ notifications
@notes.get("", response_model=NotificationPage)
async def list_notifications(
    cursor: str | None = None,
    limit: int = Limit,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> NotificationPage:
    items, nxt = await service.notifications(session, store, user, limit, cursor)
    return NotificationPage(items=items, next_cursor=nxt)


@notes.get("/unread-count", response_model=UnreadOut)
async def unread(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> UnreadOut:
    return UnreadOut(count=await service.unread_count(session, user))


@notes.post("/read", status_code=204)
async def read(body: MarkReadIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> None:
    await service.mark_read(session, user, body.ids)
