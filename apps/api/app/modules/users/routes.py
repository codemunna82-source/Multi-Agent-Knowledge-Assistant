from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import optional_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import Follow, Location, MediaAsset, Post, User, UserProfile
from app.db.models.enums import FollowTarget, ScanStatus, UserStatus, VerificationStatus
from app.db.session import get_session
from app.modules.posts import service
from app.modules.posts.schemas import FeedPage

router = APIRouter(prefix="/users", tags=["users"])


class PublicProfile(BaseModel):
    username: str
    display_name: str
    bio: str | None
    avatar_url: str | None
    verified: bool
    joined_at: datetime
    area: str | None  # never finer than district: a profile must not reveal where someone lives
    post_count: int
    follower_count: int = 0
    following_count: int = 0
    is_following: bool = False


async def _profile(session: AsyncSession, username: str) -> tuple[UserProfile, User]:
    row = (
        await session.execute(
            select(UserProfile, User).join(User, User.id == UserProfile.user_id).where(UserProfile.username == username.lower())
        )
    ).first()
    if row is None or row[1].status != UserStatus.active or row[1].deleted_at is not None:
        raise AppError("not_found", "User not found", 404)
    return row


@router.get("/{username}", response_model=PublicProfile)
async def get_profile(
    username: str,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> PublicProfile:
    profile, user = await _profile(session, username)
    area_id = profile.district_id or profile.state_id
    names = []
    if area_id:
        d = await session.get(Location, area_id)
        names = [d.name_en] if d else []
        if d and d.state_id and d.state_id != d.id and (st := await session.get(Location, d.state_id)):
            names.append(st.name_en)
    avatar = await session.get(MediaAsset, profile.avatar_media_id) if profile.avatar_media_id else None
    count = (
        await session.execute(select(func.count()).select_from(Post).where(Post.author_id == user.id, service.visible_to(None)))
    ).scalar_one()
    return PublicProfile(
        username=profile.username,
        display_name=profile.display_name,
        bio=profile.bio,
        avatar_url=store.public_url(str(avatar.id), avatar.processed_key)
        if avatar and avatar.processed_key and avatar.scan_status == ScanStatus.clean
        else None,
        verified=profile.verification_status == VerificationStatus.verified,
        joined_at=user.created_at,
        area=", ".join(names) or None,
        post_count=count,
        follower_count=(
            await session.scalar(
                select(func.count())
                .select_from(Follow)
                .where(Follow.target_type == FollowTarget.user, Follow.target_id == user.id)
            )
        )
        or 0,
        following_count=(
            await session.scalar(
                select(func.count()).select_from(Follow).where(Follow.user_id == user.id, Follow.target_type == FollowTarget.user)
            )
        )
        or 0,
        is_following=bool(
            viewer
            and await session.scalar(
                select(func.count())
                .select_from(Follow)
                .where(Follow.user_id == viewer.id, Follow.target_type == FollowTarget.user, Follow.target_id == user.id)
            )
        ),
    )


@router.get("/{username}/posts", response_model=FeedPage)
async def user_posts(
    username: str,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    _, user = await _profile(session, username)
    rows, nxt = await service.page(
        session, [Post.author_id == user.id, service.visible_to(viewer.id if viewer else None)], limit, cursor
    )
    return FeedPage(items=await service.hydrate(session, store, rows, viewer.id if viewer else None), next_cursor=nxt)
