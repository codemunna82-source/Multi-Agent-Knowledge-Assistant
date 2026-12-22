import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Campaign, EngagementEvent, Hashtag, Issue, Location, Post, TrendSnapshot
from app.modules.posts import service as posts
from app.modules.posts.schemas import IssueBrief
from app.modules.trending import formula
from app.modules.trending.schemas import Methodology, TrendItem, TrendPage

NIL = uuid.UUID(int=0)
MAX_ITEMS = 20

# Shared visibility rules: only live, public posts; closed and resolved issues do not trend.
_SCOPE = """
  and p.deleted_at is null and p.visibility = 'public' and p.moderation_state = 'visible'
  and (cast(:scope as uuid) is null or p.location_id in (
        select id from locations where path <@ (select path from locations where id = cast(:scope as uuid))))
"""
_USER = "u.status = 'active' and u.deleted_at is null"

_ISSUE_TOUCHES = """
with eng as (
  select post_id, user_id, created_at as at, false as effort from likes
  union all select post_id, author_id, created_at, true from comments where deleted_at is null and moderation_state = 'visible'
  union all select post_id, user_id, created_at, true from reposts
)
select e.post_id, e.user_id, e.at, e.effort,
       extract(epoch from (cast(:now as timestamptz) - u.created_at)) / 86400.0 as age_days,
       cast(coalesce(up.block_id, up.district_id, up.home_location_id) as text) as area
from eng e
join posts p on p.id = e.post_id
join issues i on i.post_id = p.id and i.status not in ('closed', 'resolved')
join users u on u.id = e.user_id
left join user_profiles up on up.user_id = e.user_id
where e.at >= :since and e.at <= :now and e.user_id <> p.author_id and @USER@ @SCOPE@
""".replace("@USER@", _USER).replace("@SCOPE@", _SCOPE)

_TAG_TOUCHES = """
select ph.hashtag_id as post_id, p.author_id as user_id, p.created_at as at, true as effort,
       extract(epoch from (cast(:now as timestamptz) - u.created_at)) / 86400.0 as age_days,
       cast(coalesce(up.block_id, up.district_id, up.home_location_id) as text) as area
from post_hashtags ph
join posts p on p.id = ph.post_id
join users u on u.id = p.author_id
left join user_profiles up on up.user_id = p.author_id
where p.created_at >= :since and p.created_at <= :now and @USER@ @SCOPE@
""".replace("@USER@", _USER).replace("@SCOPE@", _SCOPE)

_CAMPAIGN_TOUCHES = """
with t as (
  select c.id as cid, p.author_id as uid, p.created_at as at
  from campaigns c
  join post_hashtags ph on ph.hashtag_id = c.hashtag_id
  join posts p on p.id = ph.post_id
  where p.deleted_at is null and p.visibility = 'public' and p.moderation_state = 'visible'
  union all
  select c.id, m.user_id, m.joined_at from campaign_members m join campaigns c on c.id = m.campaign_id
)
select t.cid as post_id, t.uid as user_id, t.at, true as effort,
       extract(epoch from (cast(:now as timestamptz) - u.created_at)) / 86400.0 as age_days,
       cast(coalesce(up.block_id, up.district_id, up.home_location_id) as text) as area
from t
join campaigns c on c.id = t.cid and c.status = 'active'
join users u on u.id = t.uid
left join user_profiles up on up.user_id = t.uid
where t.at >= :since and t.at <= :now and t.uid <> c.creator_id and @USER@
  and (cast(:scope as uuid) is null or c.location_id in (
        select id from locations where path <@ (select path from locations where id = cast(:scope as uuid))))
""".replace("@USER@", _USER)

_EVIDENCE = """
select distinct iu.issue_id from issue_updates iu where iu.claim_type = 'verified_fact' and iu.issue_id = any(:ids)
"""


async def record_event(session: AsyncSession, user_id: uuid.UUID, post: Post, event_type: str) -> None:
    """Appends to the engagement log inside the caller's transaction (the caller commits).

    The log is for audit and later analysis. Scores are computed from the like, comment and repost rows themselves, so an
    undone like stops counting even though its log entry stays."""
    session.add(
        EngagementEvent(
            user_id=user_id,
            target_post_id=post.id,
            event_type=event_type,
            state_id=post.state_id,
            district_id=post.district_id,
            block_id=post.block_id,
            village_id=post.village_id,
        )
    )


async def _scope_id(session: AsyncSession, location_id: uuid.UUID) -> tuple[uuid.UUID | None, Location]:
    loc = await session.get(Location, location_id)
    if loc is None:
        raise LookupError("location")
    return (None if loc.level.value == "country" else loc.id), loc


