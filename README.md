# Nagrik: India civic engagement platform

Monorepo. Plan and architecture: see `docs/` and the architecture document shared with the team.

| Path | What |
| --- | --- |
| `apps/api` | FastAPI backend, SQLAlchemy models, Alembic migrations, tests |
| `apps/web` | Next.js (App Router) + TypeScript + Tailwind v4 front end |
| `infra` | Local Postgres image (PostGIS + pgvector); AWS Terraform (written, not applied) |
| `docs` | Architecture decision records and the trending-formula spec |

## Run it locally

```bash
make up                                   # Postgres (PostGIS + pgvector) and Redis
cd apps/api && pip install -r requirements-dev.txt
cp .env.example .env && alembic upgrade head
make api                                  # http://localhost:8000/api/docs
cd ../web && npm install && cp .env.example .env.local && npm run dev   # http://localhost:3000
```

## Checks (the same ones CI runs)

```bash
# API: needs an EMPTY database with PostGIS available
export CIVIC_TEST_DATABASE_URL=postgresql+asyncpg://civic:civic@localhost:5432/civic_test
cd apps/api && ruff check . && ruff format --check . && pytest -q
# Web
cd apps/web && npm run typecheck && npm run lint && npm test && npm run build
```

## Regenerating API types

After changing API routes or schemas: `cd apps/api && python -c "import json; from app.main import app; json.dump(app.openapi(), open('../web/openapi.json','w'), indent=1)"` then `cd ../web && npx openapi-typescript openapi.json -o src/lib/api-types.ts`. CI fails if these are stale.

## Loading India geography

`python -m scripts.lgd_import hierarchy PATH [--dry-run]` and `python -m scripts.lgd_import boundaries FILE.geojson --level district`.
Input format is documented in `app/modules/geography/importer.py`. Files under `tests/fixtures` are fake test data, never load them in production.

## Phase 1 status

Done: repo, CI, schema (39 tables) with migration `0001`, drift test, API skeleton (health, readiness, error envelope,
security headers, request ids), web shell (left nav, right rail, mobile bottom nav, light/dark/system themes), design tokens,
claim labels, docs.
Not yet (by design): authentication (phase 2), real data in any screen, trending, social integrations, AI.

## Phase 2 status

Done: phone OTP login, rotating refresh tokens with theft detection, role guard, profile and consent, geography API (states, children, detail,
search in English and Hindi, resolve by coordinates), idempotent hierarchy and boundary importer, location picker, login, onboarding and My Location pages.
Not yet: the real LGD data load (needs the government exports mapped to the CSV format), SMS through SNS with DLT registration, account deletion and export.

## Phase 3 status

Done: public profiles (area shown never finer than district, no phone), avatar upload, posts with hashtags (including Devanagari), @mentions and
language detection, Opinion / User allegation labels (users cannot self-award "Verified fact"), private posts, soft delete, an image pipeline
(magic-byte sniffing, EICAR check, re-encode that strips GPS/EXIF and polyglot payloads, size and decompression-bomb limits, only the sanitised copy is
served), keyset-paginated Home / Explore / Location feeds, composer, post cards that render text as text (never HTML), profile pages.
Not yet: likes, comments, reposts and follows (phase 6; "followers only" posts behave as private until then), video transcoding (phase 12),
S3 storage is written but only exercised in the phase 12 staging run. Local media needs `CIVIC_MEDIA_BACKEND=s3` in production (startup refuses otherwise).

## Phase 4 status

Done: report an issue (title, category, description, area, optional exact point and photos), similar-issue suggestions before filing (trigram match
in the same area), a status timeline, issue lists filtered by area, category and status, issue cards in every feed.
Rules enforced in code: reporters cannot self-award "Verified fact"; reporters cannot set "Acknowledged" or "In progress" (those say an authority
acted, so only reviewers can, and verified office holders from phase 5); closing is final for the reporter; the exact point is private unless the
reporter opts in (then rounded to about 100 m); updates are append-only at the database level; the responsible office stays empty until phase 5
routing rules exist, and is never guessed from distance or by AI.
Not yet: comments and "me too" (phase 6), submitting to an authority by email or portal, representative replies (phase 5), moderation queue (phase 11).

