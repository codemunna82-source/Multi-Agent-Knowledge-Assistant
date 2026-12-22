import uuid

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.storage import ObjectStore
from app.db.models import (
    Campaign,
    CampaignIssue,
    CampaignMember,
    CampaignRepresentative,
    Hashtag,
    Issue,
    Location,
    Office,
    Post,
    PostHashtag,
    User,
    UserProfile,
)
from app.db.models.enums import CampaignStatus, NotificationType, PostKind
from app.modules.campaigns.schemas import (
    CampaignDetail,
    CampaignIn,
    CampaignOut,
    CampaignPatch,
    LinkedIssue,
    MentionedOffice,
)
from app.modules.geography import service as geo
from app.modules.posts import service as posts
from app.modules.posts import text as txt
from app.modules.posts.schemas import IssueBrief, PostLocationOut
from app.modules.social import service as social

_LIVE = Campaign.status != CampaignStatus.removed
_ALLOWED = {
    CampaignStatus.active: {CampaignStatus.paused, CampaignStatus.concluded},
    CampaignStatus.paused: {CampaignStatus.active, CampaignStatus.concluded},
    CampaignStatus.concluded: set(),  # a concluded campaign stays concluded: its record should not be rewritten
}


async def _get(session: AsyncSession, campaign_id: uuid.UUID) -> Campaign:
    c = await session.get(Campaign, campaign_id)
    if c is None or c.status == CampaignStatus.removed:
        raise AppError("not_found", "Campaign not found", 404)
    return c


async def _check_links(session: AsyncSession, viewer: User, issue_ids: list[uuid.UUID], office_ids: list[uuid.UUID]) -> None:
    for iid in set(issue_ids):
        p = await social.visible_post(session, iid, viewer.id)
        if p.kind != PostKind.issue:
            raise AppError("invalid_issue", "One of the linked issues does not exist", 422, {"issue_ids": "Unknown issue"})
    if office_ids:
        found = set((await session.execute(select(Office.id).where(Office.id.in_(office_ids)))).scalars())
        if found != set(office_ids):
            raise AppError("invalid_office", "One of the listed offices does not exist", 422, {"office_ids": "Unknown office"})


async def create(session: AsyncSession, user: User, data: CampaignIn) -> Campaign:
    if await session.get(UserProfile, user.id) is None:
        raise AppError("profile_required", "Create your profile first", 409)
    loc = await geo.get_location(session, data.location_id)
    if loc is None or not loc.is_active or loc.level.value == "country":
        raise AppError("invalid_location", "Choose a state, district or smaller area", 422, {"location_id": "Unknown location"})
    await _check_links(session, user, data.issue_ids, data.office_ids)
    tag = txt.normalize_tag(data.hashtag)
    await session.execute(pg_insert(Hashtag).values(tag=tag, display=data.hashtag).on_conflict_do_nothing(index_elements=["tag"]))
    h = await session.scalar(select(Hashtag).where(Hashtag.tag == tag))
    if await session.scalar(select(Campaign.id).where(Campaign.hashtag_id == h.id)):
        raise AppError("hashtag_taken", "A campaign already uses this hashtag", 409, {"hashtag": "Already used"})
    c = Campaign(
        hashtag_id=h.id,
        creator_id=user.id,
        title=" ".join(txt.normalize_body(data.title).split()),
        description=txt.normalize_body(data.description),
        location_id=loc.id,
        goal_text=(data.goal_text or "").strip() or None,
    )
    session.add(c)
    await session.flush()
    session.add(CampaignMember(campaign_id=c.id, user_id=user.id))
    session.add_all(CampaignIssue(campaign_id=c.id, issue_id=i) for i in set(data.issue_ids))
    session.add_all(CampaignRepresentative(campaign_id=c.id, office_id=o) for o in set(data.office_ids))
    await session.commit()
    return c


