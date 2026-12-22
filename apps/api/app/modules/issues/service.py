import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.storage import ObjectStore
from app.db.models import Issue, IssueUpdate, MediaAsset, OfficeHolder, Post, User, UserProfile
from app.db.models.enums import ClaimType, IssueCategory, IssueStatus, PostKind, ScanStatus, UserRole, Visibility
from app.modules.issues.schemas import IssueDetail, IssueIn, PointOut, SimilarOut, UpdateIn, UpdateOut
from app.modules.media import service as media_service
from app.modules.posts import service as posts
from app.modules.posts import text as txt
from app.modules.posts.schemas import AuthorOut, PostIn, PostMediaOut
from app.modules.representatives import service as reps

REVIEWER_ROLES = {UserRole.content_moderator, UserRole.district_moderator, UserRole.state_admin, UserRole.super_admin}

# A reporter can say what they themselves did or saw. "Acknowledged" and "in progress" assert that an authority acted,
# so only a reviewer (and, from phase 5, a verified office holder) can set them.
AUTHOR_STATUSES = {
    IssueStatus.under_public_discussion,
    IssueStatus.submitted_to_authority,
    IssueStatus.resolved,
    IssueStatus.closed,
}


OFFICIAL_STATUSES = {IssueStatus.acknowledged, IssueStatus.in_progress, IssueStatus.resolved}


def is_reviewer(user: User | None) -> bool:
    return bool(user and user.role in REVIEWER_ROLES)


async def is_official_for(session: AsyncSession, user: User | None, issue: Issue) -> bool:
    """True when the user is the verified account of a CURRENT holder of the office this issue is routed to."""
    if user is None or issue.responsible_office_id is None:
        return False
    today = date.today()
    row = await session.execute(
        select(OfficeHolder.id).where(
            OfficeHolder.office_id == issue.responsible_office_id,
            OfficeHolder.claimed_user_id == user.id,
            OfficeHolder.verified_at.is_not(None),
            OfficeHolder.term_start <= today,
            (OfficeHolder.term_end.is_(None)) | (OfficeHolder.term_end >= today),
        )
    )
    return row.first() is not None


def allowed_statuses(issue: Issue, post: Post, user: User | None, official: bool = False) -> list[IssueStatus]:
    if user is None:
        return []
    if is_reviewer(user):
        pool = set(IssueStatus)
    elif official and issue.status != IssueStatus.closed:
        pool = OFFICIAL_STATUSES | (AUTHOR_STATUSES if post.author_id == user.id else set())
    elif post.author_id == user.id and issue.status != IssueStatus.closed:  # closing is final for the reporter
        pool = AUTHOR_STATUSES
    else:
        return []
    return [s for s in IssueStatus if s in pool and s != issue.status]


def _clean_title(raw: str) -> str:
    return " ".join(txt.normalize_body(raw).split())


# ---------------------------------------------------------------- create
async def create_issue(session: AsyncSession, user: User, data: IssueIn) -> Post:
    title = _clean_title(data.title)
    if len(title) < 5:
        raise AppError("title_too_short", "Give the issue a short, clear title", 422, {"title": "Too short"})
    post = await posts.create_post(
        session,
        user,
        PostIn(
            body=data.body,
            visibility=Visibility.public,
            claim_type=data.claim_type,
            location_id=data.location_id,
            media_ids=data.media_ids,
        ),
        kind=PostKind.issue,
        max_chars=get_settings().issue_max_chars,
        commit=False,
    )
    gps = func.ST_GeogFromText(f"SRID=4326;POINT({data.longitude} {data.latitude})") if data.latitude is not None else None
    rule = await reps.pick_rule(session, post.location_id, data.category) if post.location_id else None
    session.add(
        Issue(
            post_id=post.id,
            responsible_office_id=rule.office_id if rule else None,
            responsible_department_id=rule.department_id if rule else None,
            responsibility_source="routing_rule" if rule else None,
            title=title,
            category=data.category,
            locality_text=(data.locality_text or "").strip() or None,
            gps=gps,
            gps_public=data.gps_public,
            # Responsibility comes only from a published routing rule (one unambiguous match at the most specific level) or from a reviewer.
        )
    )
    await session.commit()
    return post


