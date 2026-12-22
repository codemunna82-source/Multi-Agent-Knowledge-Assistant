import base64
import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.storage import ObjectStore
from app.db.models import (
    Bookmark,
    Comment,
    Follow,
    Hashtag,
    Like,
    Location,
    MediaAsset,
    Notification,
    Office,
    Post,
    Repost,
    User,
    UserProfile,
)
from app.db.models.enums import FollowTarget, ModerationState, NotificationType, PostKind, ScanStatus, UserStatus, Visibility
from app.modules.posts import service as posts
from app.modules.posts import text as txt
from app.modules.posts.schemas import AuthorOut
from app.modules.social.schemas import CommentOut, EngagementOut, FollowItem, NotificationOut
from app.modules.trending.service import record_event


# ---------------------------------------------------------------- shared
async def visible_post(session: AsyncSession, post_id: uuid.UUID, viewer_id: uuid.UUID | None) -> Post:
    rows, _ = await posts.page(session, [Post.id == post_id, posts.visible_to(viewer_id)], 1, None)
    if not rows:
        raise AppError(
            "not_found", "Post not found", 404
        )  # private, followers-only (not followed) and removed all look like missing
    return rows[0]


async def authors(session: AsyncSession, store: ObjectStore, ids: set[uuid.UUID]) -> dict[uuid.UUID, AuthorOut]:
    if not ids:
        return {}
    profiles = {p.user_id: p for p in (await session.execute(select(UserProfile).where(UserProfile.user_id.in_(ids)))).scalars()}
    av_ids = {p.avatar_media_id for p in profiles.values() if p.avatar_media_id}
    avs = (
        {m.id: m for m in (await session.execute(select(MediaAsset).where(MediaAsset.id.in_(av_ids)))).scalars()}
        if av_ids
        else {}
    )
    out = {}
    for uid in ids:
        p = profiles.get(uid)
        av = avs.get(p.avatar_media_id) if p and p.avatar_media_id else None
        out[uid] = AuthorOut(
            username=p.username if p else "deleted",
            display_name=p.display_name if p else "Deleted user",
            avatar_url=store.public_url(str(av.id), av.processed_key)
            if av and av.processed_key and av.scan_status == ScanStatus.clean
            else None,
        )
    return out


async def notify(
    session: AsyncSession,
    to: uuid.UUID,
    type_: NotificationType,
    actor: uuid.UUID,
    target_type: str,
    target_id: uuid.UUID,
    snippet: str | None = None,
    *,
    once: bool = False,
) -> None:
    """Nobody is notified about their own actions. With once=True, repeating the same action (like, unlike, like) does not repeat the notification."""
    if to == actor:
        return
    if once:
        exists = await session.scalar(
            select(Notification.id).where(
                Notification.user_id == to,
                Notification.type == type_,
                Notification.actor_id == actor,
                Notification.target_id == target_id,
            )
        )
        if exists:
            return
    session.add(
        Notification(
            user_id=to,
            type=type_,
            actor_id=actor,
            target_type=target_type,
            target_id=target_id,
            payload={"snippet": snippet[:120]} if snippet else None,
        )
    )


# ---------------------------------------------------------------- likes, reposts, bookmarks
async def _state(session: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID) -> EngagementOut:
    post = await session.get(Post, post_id, populate_existing=True)
    has = lambda m: session.scalar(select(func.count()).select_from(m).where(m.user_id == user_id, m.post_id == post_id))  # noqa: E731
    return EngagementOut(
        liked=bool(await has(Like)),
        reposted=bool(await has(Repost)),
        bookmarked=bool(await has(Bookmark)),
        like_count=post.like_count,
        repost_count=post.repost_count,
        comment_count=post.comment_count,
    )


async def _add(session: AsyncSession, model, user_id: uuid.UUID, post_id: uuid.UUID, counter: str | None) -> bool:
    res = await session.execute(
        pg_insert(model).values(user_id=user_id, post_id=post_id).on_conflict_do_nothing().returning(model.user_id)
    )
    inserted = res.first() is not None
    if inserted and counter:
        await session.execute(update(Post).where(Post.id == post_id).values({counter: getattr(Post, counter) + 1}))
    return inserted


async def _remove(session: AsyncSession, model, user_id: uuid.UUID, post_id: uuid.UUID, counter: str | None) -> bool:
    res = await session.execute(delete(model).where(model.user_id == user_id, model.post_id == post_id).returning(model.user_id))
    removed = res.first() is not None
    if removed and counter:
        await session.execute(
            update(Post).where(Post.id == post_id).values({counter: func.greatest(getattr(Post, counter) - 1, 0)})
        )
    return removed


