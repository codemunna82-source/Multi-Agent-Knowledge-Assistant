import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import (
    Appeal,
    AuditLog,
    Campaign,
    Comment,
    ConnectedSocialAccount,
    Correction,
    Issue,
    Location,
    ModerationAction,
    Notification,
    OfficeHolder,
    Post,
    Report,
    SocialPublishJob,
    User,
    UserProfile,
)
from app.db.models.enums import (
    AppealStatus,
    CampaignStatus,
    ModerationActionType,
    ModerationState,
    NotificationType,
    PostKind,
    ReportStatus,
    UserRole,
    UserStatus,
)
from app.modules.moderation import schemas as S
from app.modules.social import service as social

CONTENT_ROLES = {UserRole.content_moderator, UserRole.district_moderator, UserRole.state_admin, UserRole.super_admin}
STAFF = CONTENT_ROLES | {UserRole.support_admin}
SENIOR = {UserRole.state_admin, UserRole.super_admin}
APPEAL_DAYS = 30
ALLOWED = {
    "post": {"hold", "remove", "restore", "warn", "dismiss"},
    "comment": {"hold", "remove", "restore", "warn", "dismiss"},
    "campaign": {"remove", "restore", "warn", "dismiss"},
    "user": {"suspend_user", "restore", "warn", "dismiss"},
}
APPEALABLE = {ModerationActionType.hold, ModerationActionType.remove, ModerationActionType.suspend_user}
SNIPPET = {
    "hold": "A moderator has put your {what} on hold for review. Reason: {reason}. You can appeal.",
    "remove": "A moderator has removed your {what}. Reason: {reason}. You can appeal.",
    "warn": "A moderator has sent you a warning about your {what}. Reason: {reason}.",
    "suspend_user": "Your account has been suspended. Reason: {reason}. You can sign in only to read this notice and appeal.",
    "restore": "Your {what} has been restored.",
}


# ------------------------------------------------------------------ scope and targets
def scope_ok(user: User, state_id: uuid.UUID | None, district_id: uuid.UUID | None) -> bool:
    if user.role in (UserRole.super_admin, UserRole.content_moderator):
        return True
    s = user.admin_scope_location_id
    if s is None:
        return False
    if user.role == UserRole.state_admin:
        return s == state_id
    if user.role == UserRole.district_moderator:
        return s == district_id
    return False


def scope_clause(user: User, state_col, district_col):
    if user.role in (UserRole.super_admin, UserRole.content_moderator):
        return None
    s = user.admin_scope_location_id
    if s is None:
        return false()  # a scoped role with no area sees nothing
    return state_col == s if user.role == UserRole.state_admin else district_col == s


@dataclass
class Target:
    type: str
    id: uuid.UUID
    author_id: uuid.UUID | None
    state_id: uuid.UUID | None
    district_id: uuid.UUID | None
    preview: str
    state: str
    obj: object

    @property
    def what(self) -> str:
        return {"post": "post", "comment": "comment", "campaign": "campaign", "user": "account"}[self.type]


async def load_target(session: AsyncSession, type_: str, id_: uuid.UUID) -> Target:
    missing = AppError("not_found", "That item does not exist", 404)
    if type_ == "post":
        p = await session.get(Post, id_)
        if p is None or p.deleted_at is not None:
            raise missing
        text = p.body
        if p.kind == PostKind.issue and (i := await session.get(Issue, p.id)):
            text = i.title
        return Target(
            "post", p.id, p.author_id, p.state_id, p.district_id, " ".join(text.split())[:200], p.moderation_state.value, p
        )
    if type_ == "comment":
        c = await session.get(Comment, id_)
        if c is None or c.deleted_at is not None:
            raise missing
        p = await session.get(Post, c.post_id)
        return Target(
            "comment",
            c.id,
            c.author_id,
            p.state_id if p else None,
            p.district_id if p else None,
            " ".join(c.body.split())[:200],
            c.moderation_state.value,
            c,
        )
    if type_ == "campaign":
        c = await session.get(Campaign, id_)
        if c is None:
            raise missing
        loc = await session.get(Location, c.location_id)
        state = loc.state_id or (loc.id if loc.level.value == "state" else None)
        district = loc.district_id or (loc.id if loc.level.value == "district" else None)
        return Target("campaign", c.id, c.creator_id, state, district, c.title, c.status.value, c)
    u = await session.get(User, id_)
    prof = await session.get(UserProfile, id_)
    if u is None or prof is None or u.deleted_at is not None:
        raise missing
    return Target("user", u.id, u.id, prof.state_id, prof.district_id, f"@{prof.username}", u.status.value, u)


