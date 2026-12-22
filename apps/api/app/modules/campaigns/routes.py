import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import current_user, optional_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import User
from app.db.models.enums import CampaignStatus
from app.db.session import get_session
from app.modules.campaigns import service
from app.modules.campaigns.schemas import CampaignDetail, CampaignIn, CampaignPage, CampaignPatch, MembershipOut
from app.modules.geography import service as geo
from app.modules.posts import service as posts
from app.modules.posts.schemas import FeedPage

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.post("", response_model=CampaignDetail, status_code=201)
async def create(
    body: CampaignIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CampaignDetail:
    await rate_limit.hit(f"rl:campaign:d:{user.id}", limit=3, window_seconds=86400)
    c = await service.create(session, user, body)
    return await service.detail(session, store, c, user)


@router.get("", response_model=CampaignPage)
async def list_campaigns(
    location_id: uuid.UUID | None = None,
    status: CampaignStatus | None = None,
    q: str | None = Query(default=None, max_length=80),
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CampaignPage:
    if location_id and await geo.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    rows, nxt = await service.list_page(session, location_id, status, q, limit, cursor)
    return CampaignPage(items=await service.hydrate(session, store, rows, viewer.id if viewer else None), next_cursor=nxt)


@router.get("/by-tag/{tag}", response_model=CampaignDetail)
async def by_tag(
    tag: str,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CampaignDetail:
    return await service.detail(session, store, await service.by_tag(session, tag), viewer)


@router.get("/{campaign_id}", response_model=CampaignDetail)
async def get_campaign(
    campaign_id: uuid.UUID,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CampaignDetail:
    return await service.detail(session, store, await service._get(session, campaign_id), viewer)


@router.patch("/{campaign_id}", response_model=CampaignDetail)
async def patch_campaign(
    campaign_id: uuid.UUID,
    body: CampaignPatch,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> CampaignDetail:
    c = await service.patch(session, user, campaign_id, body)
    return await service.detail(session, store, c, user)


@router.put("/{campaign_id}/membership", response_model=MembershipOut)
async def join(
    campaign_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> MembershipOut:
    await rate_limit.hit(f"rl:campaign-join:{user.id}", limit=60, window_seconds=3600)
    on, n = await service.set_membership(session, user, campaign_id, True)
    return MembershipOut(member=on, member_count=n)


@router.delete("/{campaign_id}/membership", response_model=MembershipOut)
async def leave(
    campaign_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> MembershipOut:
    on, n = await service.set_membership(session, user, campaign_id, False)
    return MembershipOut(member=on, member_count=n)


@router.get("/{campaign_id}/posts", response_model=FeedPage)
async def campaign_posts(
    campaign_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    """Posts that use the campaign's hashtag, newest first."""
    c = await service._get(session, campaign_id)
    rows, nxt = await posts.page(session, service.post_conditions(c, viewer.id if viewer else None), limit, cursor)
    return FeedPage(items=await posts.hydrate(session, store, rows, viewer.id if viewer else None), next_cursor=nxt)
