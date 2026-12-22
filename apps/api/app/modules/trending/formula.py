"""The trending formula, version v1. Pure functions: no database, no clock, so the rules can be tested with simulated traffic.

    score = effective_participants x growth x recency x diversity x evidence x burst x cluster

Everything is about DISTINCT PEOPLE, never raw like counts:
  effective_participants  each distinct person counts once. A person who commented or reposted counts 1.0, a like alone 0.5.
                          Accounts under 3 days old count for nothing; from there the weight grows to full at 14 days.
  growth                  (this window + 1) / (previous window + 1), kept between 0.5 and 2.
  recency                 halves every 12 hours since the last genuine engagement.
  diversity               people from one home area: 0.5, two areas: 0.75, three or more: 1.0.
  evidence                1.25 when a reviewer has marked an update on the issue as a verified fact.
  burst                   0.4 when more than 60% of all engagement landed inside one 5 minute slot.
  cluster                 0.5 when more than half of the participants are accounts younger than 3 days.
An item appears only with at least MIN_PARTICIPANTS distinct accounts older than 3 days and an effective count of at least 60% of that.
The formula raises the cost of manipulation; it cannot stop a determined group that owns many aged phone numbers. That defence is
phone verification, rate limits and moderator review of flagged items (phase 11).
Nothing here knows about parties, candidates or topics, and nobody can add a manual boost.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

VERSION = "v1"
WINDOWS = (24, 168)  # hours
MIN_PARTICIPANTS = 5
FULL_AGE_DAYS = 14.0
NEW_ACCOUNT_DAYS = 3.0
LIKE_ONLY_WEIGHT = 0.5
GROWTH_MIN, GROWTH_MAX = 0.5, 2.0
HALF_LIFE_HOURS = 12.0
EVIDENCE_BONUS = 1.25
BURST_SLOT_MINUTES = 5
BURST_SHARE = 0.6
BURST_FACTOR = 0.4
CLUSTER_SHARE = 0.5
CLUSTER_FACTOR = 0.5
MIN_EFFECTIVE_SHARE = 0.6


@dataclass(frozen=True)
class Touch:
    user_id: str
    at: datetime
    effort: bool  # a comment, a repost or writing a post; False for a bare like
    age_days: float  # account age when the touch is evaluated
    area: str | None  # the person's home block or district


@dataclass(frozen=True)
class Result:
    eligible: bool
    score: float
    participants: int
    factors: dict[str, float]


def _age_factor(age_days: float) -> float:
    if age_days < NEW_ACCOUNT_DAYS:
        return 0.0
    return min(1.0, age_days / FULL_AGE_DAYS)


def _effective(touches: list[Touch]) -> tuple[float, dict[str, Touch]]:
    """One entry per person: their best weight, using their youngest age reading is irrelevant (same account)."""
    best: dict[str, float] = {}
    rep: dict[str, Touch] = {}
    for t in touches:
        w = (1.0 if t.effort else LIKE_ONLY_WEIGHT) * _age_factor(t.age_days)
        if w > best.get(t.user_id, 0.0):
            best[t.user_id] = w
        rep.setdefault(t.user_id, t)
    return sum(best.values()), rep


def score(
    touches: list[Touch], *, now: datetime, window_hours: int, evidence: bool = False, min_participants: int = MIN_PARTICIPANTS
) -> Result:
    start = now - timedelta(hours=window_hours)
    prev_start = start - timedelta(hours=window_hours)
    cur = [t for t in touches if start <= t.at <= now]
    prev = [t for t in touches if prev_start <= t.at < start]
    eff, people = _effective(cur)
    prev_eff, _ = _effective(prev)
    n = len(people)
    empty = {
        "effective_participants": 0.0,
        "growth": 1.0,
        "recency": 0.0,
        "diversity": 0.0,
        "evidence": 1.0,
        "burst": 1.0,
        "cluster": 1.0,
    }
    if n == 0:
        return Result(False, 0.0, 0, empty)

    growth = max(GROWTH_MIN, min(GROWTH_MAX, (eff + 1.0) / (prev_eff + 1.0)))
    last = max(t.at for t in cur)
    recency = 0.5 ** (max(0.0, (now - last).total_seconds() / 3600.0) / HALF_LIFE_HOURS)
    areas = {p.area for p in people.values() if p.area}
    diversity = 0.5 + 0.5 * min(1.0, max(0, len(areas) - 1) / 2.0) if areas else 0.5

    slot = BURST_SLOT_MINUTES * 60
    slots: dict[int, int] = defaultdict(int)
    for t in cur:
        slots[int(t.at.timestamp() // slot)] += 1
    burst = BURST_FACTOR if n >= min_participants and max(slots.values()) / len(cur) > BURST_SHARE else 1.0
    fresh = sum(1 for p in people.values() if p.age_days < NEW_ACCOUNT_DAYS)
    cluster = CLUSTER_FACTOR if n >= min_participants and fresh / n > CLUSTER_SHARE else 1.0
    bonus = EVIDENCE_BONUS if evidence else 1.0

    total = eff * growth * recency * diversity * bonus * burst * cluster
    factors = {
        "effective_participants": round(eff, 3),
        "growth": round(growth, 3),
        "recency": round(recency, 3),
        "diversity": round(diversity, 3),
        "evidence": bonus,
        "burst": burst,
        "cluster": cluster,
    }
    established = n - fresh
    eligible = established >= min_participants and eff >= MIN_EFFECTIVE_SHARE * min_participants
    return Result(eligible, round(total, 3), n, factors)