def apply(t: Target, action: str) -> None:
    o = t.obj
    if t.type in ("post", "comment"):
        o.moderation_state = {
            "hold": ModerationState.held,
            "remove": ModerationState.removed,
            "restore": ModerationState.visible,
        }[action]
    elif t.type == "campaign":
        o.status = CampaignStatus.removed if action == "remove" else CampaignStatus.active
    elif t.type == "user":
        o.status = UserStatus.suspended if action == "suspend_user" else UserStatus.active


def state_after(t: Target, action: str) -> str:
    return {"hold": "held", "remove": "removed", "suspend_user": "suspended"}.get(
        action, "active" if t.type in ("user", "campaign") else "visible"
    )


def authorize(mod: User, t: Target, action: str) -> None:
    if mod.role not in CONTENT_ROLES:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    if action not in ALLOWED[t.type]:
        raise AppError("invalid_action", f"You cannot {action} a {t.type}", 422)
    if (action == "suspend_user" or (t.type == "user" and action == "restore")) and mod.role not in SENIOR:
        raise AppError("forbidden", "Only a state admin or super admin can suspend or reinstate an account", 403)
    if not scope_ok(mod, t.state_id, t.district_id):
        raise AppError("forbidden", "This is outside your area", 403)
    if t.author_id == mod.id:
        raise AppError("conflict_of_interest", "You cannot act on your own content or account. Ask another moderator.", 403)
    if t.type == "user" and t.obj.role in STAFF and mod.role != UserRole.super_admin:
        raise AppError("forbidden", "Only a super admin can act on a staff account", 403)


def _notify(session: AsyncSession, to: uuid.UUID | None, action: str, t: Target, reason: str, action_id: uuid.UUID) -> None:
    if to is None or action not in SNIPPET:
        return
    text = SNIPPET[action].format(what=t.what, reason=reason.replace("_", " "))
    session.add(
        Notification(
            user_id=to,
            type=NotificationType.moderation,
            actor_id=None,
            target_type=t.type,
            target_id=t.id,
            payload={"snippet": text, "action": action, "action_id": str(action_id)},
        )
    )


ACCOUNT_SMS = {
    "suspend_user": "Nagrik: your account has been suspended. Sign in at {url} to read the notice and appeal within 30 days.",
    "restore": "Nagrik: your account has been reinstated. You can use it again at {url}.",
}


async def _sms_account_notice(t: Target, action: str) -> None:
    """Tell a person by SMS that their account was suspended or reinstated, so a lost phone or app is not the only way to find out.
    Best effort: a failed SMS never undoes or blocks the moderation decision. The text carries no reason or content."""
    import logging

    from app.core.config import get_settings
    from app.modules.auth.sms import get_sms_sender

    if t.type != "user" or action not in ACCOUNT_SMS or not t.obj.phone_e164:
        return
    try:
        await get_sms_sender().send_notice(t.obj.phone_e164, ACCOUNT_SMS[action].format(url=get_settings().public_base_url))
    except Exception:  # noqa: BLE001
        logging.getLogger("civic.sms").exception("account notice SMS failed")


async def _record(
    session: AsyncSession, mod: User, t: Target, action: str, reason: str, note: str | None, report_id: uuid.UUID | None
) -> ModerationAction:
    row = ModerationAction(
        moderator_id=mod.id,
        report_id=report_id,
        action=ModerationActionType(action if action != "dismiss" else "dismiss_report"),
        target_type=t.type,
        target_id=t.id,
        reason_code=reason,
        note=note,
    )
    session.add(row)
    await session.flush()
    session.add(
        AuditLog(
            actor_id=mod.id,
            action=f"moderation.{action}",
            target_type=t.type,
            target_id=t.id,
            meta={"reason": reason, "report_id": str(report_id) if report_id else None},
        )
    )
    return row