def _no_self_engagement(post: Post, user: User) -> None:
    if post.author_id == user.id:
        raise AppError("own_post", "You cannot like or repost your own post", 422)


async def like(session: AsyncSession, user: User, post_id: uuid.UUID, on: bool) -> EngagementOut:
    post = await visible_post(session, post_id, user.id)
    if on:
        _no_self_engagement(post, user)
        if await _add(session, Like, user.id, post_id, "like_count"):
            await record_event(session, user.id, post, "like")
            await notify(session, post.author_id, NotificationType.like, user.id, "post", post_id, post.body, once=True)
    else:
        await _remove(session, Like, user.id, post_id, "like_count")
    await session.commit()
    return await _state(session, user.id, post_id)


async def repost(session: AsyncSession, user: User, post_id: uuid.UUID, on: bool) -> EngagementOut:
    post = await visible_post(session, post_id, user.id)
    if on:
        _no_self_engagement(post, user)
        if post.visibility != Visibility.public:
            raise AppError("not_repostable", "Only public posts can be reposted", 422)
        if await _add(session, Repost, user.id, post_id, "repost_count"):
            await record_event(session, user.id, post, "repost")
            await notify(session, post.author_id, NotificationType.repost, user.id, "post", post_id, post.body, once=True)
    else:
        await _remove(session, Repost, user.id, post_id, "repost_count")
    await session.commit()
    return await _state(session, user.id, post_id)


async def bookmark(session: AsyncSession, user: User, post_id: uuid.UUID, on: bool) -> EngagementOut:
    await visible_post(session, post_id, user.id)
    await (_add if on else _remove)(session, Bookmark, user.id, post_id, None)
    await session.commit()
    return await _state(session, user.id, post_id)