# ---------------------------------------------------------------- updates
async def add_update(session: AsyncSession, user: User, post: Post, issue: Issue, data: UpdateIn) -> IssueUpdate:
    reviewer = is_reviewer(user)
    official = await is_official_for(session, user, issue)
    if post.author_id != user.id and not reviewer and not official:
        raise AppError("forbidden", "Only the reporter or the responsible office can post updates on this issue", 403)
    if data.claim_type == ClaimType.verified_fact and not reviewer:
        raise AppError("forbidden", "Only reviewers can mark something as a verified fact", 403)
    if data.new_status is not None and data.new_status not in allowed_statuses(issue, post, user, official):
        raise AppError("invalid_status", "That status change is not allowed", 422, {"new_status": "Not allowed"})
    body = txt.normalize_body(data.body)
    if not body:
        raise AppError("empty_update", "Write something first", 422, {"body": "Required"})
    media = await media_service.owned_clean_unattached(session, user.id, data.media_ids) if data.media_ids else []
    if any(m.kind.value != "image" for m in media):
        raise AppError("invalid_media", "Updates can include photos only", 422, {"media_ids": "Images only"})
    update = IssueUpdate(
        issue_id=issue.post_id,
        author_id=user.id,
        new_status=data.new_status,
        body=body,
        claim_type=data.claim_type,
        is_official_response=official and not reviewer,  # a statement made on behalf of the office, labelled as such
    )
    session.add(update)
    await session.flush()
    for m in media:
        m.post_id = post.id  # so the media route can apply the post's visibility
        m.issue_update_id = update.id
    if data.new_status is not None:
        issue.status = data.new_status
        issue.status_changed_at = datetime.now(UTC)
    await session.commit()
    return update


# ---------------------------------------------------------------- read
async def detail(session: AsyncSession, store: ObjectStore, post: Post, viewer: User | None) -> IssueDetail:
    issue = await session.get(Issue, post.id)
    if issue is None:
        raise AppError("not_found", "Issue not found", 404)
    view = (await posts.hydrate(session, store, [post], viewer.id if viewer else None))[0]

    ups = list(
        (
            await session.execute(
                select(IssueUpdate).where(IssueUpdate.issue_id == post.id).order_by(IssueUpdate.created_at, IssueUpdate.id)
            )
        ).scalars()
    )
    author_ids = {u.author_id for u in ups}
    profiles = (
        {p.user_id: p for p in (await session.execute(select(UserProfile).where(UserProfile.user_id.in_(author_ids)))).scalars()}
        if author_ids
        else {}
    )
    roles = dict((await session.execute(select(User.id, User.role).where(User.id.in_(author_ids)))).all()) if author_ids else {}
    avatar_ids = {p.avatar_media_id for p in profiles.values() if p.avatar_media_id}
    avatars = (
        {m.id: m for m in (await session.execute(select(MediaAsset).where(MediaAsset.id.in_(avatar_ids)))).scalars()}
        if avatar_ids
        else {}
    )
    media_by_update: dict[uuid.UUID, list[MediaAsset]] = {}
    if ups:
        for m in (
            await session.execute(
                select(MediaAsset)
                .where(MediaAsset.issue_update_id.in_([u.id for u in ups]), MediaAsset.scan_status == ScanStatus.clean)
                .order_by(MediaAsset.created_at)
            )
        ).scalars():
            media_by_update.setdefault(m.issue_update_id, []).append(m)

    def author(uid: uuid.UUID) -> AuthorOut:
        p = profiles.get(uid)
        av = avatars.get(p.avatar_media_id) if p and p.avatar_media_id else None
        return AuthorOut(
            username=p.username if p else "deleted",
            display_name=p.display_name if p else "Deleted user",
            avatar_url=store.public_url(str(av.id), av.processed_key) if av and av.processed_key else None,
        )

    updates = [
        UpdateOut(
            id=u.id,
            author=author(u.author_id),
            body=u.body,
            new_status=u.new_status,
            claim_type=u.claim_type,
            is_official_response=u.is_official_response,
            by_reviewer=roles.get(u.author_id) in REVIEWER_ROLES,
            media=[
                PostMediaOut(
                    id=m.id, kind=m.kind.value, url=store.public_url(str(m.id), m.processed_key), width=m.width, height=m.height
                )
                for m in media_by_update.get(u.id, [])
                if m.processed_key
            ],
            created_at=u.created_at,
        )
        for u in ups
    ]

    point = None
    if issue.gps is not None:
        row = (
            await session.execute(
                text("select ST_Y(gps::geometry), ST_X(gps::geometry) from issues where post_id=:i"), {"i": post.id}
            )
        ).one()
        mine = viewer is not None and viewer.id == post.author_id
        if mine:
            point = PointOut(latitude=row[0], longitude=row[1])
        elif issue.gps_public:
            point = PointOut(latitude=round(row[0], 3), longitude=round(row[1], 3))  # ~100 m
    return IssueDetail(
        post=view,
        title=issue.title,
        category=issue.category,
        status=issue.status,
        status_changed_at=issue.status_changed_at,
        locality_text=issue.locality_text,
        point=point,
        has_precise_location=issue.gps is not None,
        responsibility=await _responsibility(session, post, issue),
        updates=updates,
        allowed_statuses=allowed_statuses(issue, post, viewer, await is_official_for(session, viewer, issue)),
    )


