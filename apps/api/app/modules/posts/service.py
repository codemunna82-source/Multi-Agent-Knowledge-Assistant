import base64
import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.storage import ObjectStore
from app.db.models import (
    Bookmark,
    Follow,
    Hashtag,
    Issue,
    Like,
    Location,
    MediaAsset,
    Mention,
    Post,
    PostHashtag,
    Repost,
    User,
    UserProfile,
)
from app.db.models.enums import FollowTarget, MentionTarget, ModerationState, PostKind, ScanStatus, VerificationStatus, Visibility
from app.modules.geography import service as geo
from app.modules.media import service as media_service
from app.modules.posts import text as txt
from app.modules.posts.schemas import (
    AuthorOut,
    CountsOut,
    IssueBrief,
    PostIn,
    PostLocationOut,
    PostMediaOut,
    PostOut,
    ViewerState,
)


# ---------------------------------------------------------------- create
async def create_post(
    session: AsyncSession,
    user: User,
    data: PostIn,
    *,
    kind: PostKind = PostKind.post,
    max_chars: int | None = None,
    commit: bool = True,
) -> Post:
    """With commit=False the caller adds its own rows (an issue's structured fields) and commits once."""
    s = get_settings()
    profile = await session.get(UserProfile, user.id)
    if profile is None:
        raise AppError("profile_required", "Create your profile first", 409)
    body = txt.normalize_body(data.body)
    if not body:
        raise AppError("empty_post", "Write something first", 422, {"body": "Required"})
    limit = max_chars or s.post_max_chars
    if len(body) > limit:
        raise AppError("post_too_long", f"Posts can be up to {limit} characters", 422, {"body": "Too long"})
    tags = txt.extract_hashtags(body)

    # identical text from the same author in the last 5 minutes is almost always a double tap or spam
    recent = (
        await session.execute(
            select(Post.id)
            .where(
                Post.author_id == user.id,
                Post.body == body,
                Post.deleted_at.is_(None),
                Post.created_at > text("now() - interval '5 minutes'"),
            )
            .limit(1)
        )
    ).first()
    if recent:
        raise AppError("duplicate_post", "You already posted this a moment ago", 409)

    location_id = data.location_id or profile.home_location_id
    loc_fields: dict = {"location_id": None, "state_id": None, "district_id": None, "block_id": None, "village_id": None}
    if location_id:
        loc = await geo.get_location(session, location_id)
        if loc is None or not loc.is_active or loc.level.value == "country":
            raise AppError(
                "invalid_location", "Choose a state, district or smaller area", 422, {"location_id": "Unknown location"}
            )
        chain = await geo.ancestors_of(session, loc)
        ids = geo.denormalised_ids(chain, loc)
        loc_fields = {"location_id": loc.id, **ids, "village_id": loc.id if loc.level.value == "village" else None}

    media = await media_service.owned_clean_unattached(session, user.id, data.media_ids) if data.media_ids else []
    images = [m for m in media if m.kind.value == "image"]
    videos = [m for m in media if m.kind.value == "video"]
    if videos and (len(videos) > 1 or images):
        raise AppError("invalid_media", "Attach up to 4 images or 1 video", 422, {"media_ids": "Too many or mixed"})

    post = Post(
        author_id=user.id,
        kind=kind,
        body=body,
        language=txt.detect_language(body),
        visibility=data.visibility,
        claim_type=data.claim_type,
        **loc_fields,
    )
    session.add(post)
    await session.flush()
    for m in media:
        m.post_id = post.id

    if tags:
        await session.execute(
            pg_insert(Hashtag).values([{"tag": n, "display": d} for n, d in tags]).on_conflict_do_nothing(index_elements=["tag"])
        )
        ids = (await session.execute(select(Hashtag.id).where(Hashtag.tag.in_([n for n, _ in tags])))).scalars().all()
        session.add_all([PostHashtag(post_id=post.id, hashtag_id=i) for i in ids])

    names = txt.extract_mentions(body)
    if names:
        found = (await session.execute(select(UserProfile.user_id).where(UserProfile.username.in_(names)))).scalars().all()
        session.add_all([Mention(post_id=post.id, target_type=MentionTarget.user, target_id=i) for i in found])
    if commit:
        await session.commit()
    return post