## Phase 5 status

Done: representatives directory (offices covering an area, by national / state / district / local level, current and past holders, official contact,
duties, and a source link on every row), search, a reviewer "verify" action that records who checked a record and when, published routing rules
(category + area to office or department), and automatic routing of new issues by the most specific rule. If two rules tie, or none exists, the issue is
left unrouted. A verified office holder whose account is linked to the current holder can post an "Official response" on issues routed to their office
(allowed statuses: Acknowledged, In progress, Resolved).
Data: **the platform ships no real representative data.** Load reviewed CSVs with `python -m scripts.reps_import FOLDER [--dry-run]`
(formats in `app/modules/representatives/importer.py`). Rows without an http(s) source URL are rejected, nothing is written if any row has an error,
and imported holders show "Not yet checked" until a reviewer verifies them. The test fixtures use `example.test` placeholders only.
Not yet: linking responder accounts to holders through an admin screen (phase 11; for now a database update by an admin), following offices (phase 6),
constituency boundary maps.

## Phase 6 status

Done: likes, reposts (public posts only), saved posts (private), comments with one level of replies, follows (people, places, offices, issues, hashtags),
a chronological Following feed, "followers only" posts that followers can now see, and in-app notifications (likes, comments, replies, mentions, follows,
reposts) with read state.
Integrity rules in code: counters are updated only when a row is really added or removed (double taps and races cannot drift them, tested with 8 parallel
likes and a counters-match-rows check); you cannot like, repost or follow yourself; repeating like/unlike/like sends one notification; hidden posts
(private, followers-only you don't follow, removed) look like 404 for every engagement action; nothing ranks by likes, and feeds stay chronological.
Not yet: quote reposts, reposts appearing in feeds, push or email notifications, a notification badge in the nav, reporting content (phase 11),
images on followers-only posts for followers (the image route fails closed until a follow check is added there).

## Phase 7 status

Done: trending for issues and hashtags in any area (India, state, district, block) over 24 hours or 7 days, formula `v1` published in
`docs/trending-formula.md` and at `/trending/how`, per-item factor breakdowns, append-only snapshots, a scheduled job
(`python -m scripts.compute_trends`) plus on-demand refresh, and an engagement log recording where each like, comment and repost happened.
Tested with simulated manipulation: 100 brand-new accounts, a one-minute burst of aged accounts, one person acting 40 times, a crowd from a single
area, and the author boosting their own issue. None outranks organic interest.
Stated limit: a group with many aged phone numbers spreading activity over time can still lift an item; moderator review of flagged items arrives in phase 11.
Not yet: campaigns as trending subjects (phase 8), moderator exclusion of an item, notifications when something you follow trends,
partitioning `engagement_events` by month (phase 12).

## Phase 8 status — Campaigns & hashtags

**Done**
- `/api/v1/campaigns`: create (3/day), list, by-tag, detail, edit, join/leave, campaign feed.
- A campaign belongs to one place and owns one hashtag (first come, first served; moderation arrives in phase 11).
- Optional links to issues and offices. Offices are *mentioned*, never endorsed; the UI says so.
- Campaigns trend as a third subject (`subject=campaign`) using the same published formula: distinct, established people, never likes.
- Web: `/campaigns`, `/campaigns/new`, `/campaigns/[id]` with join button and a composer prefilled with the hashtag.

**Neutrality rules**
- Lists are newest first. There is no popularity ordering.
- Concluded is final. Only the creator edits; only moderators remove (phase 11).

**Not done yet**
- Sharing to X / Instagram / Facebook (phase 9, always with explicit user confirmation).
- Moderator removal and hashtag disputes (phase 11).

**Checks:** API 190 passed; web 65 passed; typecheck, lint and `next build` clean.

## Phase 9 status — Sharing to X, Facebook and Instagram

**Rule: nothing is ever posted without a preview and an explicit confirmation.**

**Done**
- `POST /share/preview` builds the exact text and link and stores it as a job. Only things an anonymous visitor could read are shareable (private and followers-only posts give 422). Issue shares use the title and a public link; GPS is never included.
- `POST /share/jobs/{id}/confirm` posts only if the caller sends the SHA of the text they were shown. If the text changed, 409. The claim is atomic, so a double tap posts once. A failed share is not retried automatically.
- **X:** OAuth 2.0 with PKCE (single-use state in Redis). Tokens are Fernet-encrypted at rest, refreshed when expired and destroyed on disconnect. Needs `CIVIC_X_CLIENT_ID` / `CIVIC_X_CLIENT_SECRET`; without them X is manual too.
- **Facebook and Instagram:** their APIs do not let an app like this post for a person (Instagram has no link posting; Facebook profile posting is closed). We give a share link the person opens and presses Post on, or copy-text.
- Every step is logged in `social_publish_logs` (no tokens) and confirmations/connects/disconnects are in `audit_logs`.
- Web: Share button on public posts and campaigns, a preview panel, and a "Sharing" section on the profile page for connecting or disconnecting X.
- Production now also requires `CIVIC_SOCIAL_TOKEN_KEY` (32+ chars) and an https `CIVIC_PUBLIC_BASE_URL`.

**Not done**
- Publishing with images, scheduled posts, and Facebook Page posting (needs Meta app review).
- Live test against X's real API: tests use a mock transport.

**Checks:** API 202 passed; web 68 passed; typecheck, lint and `next build` clean.

## Phase 10 status — AI on AWS Bedrock

**Off by default.** Set `CIVIC_AI_BACKEND=bedrock` and `CIVIC_AI_MODEL_ID` (a Bedrock model or inference profile that supports the Converse API). Embeddings use Titan Text Embeddings V2 (1024 dims). The app works fully without AI; the web hides AI buttons when it is off.

**Features (`/api/v1/ai/*`, sign-in required, 30/hour and 150/day per person)**
- `issue-assist`: suggests category, a neutral title and up to 3 hashtags. The model's output is validated (unknown category becomes `other`, junk hashtags dropped). The "who usually handles this" line is **fixed text per category**, never model output, and always says it must be checked with the official directory. The AI never names an office or person.
- `translate` to 13 Indian languages; `summarize` a public post (English or Hindi).
- `area-summary`: neutral summary of the last 30 days of public issues in an area. The counts come from the database; the model only narrates titles. Needs at least 3 reports. Cached 1 hour.
- `similar-issues`: duplicate detection by meaning (pgvector cosine). Embeddings are created after an issue is filed (best effort) or by `python -m scripts.embed_issues`.
- `check-text`: advisory only. Rules catch phone, Aadhaar and email in text (works with AI off); the model may add spam, abuse, toxicity, hate or threat. It never blocks a post and never moderates anything. Criticism of officials is explicitly not abuse.

**Safety rules**
- Everything the model returns is labelled "AI" with a plain-language notice.
- User text is fenced as data and the model is told not to follow instructions inside it. Output is parsed as strict JSON and checked.
- Only public content is ever sent. Private posts return 404 and never reach the model. GPS and phone numbers are never sent.
- Model errors are logged by type only, never with user text.

**Not done**
- Toxicity/spam results are not stored or shown to moderators yet (phase 11).
- Auto-categorising on submit, and Bedrock Knowledge Bases.
- Not tested against real Bedrock: tests use a fake backend. Run the embedding backfill and one real call before launch.

**Checks:** API 213 passed; web 70 passed; typecheck, lint and `next build` clean.

## Phase 11 status — Admin dashboard & moderation

**Roles** (`UserRole`): content moderator (all India), district moderator and state admin (their own area only, set on the account), support admin (people list, no content), super admin. Role changes are super-admin only, never your own, and logged.

**People**
- Anyone signed in can report a post, comment, campaign or person (`POST /reports`, 20/day). You can only report what you can see; not your own; reporting twice is harmless; the reported person is never told who reported.
- **Reports never act by themselves.** Seven reports on a post change nothing until a moderator decides.
- Every moderator action sends the affected person a notice with the reason and the moderator's explanation (not the moderator's name) and appears at `/notices`.
- **Appeals** (`POST /appeals`, 30 days): only the affected person; one per decision; decided by a *different* moderator in scope; "reverse" restores the item and records a new action. Suspended people can still sign in, only to read notices and appeal.
- **Corrections / right of reply**: anyone except the author can ask for a correction on a visible post; moderators review it; if published it appears under the post. It never edits or removes the post and the requester's name is not shown.

