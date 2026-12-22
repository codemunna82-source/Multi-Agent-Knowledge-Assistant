# Trending formula, version `v1`

Published to users on the "How trending works" page, which renders `GET /api/v1/trending/methodology`. Every snapshot row stores
`formula_version` and the per-factor `breakdown`, and snapshots are append-only so any past ranking can be explained.

    score = effective_participants x growth x recency x diversity x evidence x burst x cluster

| Factor | Rule |
|---|---|
| effective_participants | Distinct people who liked, commented or reposted in the window (for hashtags: distinct authors). Each counts once. A comment or repost counts 1.0, a like alone 0.5. Accounts under 3 days old count 0; the weight grows linearly to 1.0 at 14 days. |
| growth | (this window + 1) / (previous window + 1), kept between 0.5 and 2. |
| recency | 0.5 ^ (hours since the last genuine engagement / 12). |
| diversity | People from one home area 0.5, two areas 0.75, three or more 1.0 (area = home block, else district). |
| evidence | x1.25 when a reviewer marked an update on the issue as a verified fact. |
| burst | x0.4 when more than 60% of all engagement landed in one 5 minute slot. |
| cluster | x0.5 when more than half the participants are accounts under 3 days old. |

An item is listed only with at least 5 distinct accounts older than 3 days and an effective count of at least 3.
Ties break by id. Windows: 24 hours and 7 days. Scopes: India, a state, a district, a block (any location).

Never used: total likes on their own, the author's own engagement, party, candidate or topic, any manual boost or paid promotion.
Closed and resolved issues, private posts and removed posts never trend.

## Limits we state plainly

The formula raises the cost of cheap manipulation (new accounts, one-person spam, one-minute bursts, single-area crowds). It cannot stop a
group that controls many aged phone numbers and spreads its activity out. The defence for that is phone verification, rate limits and
reviewer action on flagged items (phase 11). Constants are in `app/modules/trending/formula.py`; changing any of them means a new version
(`v2`), a changelog entry on the methodology page, and re-running the simulated-traffic tests in `tests/test_trending_formula.py`.

Computation: from the like, comment and repost rows themselves (so an undone like stops counting). `engagement_events` is an additional
append-only log of where each engagement happened, kept for audit and future analysis.
A scheduled job (`python -m scripts.compute_trends`, every 15 minutes) refreshes India, states and districts; the API also refreshes a scope
on demand when its snapshot is older than `CIVIC_TREND_MAX_AGE_SECONDS` (default 900).