# ---------------------------------------------------------------- hydrate
async def _labels(session: AsyncSession, loc_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not loc_ids:
        return {}
    rows = await session.execute(
        text(
            "select l.id, string_agg(a.name_en, ', ' order by nlevel(a.path) desc) "
            "from locations l join locations a on a.path @> l.path and a.level <> 'country' "
            "where l.id = any(:ids) group by l.id"
        ),
        {"ids": list(loc_ids)},
    )
    return {r[0]: r[1] for r in rows}


async def hydrate(session: AsyncSession, store: ObjectStore, posts: list[Post], viewer_id: uuid.UUID | None) -> list[PostOut]:
    if not posts:
        return []
    ids = [p.id for p in posts]
    authors = {
        p.user_id: p
        for p in (
            await session.execute(select(UserProfile).where(UserProfile.user_id.in_({x.author_id for x in posts})))
        ).scalars()
    }
    avatar_ids = {a.avatar_media_id for a in authors.values() if a.avatar_media_id}
    avatars: dict[uuid.UUID, MediaAsset] = {}
    if avatar_ids:
        avatars = {m.id: m for m in (await session.execute(select(MediaAsset).where(MediaAsset.id.in_(avatar_ids)))).scalars()}
    media_by_post: dict[uuid.UUID, list[MediaAsset]] = {}
    for m in (
        await session.execute(
            select(MediaAsset)
            .where(
                MediaAsset.post_id.in_(ids),
                MediaAsset.issue_update_id.is_(None),  # photos on a timeline update belong to the update, not the card
                MediaAsset.scan_status == ScanStatus.clean,
            )
            .order_by(MediaAsset.created_at)
        )
    ).scalars():
        media_by_post.setdefault(m.post_id, []).append(m)
    tags: dict[uuid.UUID, list[str]] = {}
    for pid, display in (
        await session.execute(
            select(PostHashtag.post_id, Hashtag.display)
            .join(Hashtag, Hashtag.id == PostHashtag.hashtag_id)
            .where(PostHashtag.post_id.in_(ids))
            .order_by(Hashtag.display)
        )
    ).all():
        tags.setdefault(pid, []).append(display)
    mentions: dict[uuid.UUID, list[str]] = {}
    for pid, uname in (
        await session.execute(
            select(Mention.post_id, UserProfile.username)
            .join(UserProfile, UserProfile.user_id == Mention.target_id)
            .where(Mention.post_id.in_(ids), Mention.target_type == MentionTarget.user)
        )
    ).all():
        mentions.setdefault(pid, []).append(uname)
    briefs = {
        i.post_id: IssueBrief(title=i.title, category=i.category, status=i.status, status_changed_at=i.status_changed_at)
        for i in (await session.execute(select(Issue).where(Issue.post_id.in_(ids)))).scalars()
    }
    liked: set[uuid.UUID] = set()
    reposted: set[uuid.UUID] = set()
    saved: set[uuid.UUID] = set()
    if viewer_id:
        liked = set(
            (await session.execute(select(Like.post_id).where(Like.user_id == viewer_id, Like.post_id.in_(ids)))).scalars()
        )
        reposted = set(
            (await session.execute(select(Repost.post_id).where(Repost.user_id == viewer_id, Repost.post_id.in_(ids)))).scalars()
        )
        saved = set(
            (
                await session.execute(select(Bookmark.post_id).where(Bookmark.user_id == viewer_id, Bookmark.post_id.in_(ids)))
            ).scalars()
        )
    labels = await _labels(session, {p.location_id for p in posts if p.location_id})
    locs = (
        {
            loc.id: loc
            for loc in (
                await session.execute(select(Location).where(Location.id.in_({p.location_id for p in posts if p.location_id})))
            ).scalars()
        }
        if labels
        else {}
    )

    out = []
    for p in posts:
        a = authors.get(p.author_id)
        av = avatars.get(a.avatar_media_id) if a and a.avatar_media_id else None
        out.append(
            PostOut(
                id=p.id,
                author=AuthorOut(
                    username=a.username if a else "unknown",
                    display_name=a.display_name if a else "Unknown",
                    avatar_url=store.public_url(str(av.id), av.processed_key)
                    if av and av.processed_key and av.scan_status == ScanStatus.clean
                    else None,
                    verified=bool(a and a.verification_status == VerificationStatus.verified),
                ),
                body=p.body,
                language=p.language,
                visibility=p.visibility,
                claim_type=p.claim_type,
                kind=p.kind.value,
                issue=briefs.get(p.id),
                location=PostLocationOut(id=p.location_id, level=locs[p.location_id].level, label=labels[p.location_id])
                if p.location_id in labels
                else None,
                media=[
                    PostMediaOut(
                        id=m.id,
                        kind=m.kind.value,
                        url=store.public_url(str(m.id), m.processed_key),
                        width=m.width,
                        height=m.height,
                    )
                    for m in media_by_post.get(p.id, [])
                    if m.processed_key
                ],
                hashtags=tags.get(p.id, []),
                mentions=mentions.get(p.id, []),
                counts=CountsOut(likes=p.like_count, comments=p.comment_count, reposts=p.repost_count),
                created_at=p.created_at,
                viewer=ViewerState(liked=p.id in liked, reposted=p.id in reposted, bookmarked=p.id in saved),
                is_mine=viewer_id == p.author_id,
            )
        )
    return out


# ---------------------------------------------------------------- queries
def visible_to(viewer_id: uuid.UUID | None):
    """A post is listable if it is live and public, the viewer's own, or 'followers only' by someone the viewer follows."""
    live = and_(Post.deleted_at.is_(None), Post.moderation_state == ModerationState.visible)
    public = Post.visibility == Visibility.public
    if not viewer_id:
        return and_(live, public)
    followed_authors = select(Follow.target_id).where(Follow.user_id == viewer_id, Follow.target_type == FollowTarget.user)
    followers_only = and_(Post.visibility == Visibility.followers, Post.author_id.in_(followed_authors))
    return and_(live, or_(public, Post.author_id == viewer_id, followers_only))


def encode_cursor(created_at: datetime, id_: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{created_at.isoformat()}|{id_}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, _, id_ = base64.urlsafe_b64decode(cursor.encode()).decode().partition("|")
        return datetime.fromisoformat(ts).astimezone(UTC), uuid.UUID(id_)
    except Exception as exc:  # noqa: BLE001
        raise AppError("invalid_cursor", "Invalid cursor", 400) from exc


def located_under(scope_id: uuid.UUID):
    """Post is about this area or anything inside it (ltree subtree, GiST-indexed)."""
    sub = select(Location.id).where(
        text("locations.path <@ (select path from locations where id = :scope)").bindparams(scope=scope_id)
    )
    return Post.location_id.in_(sub)


async def page(session: AsyncSession, conditions: list, limit: int, cursor: str | None) -> tuple[list[Post], str | None]:
    q = select(Post).where(*conditions)
    if cursor:
        ts, last = decode_cursor(cursor)
        q = q.where(or_(Post.created_at < ts, and_(Post.created_at == ts, Post.id < last)))
    rows = list((await session.execute(q.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1))).scalars())
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = encode_cursor(rows[-1].created_at, rows[-1].id)
    return rows, nxt