# ---------------------------------------------------------------- comments
def _cursor(ts: datetime, id_: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{ts.isoformat()}|{id_}".encode()).decode()


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, _, i = base64.urlsafe_b64decode(cursor.encode()).decode().partition("|")
        return datetime.fromisoformat(ts).astimezone(UTC), uuid.UUID(i)
    except Exception as exc:  # noqa: BLE001
        raise AppError("invalid_cursor", "Invalid cursor", 400) from exc


_LIVE = and_(Comment.deleted_at.is_(None), Comment.moderation_state == ModerationState.visible)


async def add_comment(
    session: AsyncSession, store: ObjectStore, user: User, post_id: uuid.UUID, body_raw: str, parent_id: uuid.UUID | None
) -> CommentOut:
    if await session.get(UserProfile, user.id) is None:
        raise AppError("profile_required", "Create your profile first", 409)
    post = await visible_post(session, post_id, user.id)
    body = txt.normalize_body(body_raw)
    if not body:
        raise AppError("empty_comment", "Write something first", 422, {"body": "Required"})
    if len(body) > 1000:
        raise AppError("comment_too_long", "Comments can be up to 1000 characters", 422, {"body": "Too long"})
    parent = None
    if parent_id:
        parent = await session.get(Comment, parent_id)
        if (
            parent is None
            or parent.post_id != post_id
            or parent.deleted_at is not None
            or parent.moderation_state != ModerationState.visible
        ):
            raise AppError("not_found", "The comment you are replying to is not available", 404)
        if parent.parent_id:  # flatten: replies to replies attach to the top-level comment
            parent = await session.get(Comment, parent.parent_id)
    dup = await session.scalar(
        select(Comment.id).where(
            Comment.author_id == user.id,
            Comment.post_id == post_id,
            Comment.body == body,
            Comment.created_at > text("now() - interval '2 minutes'"),
            Comment.deleted_at.is_(None),
        )
    )
    if dup:
        raise AppError("duplicate_comment", "You already posted this a moment ago", 409)
    c = Comment(post_id=post_id, parent_id=parent.id if parent else None, author_id=user.id, body=body)
    session.add(c)
    await session.flush()
    await session.execute(update(Post).where(Post.id == post_id).values(comment_count=Post.comment_count + 1))
    await record_event(session, user.id, post, "comment")
    await notify(session, post.author_id, NotificationType.comment, user.id, "post", post_id, body)
    if parent and parent.author_id != post.author_id:
        await notify(session, parent.author_id, NotificationType.comment, user.id, "post", post_id, body)
    names = txt.extract_mentions(body)
    if names:
        for uid in (await session.execute(select(UserProfile.user_id).where(UserProfile.username.in_(names)))).scalars():
            if uid not in {post.author_id, parent.author_id if parent else None}:
                await notify(session, uid, NotificationType.mention, user.id, "post", post_id, body)
    await session.commit()
    a = await authors(session, store, {user.id})
    return CommentOut(
        id=c.id,
        post_id=post_id,
        parent_id=c.parent_id,
        author=a[user.id],
        body=body,
        reply_count=0,
        created_at=c.created_at,
        is_mine=True,
    )


async def list_comments(
    session: AsyncSession,
    store: ObjectStore,
    viewer: User | None,
    post_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    limit: int,
    cursor: str | None,
) -> tuple[list[CommentOut], str | None]:
    await visible_post(session, post_id, viewer.id if viewer else None)
    if parent_id:
        parent = await session.get(Comment, parent_id)
        if parent is None or parent.post_id != post_id or parent.deleted_at is not None:
            raise AppError("not_found", "Comment not found", 404)
    q = select(Comment).where(
        Comment.post_id == post_id, _LIVE, Comment.parent_id == parent_id if parent_id else Comment.parent_id.is_(None)
    )
    if cursor:
        ts, last = _decode(cursor)
        q = q.where(or_(Comment.created_at > ts, and_(Comment.created_at == ts, Comment.id > last)))
    rows = list((await session.execute(q.order_by(Comment.created_at, Comment.id).limit(limit + 1))).scalars())
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = _cursor(rows[-1].created_at, rows[-1].id)
    ids = [r.id for r in rows]
    counts = (
        dict(
            (
                await session.execute(
                    select(Comment.parent_id, func.count()).where(Comment.parent_id.in_(ids), _LIVE).group_by(Comment.parent_id)
                )
            ).all()
        )
        if ids
        else {}
    )
    names = await authors(session, store, {r.author_id for r in rows})
    return [
        CommentOut(
            id=r.id,
            post_id=r.post_id,
            parent_id=r.parent_id,
            author=names[r.author_id],
            body=r.body,
            reply_count=counts.get(r.id, 0),
            created_at=r.created_at,
            is_mine=bool(viewer and viewer.id == r.author_id),
        )
        for r in rows
    ], nxt


async def delete_comment(session: AsyncSession, user: User, comment_id: uuid.UUID) -> None:
    c = await session.get(Comment, comment_id)
    if c is None or c.deleted_at is not None or c.author_id != user.id:
        raise AppError("not_found", "Comment not found", 404)
    now = datetime.now(UTC)
    removed = 1
    c.deleted_at = now
    if c.parent_id is None:  # removing a top-level comment removes its replies from view
        res = await session.execute(
            update(Comment).where(Comment.parent_id == c.id, Comment.deleted_at.is_(None)).values(deleted_at=now)
        )
        removed += res.rowcount or 0
    await session.execute(
        update(Post).where(Post.id == c.post_id).values(comment_count=func.greatest(Post.comment_count - removed, 0))
    )
    await session.commit()


async def my_bookmarks(session: AsyncSession, user: User, limit: int, cursor: str | None) -> tuple[list[Post], str | None]:
    """Newest saved first. Posts that are no longer visible simply drop out."""
    q = (
        select(Post, Bookmark.created_at)
        .join(Bookmark, Bookmark.post_id == Post.id)
        .where(Bookmark.user_id == user.id, posts.visible_to(user.id))
    )
    if cursor:
        ts, last = _decode(cursor)
        q = q.where(or_(Bookmark.created_at < ts, and_(Bookmark.created_at == ts, Post.id < last)))
    rows = (await session.execute(q.order_by(Bookmark.created_at.desc(), Post.id.desc()).limit(limit + 1))).all()
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = _cursor(rows[-1][1], rows[-1][0].id)
    return [r[0] for r in rows], nxt


# ---------------------------------------------------------------- follows
MAX_FOLLOWS = 2000
FollowKindT = Literal["user", "location", "office", "issue", "hashtag"]


async def resolve_target(session: AsyncSession, viewer: User, kind: str, key: str) -> tuple[FollowTarget, uuid.UUID, str | None]:
    """Turns the natural key in the URL into (type, id), checking the target exists and may be followed."""
    nf = AppError("not_found", "Not found", 404)
    if kind == "user":
        row = (
            await session.execute(
                select(UserProfile, User).join(User, User.id == UserProfile.user_id).where(UserProfile.username == key.lower())
            )
        ).first()
        if row is None or row[1].status != UserStatus.active or row[1].deleted_at is not None:
            raise nf
        if row[1].id == viewer.id:
            raise AppError("own_account", "You cannot follow yourself", 422)
        return FollowTarget.user, row[1].id, row[0].username
    try:
        ident = uuid.UUID(key) if kind != "hashtag" else None
    except ValueError as exc:
        raise nf from exc
    if kind == "hashtag":
        h = await session.scalar(select(Hashtag).where(Hashtag.tag == txt.normalize_tag(key.lstrip("#"))))
        if h is None:
            raise nf
        return FollowTarget.hashtag, h.id, None
    if kind == "location":
        loc = await session.get(Location, ident)
        if loc is None or not loc.is_active or loc.level.value == "country":
            raise nf
        return FollowTarget.location, loc.id, None
    if kind == "office":
        if await session.get(Office, ident) is None:
            raise nf
        return FollowTarget.office, ident, None
    if kind == "issue":
        post = await visible_post(session, ident, viewer.id)
        if post.kind != PostKind.issue:
            raise nf
        return FollowTarget.issue, ident, None
    raise nf


async def set_follow(session: AsyncSession, viewer: User, kind: str, key: str, on: bool) -> bool:
    target, tid, _ = await resolve_target(session, viewer, kind, key)
    if on:
        n = await session.scalar(select(func.count()).select_from(Follow).where(Follow.user_id == viewer.id))
        if (n or 0) >= MAX_FOLLOWS:
            raise AppError("follow_limit", "You are following the maximum number of things", 422)
        res = await session.execute(
            pg_insert(Follow)
            .values(user_id=viewer.id, target_type=target, target_id=tid)
            .on_conflict_do_nothing()
            .returning(Follow.user_id)
        )
        if res.first() is not None and target == FollowTarget.user:
            await notify(session, tid, NotificationType.follow, viewer.id, "user", viewer.id, once=True)
    else:
        await session.execute(
            delete(Follow).where(Follow.user_id == viewer.id, Follow.target_type == target, Follow.target_id == tid)
        )
    await session.commit()
    return on


async def following_list(session: AsyncSession, viewer: User) -> list[FollowItem]:
    rows = (
        (
            await session.execute(
                select(Follow).where(Follow.user_id == viewer.id).order_by(Follow.created_at.desc()).limit(MAX_FOLLOWS)
            )
        )
        .scalars()
        .all()
    )
    by: dict[FollowTarget, list[uuid.UUID]] = {}
    for f in rows:
        by.setdefault(f.target_type, []).append(f.target_id)
    labels: dict[tuple[FollowTarget, uuid.UUID], tuple[str, str | None]] = {}
    if by.get(FollowTarget.user):
        for p in (await session.execute(select(UserProfile).where(UserProfile.user_id.in_(by[FollowTarget.user])))).scalars():
            labels[(FollowTarget.user, p.user_id)] = (p.display_name, p.username)
    if by.get(FollowTarget.location):
        for k, v in (await posts._labels(session, set(by[FollowTarget.location]))).items():
            labels[(FollowTarget.location, k)] = (v, None)
    if by.get(FollowTarget.office):
        for o in (await session.execute(select(Office).where(Office.id.in_(by[FollowTarget.office])))).scalars():
            labels[(FollowTarget.office, o.id)] = (o.title, None)
    if by.get(FollowTarget.hashtag):
        for h in (await session.execute(select(Hashtag).where(Hashtag.id.in_(by[FollowTarget.hashtag])))).scalars():
            labels[(FollowTarget.hashtag, h.id)] = (f"#{h.display}", None)
    if by.get(FollowTarget.issue):
        from app.db.models import Issue

        for i in (await session.execute(select(Issue).where(Issue.post_id.in_(by[FollowTarget.issue])))).scalars():
            labels[(FollowTarget.issue, i.post_id)] = (i.title, None)
    return [
        FollowItem(
            type=f.target_type.value,
            id=f.target_id,
            label=labels[(f.target_type, f.target_id)][0],
            username=labels[(f.target_type, f.target_id)][1],
        )  # type: ignore[arg-type]
        for f in rows
        if (f.target_type, f.target_id) in labels
    ]


async def following_branches(session: AsyncSession, user_id: uuid.UUID) -> list:
    """One condition per kind of thing the user follows; kinds they follow nothing of are left out.

    Follows are read first (capped at MAX_FOLLOWS) so each branch is built from known ids. Handing Postgres a
    subquery for "places I follow" made it guess, wrongly, that matches were common and scan every post.
    """
    from app.db.models import PostHashtag
    from app.db.models.enums import LocationLevel

    rows = (
        await session.execute(select(Follow.target_type, Follow.target_id).where(Follow.user_id == user_id).limit(MAX_FOLLOWS))
    ).all()
    by: dict[FollowTarget, list[uuid.UUID]] = {}
    for kind, tid in rows:
        by.setdefault(kind, []).append(tid)

    out: list = []
    if by.get(FollowTarget.user):
        out.append(Post.author_id.in_(by[FollowTarget.user]))
    if by.get(FollowTarget.hashtag):
        out.append(Post.id.in_(select(PostHashtag.post_id).where(PostHashtag.hashtag_id.in_(by[FollowTarget.hashtag]))))
    if by.get(FollowTarget.issue):
        out.append(Post.id.in_(by[FollowTarget.issue]))
    if by.get(FollowTarget.location):
        places = (
            await session.execute(select(Location.id, Location.level).where(Location.id.in_(by[FollowTarget.location])))
        ).all()
        column = {
            LocationLevel.state: Post.state_id,
            LocationLevel.district: Post.district_id,
            LocationLevel.block: Post.block_id,
            LocationLevel.village: Post.village_id,
        }
        grouped: dict = {}
        other: list[uuid.UUID] = []
        for lid, level in places:
            if level in column:
                grouped.setdefault(level, []).append(lid)
            else:
                other.append(lid)
        for level, ids in grouped.items():
            out.append(column[level].in_(ids))
        if other:  # levels posts carry no column for (division, tehsil, ward...): fall back to the path tree
            out.append(
                Post.location_id.in_(
                    select(Location.id).where(
                        text("exists (select 1 from locations f where f.id = any(:ids) and locations.path <@ f.path)").bindparams(
                            ids=other
                        )
                    )
                )
            )
    return out


async def following_page(session: AsyncSession, user_id: uuid.UUID, limit: int, cursor: str | None):
    """Newest-first posts from what the user follows.

    A single OR across the four follow kinds makes Postgres walk the whole created_at index and filter,
    which was ~1.5 s on 200k posts. Taking the newest `limit + 1` of each kind separately and merging
    keeps every branch on its own index.
    """
    from sqlalchemy import union_all

    base = [posts.visible_to(user_id)]
    if cursor:
        ts, last = posts.decode_cursor(cursor)
        base.append(or_(Post.created_at < ts, and_(Post.created_at == ts, Post.id < last)))
    order = (Post.created_at.desc(), Post.id.desc())
    parts = [
        select(Post.id.label("id"), Post.created_at.label("created_at"))
        .where(*base, branch)
        .order_by(*order)
        .limit(limit + 1)
        .subquery()
        .select()
        for branch in await following_branches(session, user_id)
    ]
    if not parts:
        return [], None
    ids = union_all(*parts).subquery()
    top = select(ids.c.id, ids.c.created_at).distinct().order_by(ids.c.created_at.desc(), ids.c.id.desc()).limit(limit + 1)
    q = select(Post).where(Post.id.in_(select(top.subquery().c.id))).order_by(*order)
    rows = list((await session.execute(q)).scalars())
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = posts.encode_cursor(rows[-1].created_at, rows[-1].id)
    return rows, nxt


async def notifications(
    session: AsyncSession, store: ObjectStore, user: User, limit: int, cursor: str | None
) -> tuple[list[NotificationOut], str | None]:
    q = select(Notification).where(Notification.user_id == user.id)
    if cursor:
        ts, last = _decode(cursor)
        q = q.where(or_(Notification.created_at < ts, and_(Notification.created_at == ts, Notification.id < last)))
    rows = list(
        (await session.execute(q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1))).scalars()
    )
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = _cursor(rows[-1].created_at, rows[-1].id)
    names = await authors(session, store, {r.actor_id for r in rows if r.actor_id})
    return [
        NotificationOut(
            id=r.id,
            type=r.type,
            actor=names.get(r.actor_id) if r.actor_id else None,
            target_type=r.target_type,
            target_id=r.target_id,
            snippet=(r.payload or {}).get("snippet"),
            created_at=r.created_at,
            read=r.read_at is not None,
        )
        for r in rows
    ], nxt


async def mark_read(session: AsyncSession, user: User, ids: list[uuid.UUID] | None) -> None:
    q = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if ids is not None:
        q = q.where(Notification.id.in_(ids))
    await session.execute(q.values(read_at=datetime.now(UTC)))
    await session.commit()


async def unread_count(session: AsyncSession, user: User) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
    ) or 0
