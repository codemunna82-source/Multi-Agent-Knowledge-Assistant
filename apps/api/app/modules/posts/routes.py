import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import current_user, optional_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import Post, User
from app.db.session import get_session
from app.modules.posts import service
from app.modules.posts.schemas import PostIn, PostOut

router = APIRouter(prefix="/posts", tags=["posts"])


@router.post("", response_model=PostOut, status_code=201)
async def create(
    body: PostIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> PostOut:
    await rate_limit.hit(f"rl:post:h:{user.id}", limit=20, window_seconds=3600)
    await rate_limit.hit(f"rl:post:d:{user.id}", limit=60, window_seconds=86400)
    post = await service.create_post(session, user, body)
    return (await service.hydrate(session, store, [post], user.id))[0]


async def _visible_post(session: AsyncSession, post_id: uuid.UUID, viewer: User | None) -> Post:
    post = await session.get(Post, post_id)
    if post is None:
        raise AppError("not_found", "Post not found", 404)
    rows, _ = await service.page(session, [Post.id == post_id, service.visible_to(viewer.id if viewer else None)], 1, None)
    if not rows:
        raise AppError("not_found", "Post not found", 404)  # private and removed posts look the same as missing ones
    return post


@router.get("/{post_id}", response_model=PostOut)
async def get_post(
    post_id: uuid.UUID,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> PostOut:
    post = await _visible_post(session, post_id, viewer)
    return (await service.hydrate(session, store, [post], viewer.id if viewer else None))[0]


@router.delete("/{post_id}", status_code=204)
async def delete_post(
    post_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    post = await session.get(Post, post_id)
    if post is None or post.author_id != user.id or post.deleted_at is not None:
        raise AppError("not_found", "Post not found", 404)
    post.deleted_at = datetime.now(UTC)
    await session.commit()