**Moderators** (`/api/v1/admin/*`, web `/admin`)
- Queue is oldest first and scoped by role. Actions: hold, remove, restore, warn, dismiss, suspend. One decision settles all open reports on that item.
- Cannot act on your own content, on a staff account (unless super admin), or outside your area. Only state admin / super admin may suspend or reinstate accounts.
- Dashboard: users (super admin and support only), issues by state/district (scoped), open reports, appeals, corrections, held posts, trending campaigns, integration status, directory counts.
- People list masks phone numbers. Audit log (super admin only) hides IP addresses.
- `moderation_actions` is append-only at the database level (migration 0006); mistakes are corrected by a new action.

**Not done**
- Representative-directory and geography editing screens (they still use the importers and the phase 5 verify endpoint; the dashboard shows unverified counts).
- Moderator view of AI spam/toxicity flags, and reporting from the comment row (API supports `comment`; the button is on posts for now).
- Email/SMS notice for suspensions; a suspended person who has lost their phone has no way in.
- District/state appeal filtering loads up to 200 open appeals in memory (fine for a pilot).

**Checks:** API 226 passed; web 74 passed; typecheck, lint and `next build` clean.

## Phase 12 status — Hardening, privacy rights, deployment

**Added**
- **Your data** (DPDP): `GET /me/export` (full JSON download, 3/day) and `POST /me/delete` (typed confirmation, 3/day), with a panel on the profile page and a `/privacy` page. Erasure anonymises the account, removes personal content, media and social tokens, and keeps moderation and audit records. Details and gaps: `docs/dpdp.md`.
- **End-to-end story test** (`tests/test_journey.py`): report an issue → similar-issue hint → campaign → trending → report/hold/appeal → correction → share → export → erase.
- **Performance** (`docs/performance.md`, `scripts/perf_check.py`, `scripts/perf_seed.sql`): the following feed went from ~130 ms to ~10 ms and similar-issue search from ~260 ms to ~95 ms on 200k posts. Migration `0007` adds `ix_posts_location_created`.
- **Security**: Starlette and Pillow advisories fixed by upgrading FastAPI (0.168) and Pillow (13); web security headers and CSP; `docs/security-checklist.md` lists what is done and what is open.
- **Deployment**: `apps/web/Dockerfile` (standalone Next.js), `infra/terraform` (ECS Fargate, RDS, Redis, S3 + CloudFront, ALB + WAF, Secrets Manager, alarms, scheduled trending job), CI image builds and audits, manual `deploy.yml`, `scripts/make_admin.py` for the first admin. Docs: `docs/deployment.md`, `docs/runbook.md`.