# ------------------------------------------------------------------ reports
async def submit_report(session: AsyncSession, reporter: User, data: S.ReportIn) -> tuple[Report, bool]:
    t = await load_target(session, data.target_type, data.target_id)
    if data.target_type in ("post", "comment"):  # you can only report what you are allowed to see
        post_id = t.id if data.target_type == "post" else t.obj.post_id
        await social.visible_post(session, post_id, reporter.id)
        if t.state != "visible":
            raise AppError("not_found", "That item does not exist", 404)
    if t.author_id == reporter.id:
        raise AppError("cannot_report_self", "You cannot report your own content", 422)
    find = select(Report).where(Report.reporter_id == reporter.id, Report.target_type == t.type, Report.target_id == t.id)
    if existing := await session.scalar(find):
        return existing, False
    r = Report(
        reporter_id=reporter.id,
        target_type=t.type,
        target_id=t.id,
        reason=data.reason,
        detail=(data.detail or "").strip() or None,
        state_id=t.state_id,
        district_id=t.district_id,
    )
    session.add(r)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return await session.scalar(find), False
    return r, True


async def queue(session: AsyncSession, mod: User, status: str | None, reason: str | None, limit: int) -> list[S.QueueItem]:
    if mod.role not in CONTENT_ROLES:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    q = select(Report)
    q = (
        q.where(Report.status == ReportStatus(status))
        if status
        else q.where(Report.status.in_([ReportStatus.open, ReportStatus.in_review]))
    )
    if reason:
        q = q.where(Report.reason == reason)
    if (c := scope_clause(mod, Report.state_id, Report.district_id)) is not None:
        q = q.where(c)
    rows = (
        (await session.execute(q.order_by(Report.created_at.asc(), Report.id).limit(limit))).scalars().all()
    )  # oldest first: nobody jumps the queue
    out = []
    for r in rows:
        try:
            t = await load_target(session, r.target_type, r.target_id)
            preview, state = t.preview, t.state
        except AppError:
            preview, state = "(no longer available)", "gone"
        n = await session.scalar(
            select(func.count(func.distinct(Report.reporter_id))).where(
                Report.target_type == r.target_type, Report.target_id == r.target_id
            )
        )
        out.append(
            S.QueueItem(
                id=r.id,
                target_type=r.target_type,
                target_id=r.target_id,
                reason=r.reason,
                detail=r.detail,
                status=r.status,
                created_at=r.created_at,
                preview=preview,
                target_state=state,
                people_reporting=n or 0,
            )
        )
    return out


async def act(session: AsyncSession, mod: User, report_id: uuid.UUID, data: S.ActionIn) -> S.ActionOut:
    report = await session.get(Report, report_id)
    if report is None:
        raise AppError("not_found", "Report not found", 404)
    if mod.role in CONTENT_ROLES and not scope_ok(mod, report.state_id, report.district_id):
        raise AppError("not_found", "Report not found", 404)
    if report.status not in (ReportStatus.open, ReportStatus.in_review):
        raise AppError("already_closed", "This report has already been handled", 409)
    t = await load_target(session, report.target_type, report.target_id)
    authorize(mod, t, data.action)
    if data.action not in ("warn", "dismiss") and t.state == state_after(t, data.action):
        raise AppError("already_in_state", "It is already in that state", 409)
    row = await _record(session, mod, t, data.action, data.reason_code, data.note, report.id)
    if data.action in ("hold", "remove", "restore", "suspend_user"):
        apply(t, data.action)
    final = {
        "hold": ReportStatus.in_review,
        "remove": ReportStatus.actioned,
        "suspend_user": ReportStatus.actioned,
        "warn": ReportStatus.actioned,
    }.get(data.action, ReportStatus.dismissed)
    related = (
        (
            await session.execute(
                select(Report).where(
                    Report.target_type == t.type,
                    Report.target_id == t.id,
                    Report.status.in_([ReportStatus.open, ReportStatus.in_review]),
                )
            )
        )
        .scalars()
        .all()
    )
    for r in related:  # one decision settles every open report on the same item
        r.status = final
    _notify(session, t.author_id, data.action, t, data.reason_code, row.id)
    await session.commit()
    await _sms_account_notice(t, data.action)
    return await _action_out(session, row)