async def compute(
    session: AsyncSession, location_id: uuid.UUID, window_hours: int, subject: str, now: datetime | None = None
) -> list[TrendItem]:
    """Scores everything in the area, stores a snapshot batch (append-only history), and returns the ranked items."""
    now = now or datetime.now(UTC)
    scope, _ = await _scope_id(session, location_id)
    since = now - timedelta(hours=2 * window_hours)  # this window plus the one before, for growth
    sql = {"issue": _ISSUE_TOUCHES, "hashtag": _TAG_TOUCHES, "campaign": _CAMPAIGN_TOUCHES}[subject]
    rows = (await session.execute(text(sql), {"now": now, "since": since, "scope": scope})).all()

    by: dict[uuid.UUID, list[formula.Touch]] = {}
    for r in rows:
        by.setdefault(r.post_id, []).append(formula.Touch(str(r.user_id), r.at, bool(r.effort), float(r.age_days), r.area))
    evidence: set[uuid.UUID] = set()
    if subject == "issue" and by:
        evidence = set((await session.execute(text(_EVIDENCE), {"ids": list(by)})).scalars())
    minimum = get_settings().trend_min_participants

    scored = []
    for sid, touches in by.items():
        res = formula.score(touches, now=now, window_hours=window_hours, evidence=sid in evidence, min_participants=minimum)
        if res.eligible and res.score > 0:
            scored.append((sid, res))
    scored.sort(key=lambda x: (-x[1].score, str(x[0])))  # ties break by id, never by anything a person controls
    scored = scored[:MAX_ITEMS]

    for rank, (sid, res) in enumerate(scored, start=1):
        session.add(
            TrendSnapshot(
                location_id=location_id,
                window_hours=window_hours,
                subject_type=subject,
                subject_id=sid,
                rank=rank,
                score=res.score,
                unique_participants=res.participants,
                formula_version=formula.VERSION,
                breakdown=res.factors,
                computed_at=now,
            )
        )
    if not scored:  # a marker row records "computed, nothing qualified", so an empty answer is not mistaken for a missing one
        session.add(
            TrendSnapshot(
                location_id=location_id,
                window_hours=window_hours,
                subject_type=subject,
                subject_id=NIL,
                rank=0,
                score=0,
                unique_participants=0,
                formula_version=formula.VERSION,
                breakdown=None,
                computed_at=now,
            )
        )
    await session.commit()
    return await _items(session, [(i + 1, sid, r.score, r.participants, r.factors) for i, (sid, r) in enumerate(scored)], subject)


async def _items(session: AsyncSession, rows: list[tuple], subject: str) -> list[TrendItem]:
    ids = [r[1] for r in rows]
    if not ids:
        return []
    out: list[TrendItem] = []
    if subject == "issue":
        issues = {i.post_id: i for i in (await session.execute(select(Issue).where(Issue.post_id.in_(ids)))).scalars()}
        ps = {p.id: p for p in (await session.execute(select(Post).where(Post.id.in_(ids)))).scalars()}
        labels = await posts._labels(session, {p.location_id for p in ps.values() if p.location_id})
        for rank, sid, sc, n, br in rows:
            i, p = issues.get(sid), ps.get(sid)
            if i is None or p is None:
                continue
            out.append(
                TrendItem(
                    rank=rank,
                    subject_type="issue",
                    score=sc,
                    participants=n,
                    breakdown=br,
                    post_id=sid,
                    issue=IssueBrief(title=i.title, category=i.category, status=i.status, status_changed_at=i.status_changed_at),
                    area=labels.get(p.location_id),
                )
            )
    elif subject == "campaign":
        camps = {c.id: c for c in (await session.execute(select(Campaign).where(Campaign.id.in_(ids)))).scalars()}
        tags = {
            h.id: h
            for h in (
                await session.execute(select(Hashtag).where(Hashtag.id.in_({c.hashtag_id for c in camps.values()})))
            ).scalars()
        }
        labels = await posts._labels(session, {c.location_id for c in camps.values()})
        for rank, sid, sc, n, br in rows:
            c = camps.get(sid)
            if c is not None:
                out.append(
                    TrendItem(
                        rank=rank,
                        subject_type="campaign",
                        score=sc,
                        participants=n,
                        breakdown=br,
                        campaign_id=sid,
                        title=c.title,
                        hashtag=tags[c.hashtag_id].display,
                        area=labels.get(c.location_id),
                    )
                )
    else:
        tags = {h.id: h for h in (await session.execute(select(Hashtag).where(Hashtag.id.in_(ids)))).scalars()}
        for rank, sid, sc, n, br in rows:
            if sid in tags:
                out.append(
                    TrendItem(
                        rank=rank, subject_type="hashtag", score=sc, participants=n, breakdown=br, hashtag=tags[sid].display
                    )
                )
    return out


