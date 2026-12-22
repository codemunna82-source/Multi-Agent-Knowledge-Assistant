# Runbook

Commands run as one-off ECS tasks with `scripts/ecs-run.sh <prefix> <image> <command…>` (same image as the API).

## First admin

There is no sign-up path to a staff role on purpose. After the person has signed in once with their phone:

```
python -m scripts.make_admin +91XXXXXXXXXX      # makes them super_admin and writes an audit_logs row
```

Moderators and scoped roles are granted from `/admin/users` by an admin; every grant is audit-logged.

## Common problems

| Symptom | Check | Action |
|---|---|---|
| OTPs not arriving | SNS delivery logs, SMS spend limit, sandbox/DLT status | Fix in SNS; the API returns the same response either way |
| Many 429s | `Retry-After`, CloudWatch for one IP/phone | Limits fail **closed** when Redis is down; check ElastiCache first |
| Everything 503, `/ready` failing | RDS and Redis reachable from the app security group | The API refuses traffic when either is down |
| Trending looks stale | Last run of the `compute_trends` task in CloudWatch `/nagrik/<env>/jobs` | Re-run the task; the API also recomputes a stale scope on request |
| Slow feed or search | `docs/performance.md`; RDS Performance Insights top SQL | Check the migration `0007` index exists |
| A release is bad | ECS circuit breaker normally rolls back | Re-apply Terraform with the previous image tags. Do not downgrade the database; migrations are forward-only in practice |

## Moderation operations

- Reports never act on their own. A moderator holds, removes, restores, warns, dismisses or suspends; the user can
  appeal within 30 days and a *different* reviewer decides.
- Every action is written to the append-only `moderation_actions` and `audit_logs` (database triggers block edits).
- Suspended users can still sign in to read their notices and appeal; they cannot post. They also get an SMS (no reason in it) when suspended or reinstated; a failed SMS never blocks the decision.
- The report screen has *Show automatic suggestions*: rule and (if enabled) AI hints about the reported text. They are computed on request, never stored, never act on their own, and are not shown to the author.

## Data requests

Users export and delete from the app. If someone cannot use it, a support admin opens Admin → People → *Data request*, writes
who asked and how they were identified, and downloads the data; a super admin can erase the account (type `ERASE`). Both are
audit-logged with the reason (`privacy.export_by_admin`, `privacy.erase_by_admin`). Staff accounts must be demoted first.

## Scheduled jobs

| Job | When | What if it fails |
|---|---|---|
| `scripts.compute_trends` | every 15 minutes | Trending goes stale; the API recomputes a stale scope on request |
| `scripts.purge_expired` | daily 03:00 IST | Old OTP and token rows pile up (harmless); re-run |

## Uploads

Images and videos are re-encoded before anyone can see them. A video that is corrupt, over 60 seconds or not decodable is
rejected. If ClamAV is configured and unreachable, uploads are rejected with `scan_unavailable` until it is back.

## Incidents involving personal data

Technical steps only; the legal duty to notify the Data Protection Board and affected people needs counsel.
1. Contain: rotate `jwt_secret` (signs everyone out), social-token key (see below), database password; block via WAF.
2. Scope: CloudWatch logs, `audit_logs`, RDS logs, CloudTrail.
3. Rotating `social_token_key` makes stored X tokens unreadable; users reconnect. Revoke at X if tokens leaked.
4. Record the timeline as you go.

## Backups

RDS automated backups, 14 days, Multi-AZ in prod. S3 media is versioned (30 days of old versions). Restore is untested.