**Not done / not verified**
- **AWS was never touched.** The Terraform parses but has not been through `terraform validate` or `plan`; the Docker images were not built (the web production build and headers were checked locally); `deploy.yml` has never run.
- Real Bedrock, X, S3, CloudFront and SNS were never called; tests use fakes.
- No browser (Playwright) tests and no load test; the journey test is API-level and perf numbers are single requests on a laptop-class VM.
- No WebSockets: notifications and trending are polled.
- No verifiable parental consent for under-18s, no grievance-officer page, no purge job for expired OTP/token rows, no admin tool to run an export/erase for someone else (`docs/dpdp.md`).
- Open from earlier phases: directory and geography editing screens, moderator view of AI flags, a report button on comments, email/SMS notices for suspensions, upload malware scanning, video transcoding.
- One Pillow advisory had no fixed version at audit time; one npm advisory (bundled PostCSS in Next 15) needs a Next 16 upgrade. Both are in `docs/security-checklist.md`.

**Checks:** API 232 passed; web 75 passed; `ruff`, `tsc`, `eslint` and `next build` clean; OpenAPI types and migrations in step.

## Phase 13 status — Closing the gaps

Everything the Phase 12 "not done" list named, except as noted under **Still not done**.

**Built and tested**
- **Live updates (WebSockets).** `/api/v1/ws` with a one-time 30-second ticket (the access token never goes in a URL), Redis pub/sub between API servers, a per-person limit of 5 sockets. New notifications (from any code path, via a database commit hook) and trending refreshes arrive as tiny pointers; the browser then refetches through the normal permission-checked API. A notification badge shows in both navs; if the socket is down it polls once a minute.
- **Directory and place editing** (`/admin/directory`, `/api/v1/admin/directory/*`). Reviewers add and edit offices and people (source page required; editing a verified record clears the verification), end terms (people move to past holders), delete rows entered by mistake, add departments and routing rules. A super admin renames or switches off places (not move or create them: that stays with the importer). Every change is audit-logged with before/after values.
- **Report button on comments** and **automatic suggestions in the moderator queue** (`GET /admin/reports/{id}/ai-flags`): rule hints always, AI hints when enabled. Computed on request, never stored, never act, not shown to the author.
- **SMS when an account is suspended or reinstated** (no reason in the text; a failed SMS never blocks the decision).
- **Admin export / erase for someone who cannot use the app** (Admin → People → Data request): support admin exports, super admin erases; a reason is required and audit-logged; staff and your own account are protected.
- **Videos are re-encoded with ffmpeg** (H.264 + AAC MP4, 720p, 60 s, metadata dropped, faststart); corrupt or too-long files are rejected. **Upload malware scanning** through a ClamAV `clamd` client that fails closed.
- **Purge job** (`scripts.purge_expired`, daily via EventBridge) for expired OTP and refresh-token rows.
- **Browser end-to-end test** (Playwright, `apps/web/e2e`, `npm run e2e`): real Chrome, real API and database, signs up with an OTP, posts, finds the post, downloads data, erases the account. Runs in CI.
- **Next.js 16** (npm audit now reports 0 vulnerabilities) with the new ESLint flat config.
- **Facebook Pages and Instagram publishing** through the Meta Graph API: connect, choose a Page, preview → confirm → publish. Facebook posts text and link to a Page; Instagram publishes a photo (two-step container flow) and falls back to manual copy for posts without a photo. Needs a Meta app that has passed app review.

**Checks:** API 250 passed; web 79 passed; Playwright 1 passed; `ruff`, `tsc`, `eslint` and `next build` clean; OpenAPI types in step.

**Still not done / not verified**
- **Email notices.** Accounts do not collect an email address, so notices go by SMS only.
- **ClamAV is not deployed by the Terraform** (a client and a docker-compose service exist). The Pillow advisory CVE-2026-137940 still has no fixed version.
- **Meta publishing, live ClamAV, SNS, Bedrock, X, S3 and CloudFront were never called for real.** Meta, ClamAV and X are tested against fakes of their wire protocols. Meta also needs app review before it works for anyone but the app's testers.
- **AWS was never touched** (Terraform unvalidated, images not built in CI here, deploy workflow never run).
- Video encoding runs inside the upload request (fine for 60-second clips; move to a queue under load). No load test of WebSockets or uploads.
- The Playwright suite has one journey; moderator and admin screens are covered by component tests only.
- Representatives/geography *bulk* import is still the importer scripts; the screens edit single records. Moving a place in the hierarchy is deliberately not offered.
- The legal items in `docs/dpdp.md` (parental consent, grievance officer, retention periods) are unchanged.
