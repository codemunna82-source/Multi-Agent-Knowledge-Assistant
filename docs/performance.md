# Performance

Measured with `apps/api/scripts/perf_check.py`: the API is called in-process (ASGI, no network) against a seeded
database on a laptop-class VM with Postgres 16 on the same machine. Each case runs 20 times after one warm-up call.
**These are relative numbers for finding slow queries, not a capacity plan.** Real latency adds network, TLS and the
RDS/Redis hops, and production hardware will differ.

Seed: 20,000 users, 200,000 posts, 40,000 issues, about 100,000 likes and engagement events, 6,641 locations
(30 states × 20 districts × 10 blocks). Synthetic data: posts are spread evenly, which is kinder than real life
(a few huge cities and many quiet blocks).

## Results (p50 / p95, ms)

| Case | Before | After |
|---|---|---|
| Explore feed | 15 / 17 | 8 / 10 |
| State / district / block feed | 17 / 19 · 26 / 30 · 37 / 43 | 10 / 10 · 18 / 24 · 19 / 23 |
| Home feed | 23 / 26 | 13 / 14 |
| **Following feed** | **127 / 153** | **10 / 11** |
| Issues by category / in a district | 14 / 16 · 19 / 33 | 10 / 11 · 11 / 30 |
| **Similar-issue search** | **260 / 376** | **94 / 112** (see note) |
| Trending (state 24h, India 7d), snapshot read | 4 / 4 · 4 / 5 | 3 / 3 · 3 / 6 |
| Campaigns list, place search | 4 / 5 · 6 / 10 | 2 / 3 · 6 / 7 |

Before/after for the unchanged rows differs only by noise between runs.

## What changed

1. **Following feed.** One `OR` across "people, places, hashtags, issues I follow" made Postgres walk the whole
   `created_at` index and filter (1.5 s in `EXPLAIN ANALYZE` when the user followed no places). Now the user's follows
   are read first (capped at 2,000), kinds with no follows are skipped, places are matched on the denormalised
   state/district/block/village columns, and the newest page of each kind is merged. Index
   `ix_posts_location_created` (migration `0007`) backs the fallback path for other place levels.
2. **Similar issues.** `similarity(title, x) > 0.25` cannot use the trigram index. The `%` operator can; the threshold is
   set per transaction (`pg_trgm.similarity_threshold`).
   *Note:* the first seed gave every issue nearly the same title ("Synthetic issue N about…"), so almost every row matched
   (260 ms). After giving titles realistic variety the same query takes 94 ms with the index. In real data the cost
   grows with the number of rows that share words with the query inside the chosen area, so widely scoped searches
   (a whole state) will stay the slowest read. If that matters, require a district or smaller scope.

## Background work

`scripts/compute_trends` recomputed 2,988 snapshots (India, every state and district, both windows) in **99 s** on the
seed data, about 33 ms each. It runs every 15 minutes from EventBridge, so there is wide headroom at this size. The API
can also recompute one scope on demand when its snapshot is stale.

## Not measured

- Writes (posting, liking) under load, WebSocket/real-time (not built; clients poll).
- Concurrent load. No load test was run; the numbers are single-request timings.
- RDS, ElastiCache and CloudFront behaviour: nothing was run on AWS.
- Image processing time for uploads.

## Re-running

```bash
createdb civic_perf   # seed it as in perf_check.py's header comment, then:
CIVIC_DATABASE_URL=postgresql+asyncpg://…/civic_perf python -m scripts.perf_check
```
