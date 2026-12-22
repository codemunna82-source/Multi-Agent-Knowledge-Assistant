"""DPDP Act rights: a copy of your data, and erasure. See docs/dpdp.md for what is kept and why."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import ObjectStore
from app.db.models import (
    Appeal,
    AuditLog,
    Campaign,
    CampaignMember,
    Comment,
    ConnectedSocialAccount,
    Consent,
    Correction,
    EngagementEvent,
    Issue,
    MediaAsset,
    ModerationAction,
    Notification,
    OtpChallenge,
    Post,
    RefreshToken,
    Report,
    SocialPublishJob,
    User,
    UserProfile,
)
from app.db.models.enums import PublishState, UserStatus

CAP = 10_000
GONE = "[deleted]"


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def _row(o, *cols: str) -> dict:
    out = {}
    for c in cols:
        v = getattr(o, c)
        out[c] = _iso(v.value if hasattr(v, "value") else v)
        if isinstance(out[c], uuid.UUID):
            out[c] = str(out[c])
    return out


async def export(session: AsyncSession, user: User) -> dict:
    uid = user.id

    async def many(model, where, *cols, order=None):
        q = select(model).where(where)
        if order is not None:
            q = q.order_by(order)
        return [_row(o, *cols) for o in (await session.execute(q.limit(CAP))).scalars()]

    profile = await session.get(UserProfile, uid)
    posts = (
        (await session.execute(select(Post).where(Post.author_id == uid).order_by(Post.created_at).limit(CAP))).scalars().all()
    )
    post_rows = [
        _row(p, "id", "kind", "body", "visibility", "claim_type", "moderation_state", "created_at", "deleted_at") for p in posts
    ]
    issues = (
        {i.post_id: i for i in (await session.execute(select(Issue).where(Issue.post_id.in_([p.id for p in posts])))).scalars()}
        if posts
        else {}
    )
    points = {
        str(r[0]): {"latitude": r[1], "longitude": r[2], "shown_publicly": r[3]}
        for r in (
            await session.execute(
                text(
                    "select i.post_id, ST_Y(i.gps::geometry), ST_X(i.gps::geometry), i.gps_public from issues i join posts p on p.id=i.post_id where p.author_id=:u and i.gps is not null"
                ),
                {"u": uid},
            )
        ).all()
    }
    for r in post_rows:
        if (i := issues.get(uuid.UUID(r["id"]))) is not None:
            r["issue"] = {
                "title": i.title,
                "category": i.category.value,
                "status": i.status.value,
                "locality_text": i.locality_text,
                "exact_point": points.get(r["id"]),
            }

    async def pairs(sql: str) -> list[dict]:
        return [dict(r._mapping) for r in (await session.execute(text(sql), {"u": uid})).all()]

    def clean(rows: list[dict]) -> list[dict]:
        return [{k: _iso(str(v) if isinstance(v, uuid.UUID) else v) for k, v in r.items()} for r in rows]

    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "about": "A copy of the personal data Nagrik holds about you. Posts you made are included, including ones that are private or removed.",
        "account": {
            "id": str(uid),
            "phone": user.phone_e164,
            "email": user.email,
            "role": user.role.value,
            "status": user.status.value,
            "locale": user.locale,
            "created_at": _iso(user.created_at),
            "last_seen_at": _iso(user.last_seen_at),
        },
        "profile": _row(profile, "username", "display_name", "bio", "locality_text", "verification_status", "updated_at")
        if profile
        else None,
        "consents": await many(
            Consent,
            Consent.user_id == uid,
            "purpose",
            "notice_version",
            "granted",
            "recorded_at",
            "withdrawn_at",
            order=Consent.recorded_at,
        ),
        "posts": post_rows,
        "comments": await many(
            Comment, Comment.author_id == uid, "id", "post_id", "body", "created_at", "deleted_at", order=Comment.created_at
        ),
        "likes": clean(await pairs("select post_id, created_at from likes where user_id=:u")),
        "reposts": clean(await pairs("select post_id, created_at from reposts where user_id=:u")),
        "bookmarks": clean(await pairs("select post_id, created_at from bookmarks where user_id=:u")),
        "follows": clean(await pairs("select target_type, target_id, created_at from follows where user_id=:u")),
        "campaigns_created": await many(
            Campaign, Campaign.creator_id == uid, "id", "title", "description", "status", "created_at"
        ),
        "campaigns_joined": clean(await pairs("select campaign_id, joined_at from campaign_members where user_id=:u")),
        "reports_filed": await many(
            Report, Report.reporter_id == uid, "target_type", "target_id", "reason", "detail", "status", "created_at"
        ),
        "corrections_requested": await many(
            Correction, Correction.requester_id == uid, "post_id", "statement", "evidence_url", "status", "created_at"
        ),
        "appeals": await many(
            Appeal, Appeal.appellant_id == uid, "moderation_action_id", "statement", "status", "created_at", "decided_at"
        ),
        "moderation_decisions_about_you": clean(
            await pairs(
                "select a.action, a.target_type, a.reason_code, a.note, a.created_at from moderation_actions a where (a.target_type='user' and a.target_id=:u) or (a.target_type='post' and a.target_id in (select id from posts where author_id=:u)) or (a.target_type='comment' and a.target_id in (select id from comments where author_id=:u))"
            )
        ),
        "notifications": await many(
            Notification, Notification.user_id == uid, "type", "target_type", "created_at", order=Notification.created_at
        ),
        "connected_social_accounts": await many(
            ConnectedSocialAccount, ConnectedSocialAccount.user_id == uid, "platform", "handle", "created_at", "revoked_at"
        ),  # tokens are never exported
        "share_history": await many(
            SocialPublishJob, SocialPublishJob.user_id == uid, "platform", "state", "preview_text", "created_at", "confirmed_at"
        ),
        "media": await many(MediaAsset, MediaAsset.owner_id == uid, "id", "kind", "mime_type", "size_bytes", "created_at"),
        "limits": f"Each list shows at most {CAP} newest-first records.",
    }


async def erase(
    session: AsyncSession,
    store: ObjectStore,
    user: User,
    ip: str | None,
    *,
    by: uuid.UUID | None = None,
    reason: str | None = None,
) -> None:
    uid, now = user.id, datetime.now(UTC)
    phone = user.phone_e164
    # Sign-in state
    await session.execute(delete(RefreshToken).where(RefreshToken.user_id == uid))
    if phone:
        await session.execute(delete(OtpChallenge).where(OtpChallenge.phone_e164 == phone))
    # Social: destroy tokens, cancel anything waiting
    await session.execute(
        update(ConnectedSocialAccount)
        .where(ConnectedSocialAccount.user_id == uid)
        .values(revoked_at=now, token_ciphertext=None, token_expires_at=None)
    )
    await session.execute(
        update(SocialPublishJob)
        .where(SocialPublishJob.user_id == uid, SocialPublishJob.state == PublishState.awaiting_confirmation)
        .values(state=PublishState.cancelled)
    )
    # Counters follow the rows that are removed
    await session.execute(
        text(
            "update posts p set like_count = greatest(p.like_count - 1, 0) where p.id in (select post_id from likes where user_id=:u)"
        ),
        {"u": uid},
    )
    await session.execute(
        text(
            "update posts p set repost_count = greatest(p.repost_count - 1, 0) where p.id in (select post_id from reposts where user_id=:u)"
        ),
        {"u": uid},
    )
    await session.execute(
        text(
            "update posts p set comment_count = greatest(p.comment_count - c.n, 0) from (select post_id, count(*) n from comments where author_id=:u and deleted_at is null group by post_id) c where p.id = c.post_id"
        ),
        {"u": uid},
    )
    for table in ("likes", "reposts", "bookmarks", "follows"):
        await session.execute(text(f"delete from {table} where user_id=:u"), {"u": uid})  # noqa: S608  (fixed table names)
    await session.execute(delete(CampaignMember).where(CampaignMember.user_id == uid))
    await session.execute(delete(Notification).where(Notification.user_id == uid))
    await session.execute(delete(EngagementEvent).where(EngagementEvent.user_id == uid))
    # Words and places
    await session.execute(update(Comment).where(Comment.author_id == uid).values(body=GONE, deleted_at=now))
    await session.execute(
        update(Issue)
        .where(Issue.post_id.in_(select(Post.id).where(Post.author_id == uid)))
        .values(title=GONE, locality_text=None, gps=None, embedding=None)
    )
    await session.execute(update(Post).where(Post.author_id == uid).values(body=GONE, deleted_at=now))
    # Files
    for m in (await session.execute(select(MediaAsset).where(MediaAsset.owner_id == uid))).scalars():
        for key in {m.s3_key, m.processed_key} - {None}:
            await store.delete(key)
        await session.delete(m)
    # Identity
    prof = await session.get(UserProfile, uid)
    if prof is not None:
        prof.username = f"deleted-{secrets.token_hex(4)}"
        prof.display_name, prof.bio, prof.avatar_media_id, prof.locality_text = "Deleted user", None, None, None
        prof.home_location_id = prof.state_id = prof.district_id = prof.block_id = None
    user.phone_e164 = user.email = user.cognito_sub = None
    user.status, user.deleted_at, user.last_seen_at = UserStatus.deleted, now, None
    # The audit trail keeps the account id (not personal data) so the deletion itself can be proven.
    session.add(
        AuditLog(
            actor_id=by or uid,
            action="privacy.erase" if by is None else "privacy.erase_by_admin",
            target_type="user",
            target_id=uid,
            ip=ip,
            meta={"reason": reason} if reason else None,
        )
    )
    await session.commit()


__all__ = ["ModerationAction", "erase", "export"]