async def read(
    session: AsyncSession, location_id: uuid.UUID, window_hours: int, subject: str, *, now: datetime | None = None
) -> TrendPage:
    """Latest snapshot; recomputed (once, under a lock) when older than the freshness limit."""
    now = now or datetime.now(UTC)
    _, loc = await _scope_id(session, location_id)
    fresh_after = now - timedelta(seconds=get_settings().trend_max_age_seconds)

    async def latest() -> datetime | None:
        return await session.scalar(
            select(TrendSnapshot.computed_at)
            .where(
                TrendSnapshot.location_id == location_id,
                TrendSnapshot.window_hours == window_hours,
                TrendSnapshot.subject_type == subject,
            )
            .order_by(TrendSnapshot.computed_at.desc())
            .limit(1)
        )

    at = await latest()
    if at is None or at < fresh_after:
        await session.execute(
            text("select pg_advisory_xact_lock(hashtext(:k))"), {"k": f"trend:{location_id}:{window_hours}:{subject}"}
        )
        at = await latest()  # someone else may have computed while we waited
        if at is None or at < fresh_after:
            await compute(session, location_id, window_hours, subject, now)
            at = now
        else:
            await session.rollback()  # release the lock
    rows = (
        (
            await session.execute(
                select(TrendSnapshot)
                .where(
                    TrendSnapshot.location_id == location_id,
                    TrendSnapshot.window_hours == window_hours,
                    TrendSnapshot.subject_type == subject,
                    TrendSnapshot.computed_at == at,
                    TrendSnapshot.rank > 0,
                )
                .order_by(TrendSnapshot.rank)
            )
        )
        .scalars()
        .all()
    )
    items = await _items(
        session, [(r.rank, r.subject_id, r.score, r.unique_participants, r.breakdown or {}) for r in rows], subject
    )
    return TrendPage(formula_version=formula.VERSION, window_hours=window_hours, scope=loc.name_en, computed_at=at, items=items)


async def compute_all(session: AsyncSession, now: datetime | None = None) -> int:
    """For the scheduled job: India, every state and every district that has posts, in both windows."""
    now = now or datetime.now(UTC)
    ids = (await session.execute(text("select id from locations where level = 'country'"))).scalars().all()
    ids += (await session.execute(text("select distinct state_id from posts where state_id is not null"))).scalars().all()
    ids += (await session.execute(text("select distinct district_id from posts where district_id is not null"))).scalars().all()
    n = 0
    for loc in ids:
        for w in formula.WINDOWS:
            for subject in ("issue", "hashtag", "campaign"):
                await compute(session, loc, w, subject, now)
                n += 1
    from app.modules.realtime import hub

    await hub.publish(hub.BROADCAST, "trending")  # open trending pages refetch
    return n


def methodology() -> Methodology:
    return Methodology(
        formula_version=formula.VERSION,
        windows_hours=list(formula.WINDOWS),
        min_participants=get_settings().trend_min_participants,
        summary="Issues and hashtags rise when many different people take part over time, from different places. Raw like totals are never used on their own.",
        factors=[
            {
                "name": "effective_participants",
                "text": "Distinct people who engaged. Each counts once. A comment or repost counts fully, a like alone counts half. Accounts under 3 days old count for nothing, and the weight grows to full at 14 days.",
            },
            {"name": "growth", "text": "This window against the one before it, kept between half and double."},
            {"name": "recency", "text": "Halves every 12 hours after the last genuine engagement."},
            {"name": "diversity", "text": "People from one area count half as much as people from three or more areas."},
            {"name": "evidence", "text": "A small bonus when a reviewer has marked an update on the issue as a verified fact."},
            {"name": "burst", "text": "Reduced when most engagement arrives inside a single five minute slot."},
            {"name": "cluster", "text": "Reduced when most participants are accounts under three days old."},
        ],
        constants={
            "like_only_weight": formula.LIKE_ONLY_WEIGHT,
            "full_age_days": formula.FULL_AGE_DAYS,
            "half_life_hours": formula.HALF_LIFE_HOURS,
            "evidence_bonus": formula.EVIDENCE_BONUS,
            "burst_share": formula.BURST_SHARE,
            "burst_factor": formula.BURST_FACTOR,
            "cluster_factor": formula.CLUSTER_FACTOR,
            "growth_min": formula.GROWTH_MIN,
            "growth_max": formula.GROWTH_MAX,
        },
        not_used=[
            "Total likes by themselves",
            "The author's own engagement",
            "Party, candidate or topic",
            "Any manual boost or paid promotion",
        ],
    )