async def _action_out(session: AsyncSession, a: ModerationAction) -> S.ActionOut:
    appeal = await session.scalar(select(Appeal.status).where(Appeal.moderation_action_id == a.id))
    fresh = datetime.now(UTC) - a.created_at <= timedelta(days=APPEAL_DAYS)
    return S.ActionOut(
        id=a.id,
        action=a.action.value,
        target_type=a.target_type,
        target_id=a.target_id,
        reason_code=a.reason_code,
        note=a.note,
        created_at=a.created_at,
        appeal_status=appeal,
        appealable=a.action in APPEALABLE and appeal is None and fresh,
    )


# ------------------------------------------------------------------ notices and appeals
async def _owner(session: AsyncSession, type_: str, id_: uuid.UUID) -> uuid.UUID | None:
    try:
        return (await load_target(session, type_, id_)).author_id
    except AppError:
        return None


async def my_notices(session: AsyncSession, user: User) -> list[S.ActionOut]:
    owned = or_(
        (ModerationAction.target_type == "user") & (ModerationAction.target_id == user.id),
        (ModerationAction.target_type == "post")
        & ModerationAction.target_id.in_(select(Post.id).where(Post.author_id == user.id)),
        (ModerationAction.target_type == "comment")
        & ModerationAction.target_id.in_(select(Comment.id).where(Comment.author_id == user.id)),
        (ModerationAction.target_type == "campaign")
        & ModerationAction.target_id.in_(select(Campaign.id).where(Campaign.creator_id == user.id)),
    )
    rows = (
        (
            await session.execute(
                select(ModerationAction)
                .where(owned, ModerationAction.action != ModerationActionType.dismiss_report)
                .order_by(ModerationAction.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [await _action_out(session, a) for a in rows]


async def file_appeal(session: AsyncSession, user: User, data: S.AppealIn) -> Appeal:
    a = await session.get(ModerationAction, data.moderation_action_id)
    if a is None or await _owner(session, a.target_type, a.target_id) != user.id:
        raise AppError("not_found", "Decision not found", 404)  # only the affected person can see or appeal it
    if a.action not in APPEALABLE:
        raise AppError("not_appealable", "This decision cannot be appealed", 422)
    if datetime.now(UTC) - a.created_at > timedelta(days=APPEAL_DAYS):
        raise AppError("appeal_window_closed", f"Appeals must be filed within {APPEAL_DAYS} days", 422)
    if await session.scalar(select(Appeal.id).where(Appeal.moderation_action_id == a.id)):
        raise AppError("already_appealed", "You have already appealed this decision", 409)
    later = await session.scalar(
        select(ModerationAction.id).where(
            ModerationAction.target_type == a.target_type,
            ModerationAction.target_id == a.target_id,
            ModerationAction.action == ModerationActionType.restore,
            ModerationAction.created_at > a.created_at,
        )
    )
    if later:
        raise AppError("already_restored", "This has already been restored", 409)
    ap = Appeal(moderation_action_id=a.id, appellant_id=user.id, statement=data.statement.strip())
    session.add(ap)
    session.add(AuditLog(actor_id=user.id, action="appeal.file", target_type=a.target_type, target_id=a.target_id))
    await session.commit()
    return ap


async def appeals(session: AsyncSession, mod: User, status: str, limit: int) -> list[S.AppealItem]:
    if mod.role not in CONTENT_ROLES:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    rows = (
        await session.execute(
            select(Appeal, ModerationAction)
            .join(ModerationAction, ModerationAction.id == Appeal.moderation_action_id)
            .where(Appeal.status == AppealStatus(status))
            .order_by(Appeal.created_at)
            .limit(200)
        )
    ).all()
    out: list[S.AppealItem] = []
    for ap, a in rows:
        try:
            t = await load_target(session, a.target_type, a.target_id)
        except AppError:
            continue
        if not scope_ok(mod, t.state_id, t.district_id):
            continue
        out.append(
            S.AppealItem(
                id=ap.id,
                moderation_action_id=a.id,
                status=ap.status,
                statement=ap.statement,
                created_at=ap.created_at,
                decided_at=ap.decided_at,
                action=a.action.value,
                target_type=a.target_type,
                target_id=a.target_id,
                reason_code=a.reason_code,
                preview=t.preview,
            )
        )
        if len(out) >= limit:
            break
    return out


async def decide_appeal(session: AsyncSession, mod: User, appeal_id: uuid.UUID, data: S.AppealDecision) -> S.AppealOut:
    ap = await session.get(Appeal, appeal_id)
    if ap is None:
        raise AppError("not_found", "Appeal not found", 404)
    if ap.status != AppealStatus.open:
        raise AppError("already_decided", "This appeal has already been decided", 409)
    a = await session.get(ModerationAction, ap.moderation_action_id)
    t = await load_target(session, a.target_type, a.target_id)
    if a.moderator_id == mod.id:
        raise AppError("same_reviewer", "An appeal must be decided by someone other than the person who made the decision", 403)
    authorize(mod, t, "restore")  # same permission as reversing it
    ap.status, ap.reviewed_by_id, ap.decided_at = AppealStatus(data.decision), mod.id, datetime.now(UTC)
    if data.decision == "overturned":
        apply(t, "restore")
        row = await _record(session, mod, t, "restore", "other", data.note or "Appeal accepted", None)
        _notify(session, ap.appellant_id, "restore", t, "other", row.id)
    else:
        session.add(
            Notification(
                user_id=ap.appellant_id,
                type=NotificationType.moderation,
                actor_id=None,
                target_type=t.type,
                target_id=t.id,
                payload={
                    "snippet": "Your appeal was reviewed by a different moderator and the decision stands.",
                    "action": "appeal_upheld",
                },
            )
        )
        session.add(AuditLog(actor_id=mod.id, action="appeal.upheld", target_type=t.type, target_id=t.id))
    await session.commit()
    return S.AppealOut(
        id=ap.id,
        moderation_action_id=a.id,
        status=ap.status,
        statement=ap.statement,
        created_at=ap.created_at,
        decided_at=ap.decided_at,
    )


# ------------------------------------------------------------------ corrections (right of reply)
async def submit_correction(session: AsyncSession, user: User, post_id: uuid.UUID, data: S.CorrectionIn) -> Correction:
    post = await social.visible_post(session, post_id, user.id)
    if post.author_id == user.id:
        raise AppError("own_post", "You can add an update to your own post instead", 422)
    c = Correction(post_id=post.id, requester_id=user.id, statement=data.statement.strip(), evidence_url=data.evidence_url)
    session.add(c)
    await session.commit()
    return c


async def public_corrections(session: AsyncSession, post_id: uuid.UUID) -> list[S.CorrectionPublic]:
    await social.visible_post(session, post_id, None)
    rows = (
        await session.execute(
            select(Correction)
            .where(Correction.post_id == post_id, Correction.shown_publicly.is_(True))
            .order_by(Correction.created_at)
        )
    ).scalars()
    return [
        S.CorrectionPublic(id=c.id, statement=c.statement, evidence_url=c.evidence_url, created_at=c.created_at) for c in rows
    ]


async def corrections(session: AsyncSession, mod: User, status: str, limit: int) -> list[S.CorrectionItem]:
    if mod.role not in CONTENT_ROLES:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    q = select(Correction, Post).join(Post, Post.id == Correction.post_id).where(Correction.status == ReportStatus(status))
    if (c := scope_clause(mod, Post.state_id, Post.district_id)) is not None:
        q = q.where(c)
    rows = (await session.execute(q.order_by(Correction.created_at).limit(limit))).all()
    return [
        S.CorrectionItem(
            id=c.id,
            post_id=c.post_id,
            statement=c.statement,
            evidence_url=c.evidence_url,
            status=c.status,
            preview=" ".join(p.body.split())[:160],
            created_at=c.created_at,
        )
        for c, p in rows
    ]


async def decide_correction(session: AsyncSession, mod: User, cid: uuid.UUID, accept: bool) -> None:
    c = await session.get(Correction, cid)
    post = await session.get(Post, c.post_id) if c else None
    if c is None or post is None or mod.role not in CONTENT_ROLES or not scope_ok(mod, post.state_id, post.district_id):
        raise AppError("not_found", "Correction not found", 404)
    if c.status != ReportStatus.open:
        raise AppError("already_decided", "This request has already been decided", 409)
    c.status, c.shown_publicly = (ReportStatus.actioned, True) if accept else (ReportStatus.dismissed, False)
    session.add(
        AuditLog(
            actor_id=mod.id, action="correction.accept" if accept else "correction.dismiss", target_type="post", target_id=post.id
        )
    )
    if accept:
        session.add(
            Notification(
                user_id=post.author_id,
                type=NotificationType.moderation,
                actor_id=None,
                target_type="post",
                target_id=post.id,
                payload={"snippet": "A correction or reply was added to your post after review.", "action": "correction_added"},
            )
        )
    await session.commit()


# ------------------------------------------------------------------ dashboard
async def stats(session: AsyncSession, mod: User) -> S.Stats:
    if mod.role not in STAFF:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    pc = scope_clause(mod, Post.state_id, Post.district_id) if mod.role in CONTENT_ROLES else None
    issues = [Post.kind == PostKind.issue, Post.deleted_at.is_(None)] + ([pc] if pc is not None else [])

    async def grouped(col) -> dict[str, int]:
        rows = (
            await session.execute(
                select(Location.name_en, func.count())
                .join(Post, col == Location.id)
                .where(*issues)
                .group_by(Location.name_en)
                .order_by(func.count().desc())
                .limit(10)
            )
        ).all()
        return {n: c for n, c in rows}

    rc = scope_clause(mod, Report.state_id, Report.district_id) if mod.role in CONTENT_ROLES else None
    rq = select(func.count()).select_from(Report).where(Report.status.in_([ReportStatus.open, ReportStatus.in_review]))
    users_total = users_active = None
    if mod.role in (UserRole.super_admin, UserRole.support_admin):
        users_total = await session.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None)))
        users_active = await session.scalar(
            select(func.count()).select_from(User).where(User.last_seen_at >= datetime.now(UTC) - timedelta(days=30))
        )
    from app.modules.ai import client as ai_client
    from app.modules.sharing import providers

    accounts = dict(
        (
            await session.execute(
                select(ConnectedSocialAccount.platform, func.count())
                .where(ConnectedSocialAccount.revoked_at.is_(None))
                .group_by(ConnectedSocialAccount.platform)
            )
        ).all()
    )
    since = datetime.now(UTC) - timedelta(days=30)
    jobs = dict(
        (
            await session.execute(
                select(SocialPublishJob.state, func.count())
                .where(SocialPublishJob.created_at >= since)
                .group_by(SocialPublishJob.state)
            )
        ).all()
    )
    camp: list[str] = []
    try:
        from app.modules.trending import service as trending

        country = await session.scalar(select(Location.id).where(Location.level == "country").limit(1))
        if country:
            page = await trending.read(session, country, 24, "campaign")
            camp = [i.title or f"#{i.hashtag}" for i in page.items[:5]]
    except Exception:  # noqa: BLE001  the dashboard still works if trending is unavailable
        camp = []
    return S.Stats(
        scope="all India"
        if mod.role in (UserRole.super_admin, UserRole.content_moderator, UserRole.support_admin)
        else "your area",
        users_total=users_total,
        users_active_30d=users_active,
        issues_total=await session.scalar(select(func.count()).select_from(Post).where(*issues)) or 0,
        issues_by_state=await grouped(Post.state_id),
        issues_by_district=await grouped(Post.district_id),
        open_reports=await session.scalar(rq.where(rc) if rc is not None else rq) or 0,
        held_posts=await session.scalar(
            select(func.count())
            .select_from(Post)
            .where(Post.moderation_state == ModerationState.held, *([pc] if pc is not None else []))
        )
        or 0,
        open_appeals=await session.scalar(select(func.count()).select_from(Appeal).where(Appeal.status == AppealStatus.open))
        or 0,
        open_corrections=await session.scalar(
            select(func.count()).select_from(Correction).where(Correction.status == ReportStatus.open)
        )
        or 0,
        trending_campaigns=camp,
        integrations={
            "x_configured": providers.x_configured(),
            "ai_enabled": ai_client.get_backend() is not None,
            "connected_accounts": {k.value: v for k, v in accounts.items()},
            "share_jobs_30d": {k.value: v for k, v in jobs.items()},
        },
        directory={
            "holders_total": await session.scalar(select(func.count()).select_from(OfficeHolder)) or 0,
            "holders_unverified": await session.scalar(
                select(func.count()).select_from(OfficeHolder).where(OfficeHolder.verified_at.is_(None))
            )
            or 0,
            "locations_total": await session.scalar(select(func.count()).select_from(Location)) or 0,
        },
    )


# ------------------------------------------------------------------ users and audit
def mask_phone(p: str | None) -> str | None:
    return f"+91 ******{p[-4:]}" if p else None


async def list_users(
    session: AsyncSession, mod: User, q: str | None, status: str | None, limit: int, offset: int
) -> list[S.AdminUser]:
    if mod.role not in (UserRole.support_admin, UserRole.state_admin, UserRole.super_admin):
        raise AppError("forbidden", "You do not have permission to do this", 403)
    stmt = select(User, UserProfile).outerjoin(UserProfile, UserProfile.user_id == User.id).where(User.deleted_at.is_(None))
    if q:
        stmt = stmt.where(UserProfile.username.ilike(f"{q.strip()}%"))
    if status:
        stmt = stmt.where(User.status == UserStatus(status))
    if mod.role == UserRole.state_admin:
        stmt = stmt.where(UserProfile.state_id == mod.admin_scope_location_id)
    rows = (await session.execute(stmt.order_by(User.created_at.desc(), User.id).limit(limit).offset(offset))).all()
    return [
        S.AdminUser(
            id=u.id,
            username=str(p.username) if p else None,
            display_name=p.display_name if p else None,
            role=u.role,
            status=u.status.value,
            phone_masked=mask_phone(u.phone_e164),
            created_at=u.created_at,
            last_seen_at=u.last_seen_at,
        )
        for u, p in rows
    ]


async def set_user_status(session: AsyncSession, mod: User, user_id: uuid.UUID, data: S.UserStatusIn) -> S.AdminUser:
    t = await load_target(session, "user", user_id)
    action = "suspend_user" if data.status == "suspended" else "restore"
    authorize(mod, t, action)
    if t.state == data.status:
        raise AppError("already_in_state", "The account is already in that state", 409)
    row = await _record(session, mod, t, action, data.reason_code, data.note, None)
    apply(t, action)
    _notify(session, t.author_id, action, t, data.reason_code, row.id)
    await session.commit()
    await _sms_account_notice(t, action)
    p = await session.get(UserProfile, user_id)
    u = t.obj
    return S.AdminUser(
        id=u.id,
        username=str(p.username),
        display_name=p.display_name,
        role=u.role,
        status=u.status.value,
        phone_masked=mask_phone(u.phone_e164),
        created_at=u.created_at,
        last_seen_at=u.last_seen_at,
    )


async def set_role(session: AsyncSession, mod: User, user_id: uuid.UUID, data: S.RoleIn) -> None:
    if mod.role != UserRole.super_admin:
        raise AppError("forbidden", "Only a super admin can change roles", 403)
    if user_id == mod.id:
        raise AppError("forbidden", "You cannot change your own role", 403)
    u = await session.get(User, user_id)
    if u is None or u.deleted_at is not None:
        raise AppError("not_found", "User not found", 404)
    scope = None
    if data.role in (UserRole.state_admin, UserRole.district_moderator):
        want = "state" if data.role == UserRole.state_admin else "district"
        loc = await session.get(Location, data.scope_location_id) if data.scope_location_id else None
        if loc is None or loc.level.value != want:
            raise AppError("invalid_scope", f"Choose a {want} for this role", 422, {"scope_location_id": f"Needs a {want}"})
        scope = loc.id
    before = u.role.value
    u.role, u.admin_scope_location_id = data.role, scope
    session.add(
        AuditLog(
            actor_id=mod.id,
            action="admin.set_role",
            target_type="user",
            target_id=u.id,
            meta={"from": before, "to": data.role.value, "scope": str(scope) if scope else None},
        )
    )
    await session.commit()


async def audit_log(session: AsyncSession, mod: User, action: str | None, limit: int, offset: int) -> list[S.AuditItem]:
    if mod.role != UserRole.super_admin:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    q = select(AuditLog)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    rows = (await session.execute(q.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(limit).offset(offset))).scalars()
    return [
        S.AuditItem(
            id=r.id,
            actor_id=r.actor_id,
            action=r.action,
            target_type=r.target_type,
            target_id=r.target_id,
            meta=r.meta,
            created_at=r.created_at,
        )
        for r in rows
    ]  # the IP address is never returned


async def _data_request_target(session: AsyncSession, admin: User, user_id: uuid.UUID, *, erase: bool) -> User:
    allowed = {UserRole.super_admin} if erase else {UserRole.super_admin, UserRole.support_admin}
    if admin.role not in allowed:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    target = await session.get(User, user_id)
    if target is None or target.status == UserStatus.deleted:
        raise AppError("not_found", "No such account", 404)
    if erase and (target.id == admin.id or target.role in STAFF):
        raise AppError(
            "forbidden", "Staff accounts must be demoted by a super admin first, and you cannot erase your own account here", 403
        )
    return target


async def export_for_user(session: AsyncSession, admin: User, user_id: uuid.UUID, data: S.DataRequestIn, ip: str | None) -> dict:
    """DPDP access request made on someone's behalf (for example by phone or in writing). Logged with the reason."""
    from app.modules.me import privacy

    target = await _data_request_target(session, admin, user_id, erase=False)
    out = await privacy.export(session, target)
    session.add(
        AuditLog(
            actor_id=admin.id,
            action="privacy.export_by_admin",
            target_type="user",
            target_id=target.id,
            ip=ip,
            meta={"reason": data.reason},
        )
    )
    await session.commit()
    return out


async def erase_for_user(
    session: AsyncSession, store, admin: User, user_id: uuid.UUID, data: S.EraseRequestIn, ip: str | None
) -> None:
    from app.modules.me import privacy

    target = await _data_request_target(session, admin, user_id, erase=True)
    await privacy.erase(session, store, target, ip, by=admin.id, reason=data.reason)


def _target_text(t: Target) -> str:
    o = t.obj
    if t.type in ("post", "comment"):
        return o.body or ""
    if t.type == "campaign":
        return f"{o.title}\n{o.description}"
    return ""  # an account has no single text to check


async def ai_flags(session: AsyncSession, mod: User, report_id: uuid.UUID) -> S.AiFlagsOut:
    """Rule and AI suggestions for the reported text, for the moderator's eyes only. Computed on request, never stored."""
    from app.modules.ai import client as ai_client
    from app.modules.ai import service as ai_service

    if mod.role not in CONTENT_ROLES:
        raise AppError("forbidden", "You do not have permission to do this", 403)
    report = await session.get(Report, report_id)
    if report is None or not scope_ok(mod, report.state_id, report.district_id):
        raise AppError("not_found", "Report not found", 404)
    t = await load_target(session, report.target_type, report.target_id)
    text = _target_text(t).strip()
    if not text:
        return S.AiFlagsOut(flags=[], ai_enabled=ai_client.get_backend() is not None, checked_text_chars=0)
    out = await ai_service.check_text(text)
    return S.AiFlagsOut(
        flags=[S.AiFlagItem(kind=f.kind, source=f.source, note=f.note) for f in out.flags],
        ai_enabled=ai_client.get_backend() is not None,
        checked_text_chars=len(text),
    )