# ---------------------------------------------------------------- read
async def hydrate(
    session: AsyncSession, store: ObjectStore, rows: list[Campaign], viewer_id: uuid.UUID | None
) -> list[CampaignOut]:
    if not rows:
        return []
    ids = [c.id for c in rows]
    tags = {
        h.id: h for h in (await session.execute(select(Hashtag).where(Hashtag.id.in_({c.hashtag_id for c in rows})))).scalars()
    }
    members = dict(
        (
            await session.execute(
                select(CampaignMember.campaign_id, func.count())
                .where(CampaignMember.campaign_id.in_(ids))
                .group_by(CampaignMember.campaign_id)
            )
        ).all()
    )
    counts = {
        r[0]: (r[1], r[2])
        for r in (
            await session.execute(
                select(Campaign.id, func.count(Post.id), func.count(func.distinct(Post.author_id)))
                .join(PostHashtag, PostHashtag.hashtag_id == Campaign.hashtag_id)
                .join(Post, Post.id == PostHashtag.post_id)
                .where(Campaign.id.in_(ids), posts.visible_to(None))
                .group_by(Campaign.id)
            )
        ).all()
    }
    mine = (
        set(
            (
                await session.execute(
                    select(CampaignMember.campaign_id).where(
                        CampaignMember.user_id == viewer_id, CampaignMember.campaign_id.in_(ids)
                    )
                )
            ).scalars()
        )
        if viewer_id
        else set()
    )
    labels = await posts._labels(session, {c.location_id for c in rows})
    locs = {
        x.id: x for x in (await session.execute(select(Location).where(Location.id.in_({c.location_id for c in rows})))).scalars()
    }
    authors = await social.authors(session, store, {c.creator_id for c in rows})
    return [
        CampaignOut(
            id=c.id,
            title=c.title,
            description=c.description,
            hashtag=tags[c.hashtag_id].display,
            location=PostLocationOut(id=c.location_id, level=locs[c.location_id].level, label=labels.get(c.location_id, "")),
            status=c.status,
            goal_text=c.goal_text,
            creator=authors[c.creator_id],
            member_count=members.get(c.id, 0),
            post_count=counts.get(c.id, (0, 0))[0],
            participant_count=counts.get(c.id, (0, 0))[1],
            created_at=c.created_at,
            is_member=c.id in mine,
            is_creator=viewer_id == c.creator_id,
        )
        for c in rows
    ]


async def detail(session: AsyncSession, store: ObjectStore, c: Campaign, viewer: User | None) -> CampaignDetail:
    base = (await hydrate(session, store, [c], viewer.id if viewer else None))[0]
    issue_rows = (
        await session.execute(
            select(Issue, Post)
            .join(Post, Post.id == Issue.post_id)
            .join(CampaignIssue, CampaignIssue.issue_id == Issue.post_id)
            .where(CampaignIssue.campaign_id == c.id, posts.visible_to(viewer.id if viewer else None))
            .order_by(Post.created_at.desc())
        )
    ).all()
    offices = (
        (
            await session.execute(
                select(Office)
                .join(CampaignRepresentative, CampaignRepresentative.office_id == Office.id)
                .where(CampaignRepresentative.campaign_id == c.id)
                .order_by(Office.title)
            )
        )
        .scalars()
        .all()
    )
    return CampaignDetail(
        **base.model_dump(),
        issues=[
            LinkedIssue(
                post_id=i.post_id,
                issue=IssueBrief(title=i.title, category=i.category, status=i.status, status_changed_at=i.status_changed_at),
            )
            for i, _ in issue_rows
        ],
        offices=[MentionedOffice(id=o.id, title=o.title) for o in offices],
    )


async def list_page(
    session: AsyncSession,
    scope_id: uuid.UUID | None,
    status: CampaignStatus | None,
    q: str | None,
    limit: int,
    cursor: str | None,
) -> tuple[list[Campaign], str | None]:
    """Newest first. There is no popularity ordering here; popularity is what trending, with its published rules, is for."""
    cond = [_LIVE]
    if status:
        cond.append(Campaign.status == status)
    if scope_id:
        cond.append(
            Campaign.location_id.in_(
                select(Location.id).where(
                    text("locations.path <@ (select path from locations where id = :s)").bindparams(s=scope_id)
                )
            )
        )
    if q and len(q.strip()) >= 2:
        term = q.strip().replace("%", "").replace("_", "")
        cond.append(
            or_(
                Campaign.title.ilike(f"%{term}%"),
                Campaign.hashtag_id.in_(select(Hashtag.id).where(Hashtag.tag.ilike(f"%{term.lstrip('#').lower()}%"))),
            )
        )
    query = select(Campaign).where(*cond)
    if cursor:
        ts, last = posts.decode_cursor(cursor)
        query = query.where(or_(Campaign.created_at < ts, and_(Campaign.created_at == ts, Campaign.id < last)))
    rows = list(
        (await session.execute(query.order_by(Campaign.created_at.desc(), Campaign.id.desc()).limit(limit + 1))).scalars()
    )
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = posts.encode_cursor(rows[-1].created_at, rows[-1].id)
    return rows, nxt