async def _responsibility(session: AsyncSession, post: Post, issue: Issue):
    src = None
    if issue.responsibility_source == "routing_rule" and post.location_id:
        for rule, _ in await reps.routing_rules(session, post.location_id, issue.category):
            if rule.office_id == issue.responsible_office_id and rule.department_id == issue.responsible_department_id:
                src = rule.source_url
                break
    return await reps.responsibility_for(
        session, issue.responsible_office_id, issue.responsible_department_id, issue.responsibility_source, src
    )


async def set_responsibility(
    session: AsyncSession, user: User, issue: Issue, office_id: uuid.UUID | None, dept_id: uuid.UUID | None
) -> None:
    """A reviewer's decision, recorded with who made it. The reporter's own judgement or distance never sets this."""
    from app.db.models import Department, Office

    if office_id and await session.get(Office, office_id) is None or dept_id and await session.get(Department, dept_id) is None:
        raise AppError("not_found", "Office or department not found", 404)
    issue.responsible_office_id, issue.responsible_department_id = office_id, dept_id
    issue.responsibility_set_by_id, issue.responsibility_source = user.id, "reviewer"
    await session.commit()


def list_conditions(viewer_id: uuid.UUID | None, category: IssueCategory | None, status: IssueStatus | None) -> list:
    sub = select(Issue.post_id)
    if category:
        sub = sub.where(Issue.category == category)
    if status:
        sub = sub.where(Issue.status == status)
    return [Post.kind == PostKind.issue, posts.visible_to(viewer_id), Post.id.in_(sub)]


async def similar(
    session: AsyncSession, title: str, category: IssueCategory | None, scope_id: uuid.UUID, viewer_id: uuid.UUID | None
) -> list[SimilarOut]:
    """Suggest existing open issues in the same area so people can join one instead of filing a duplicate."""
    t = _clean_title(title)
    if len(t) < 5:
        return []
    sim = func.similarity(Issue.title, t)
    # `similarity(..) > x` cannot use the trigram index; the `%` operator can, and reads this setting.
    await session.execute(text("select set_config('pg_trgm.similarity_threshold', '0.25', true)"))
    q = (
        select(Issue, Post, sim.label("sim"))
        .join(Post, Post.id == Issue.post_id)
        .where(
            posts.visible_to(viewer_id),
            posts.located_under(scope_id),
            Issue.status.notin_([IssueStatus.resolved, IssueStatus.closed]),
            Issue.title.op("%")(t),
        )
        .order_by(sim.desc(), Post.created_at.desc())
        .limit(5)
    )
    if category:
        q = q.where(Issue.category == category)
    rows = (await session.execute(q)).all()
    labels = await posts._labels(session, {p.location_id for _, p, _ in rows if p.location_id})
    return [
        SimilarOut(
            post_id=i.post_id,
            title=i.title,
            category=i.category,
            status=i.status,
            similarity=round(float(s), 2),
            area=labels.get(p.location_id),
        )
        for i, p, s in rows
    ]
