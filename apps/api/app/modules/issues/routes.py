import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import current_user, optional_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import Issue, Post, User
from app.db.models.enums import IssueCategory, IssueStatus, PostKind
from app.db.session import get_session
from app.modules.ai import service as ai_service
from app.modules.geography import service as geo
from app.modules.issues import service
from app.modules.issues.schemas import IssueDetail, IssueIn, ResponsibilityIn, SimilarOut, UpdateIn
from app.modules.posts import service as posts
from app.modules.posts.schemas import FeedPage

router = APIRouter(prefix="/issues", tags=["issues"])


@router.post("", response_model=IssueDetail, status_code=201)
async def report(
    body: IssueIn,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> IssueDetail:
    await rate_limit.hit(f"rl:issue:h:{user.id}", limit=3, window_seconds=3600)
    await rate_limit.hit(f"rl:issue:d:{user.id}", limit=8, window_seconds=86400)
    post = await service.create_issue(session, user, body)
    background.add_task(ai_service.embed_issue_task, post.id)  # no-op while AI is off
    return await service.detail(session, store, post, user)


@router.get("", response_model=FeedPage)
async def list_issues(
    category: IssueCategory | None = None,
    status: IssueStatus | None = None,
    location_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> FeedPage:
    cond = service.list_conditions(viewer.id if viewer else None, category, status)
    if location_id:
        if await geo.get_location(session, location_id) is None:
            raise AppError("not_found", "Location not found", 404)
        cond.append(posts.located_under(location_id))
    rows, nxt = await posts.page(session, cond, limit, cursor)
    return FeedPage(items=await posts.hydrate(session, store, rows, viewer.id if viewer else None), next_cursor=nxt)


@router.get("/similar", response_model=list[SimilarOut])
async def similar(
    title: str = Query(min_length=5, max_length=200),
    location_id: uuid.UUID = Query(),
    category: IssueCategory | None = None,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
) -> list[SimilarOut]:
    if await geo.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    return await service.similar(session, title, category, location_id, viewer.id if viewer else None)


async def _visible_issue(session: AsyncSession, issue_id: uuid.UUID, viewer: User | None) -> tuple[Post, Issue]:
    rows, _ = await posts.page(
        session, [Post.id == issue_id, Post.kind == PostKind.issue, posts.visible_to(viewer.id if viewer else None)], 1, None
    )
    issue = await session.get(Issue, issue_id) if rows else None
    if not rows or issue is None:
        raise AppError("not_found", "Issue not found", 404)
    return rows[0], issue


@router.get("/{issue_id}", response_model=IssueDetail)
async def get_issue(
    issue_id: uuid.UUID,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> IssueDetail:
    post, _ = await _visible_issue(session, issue_id, viewer)
    return await service.detail(session, store, post, viewer)


@router.post("/{issue_id}/updates", response_model=IssueDetail, status_code=201)
async def add_update(
    issue_id: uuid.UUID,
    body: UpdateIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> IssueDetail:
    await rate_limit.hit(f"rl:issue-update:{user.id}", limit=30, window_seconds=3600)
    post, issue = await _visible_issue(session, issue_id, user)
    await service.add_update(session, user, post, issue, body)
    return await service.detail(session, store, post, user)


@router.put("/{issue_id}/responsibility", response_model=IssueDetail)
async def set_responsibility(
    issue_id: uuid.UUID,
    body: ResponsibilityIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> IssueDetail:
    if not service.is_reviewer(user):
        raise AppError("forbidden", "Only reviewers can set who is responsible", 403)
    post, issue = await _visible_issue(session, issue_id, user)
    await service.set_responsibility(session, user, issue, body.office_id, body.department_id)
    return await service.detail(session, store, post, user)