async def by_tag(session: AsyncSession, tag: str) -> Campaign:
    h = await session.scalar(select(Hashtag).where(Hashtag.tag == txt.normalize_tag(tag.lstrip("#"))))
    c = await session.scalar(select(Campaign).where(Campaign.hashtag_id == h.id)) if h else None
    if c is None or c.status == CampaignStatus.removed:
        raise AppError("not_found", "Campaign not found", 404)
    return c


def post_conditions(c: Campaign, viewer_id: uuid.UUID | None) -> list:
    return [posts.visible_to(viewer_id), Post.id.in_(select(PostHashtag.post_id).where(PostHashtag.hashtag_id == c.hashtag_id))]


# ---------------------------------------------------------------- change
async def set_membership(session: AsyncSession, user: User, campaign_id: uuid.UUID, on: bool) -> tuple[bool, int]:
    c = await _get(session, campaign_id)
    if on:
        if c.status != CampaignStatus.active:
            raise AppError("campaign_not_active", "This campaign is not accepting new members", 409)
        if await session.get(UserProfile, user.id) is None:
            raise AppError("profile_required", "Create your profile first", 409)
        res = await session.execute(
            pg_insert(CampaignMember)
            .values(campaign_id=c.id, user_id=user.id)
            .on_conflict_do_nothing()
            .returning(CampaignMember.user_id)
        )
        if res.first() is not None:
            await social.notify(
                session, c.creator_id, NotificationType.campaign_join, user.id, "campaign", c.id, c.title, once=True
            )
    else:
        if user.id == c.creator_id:
            raise AppError("creator_cannot_leave", "Conclude the campaign instead of leaving it", 422)
        await session.execute(delete(CampaignMember).where(CampaignMember.campaign_id == c.id, CampaignMember.user_id == user.id))
    await session.commit()
    n = await session.scalar(select(func.count()).select_from(CampaignMember).where(CampaignMember.campaign_id == c.id))
    return on, n or 0


async def patch(session: AsyncSession, user: User, campaign_id: uuid.UUID, data: CampaignPatch) -> Campaign:
    c = await _get(session, campaign_id)
    if c.creator_id != user.id:
        raise AppError("forbidden", "Only the person who started the campaign can change it", 403)
    if c.status == CampaignStatus.concluded:
        raise AppError("concluded", "A concluded campaign cannot be changed", 409)
    if data.status is not None and data.status != c.status:
        if data.status not in _ALLOWED[c.status]:
            raise AppError("invalid_status", "That status change is not allowed", 422, {"status": "Not allowed"})
        c.status = data.status
    if data.title is not None:
        c.title = " ".join(txt.normalize_body(data.title).split())
    if data.description is not None:
        c.description = txt.normalize_body(data.description)
    if data.goal_text is not None:
        c.goal_text = data.goal_text.strip() or None
    await _check_links(session, user, data.issue_ids or [], data.office_ids or [])
    if data.issue_ids is not None:
        await session.execute(delete(CampaignIssue).where(CampaignIssue.campaign_id == c.id))
        session.add_all(CampaignIssue(campaign_id=c.id, issue_id=i) for i in set(data.issue_ids))
    if data.office_ids is not None:
        await session.execute(delete(CampaignRepresentative).where(CampaignRepresentative.campaign_id == c.id))
        session.add_all(CampaignRepresentative(campaign_id=c.id, office_id=o) for o in set(data.office_ids))
    await session.execute(update(Campaign).where(Campaign.id == c.id).values(updated_at=func.now()))
    await session.commit()
    await session.refresh(c)
    return c
