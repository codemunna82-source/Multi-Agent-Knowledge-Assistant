# Personal data, consent and erasure (DPDP Act 2023)

This is an engineering description of what the code does. It is **not legal advice**, and it has not been reviewed by
counsel. Before launch, a lawyer should review the privacy notice text (`CIVIC_NOTICE_VERSION`), the consent flow and the
retention choices below, and confirm the platform's status under the Act (for example whether it is a Significant Data
Fiduciary) and the IT Rules.

## What we hold

| Data | Where | Why | Who can see it |
|---|---|---|---|
| Phone number (E.164) | `users.phone_e164` | Sign-in by OTP | The user, and admins who manage accounts. Never on public profiles or in feeds. |
| Name, username, bio, avatar, home place | `user_profiles`, `media_assets` | Public identity | Public, except the home place, which is shown no finer than district. |
| Posts, comments, likes, reposts, bookmarks, follows | content tables | The service itself | Per post visibility (public / followers / private). |
| Issue reports and exact GPS point | `issues.gps` | Locating a problem | Exact point only if the reporter chose `gps_public`; otherwise it stays private to the reporter and is never shown. |
| Consents and notice version | `consents` | Proof of what the user agreed to | The user (export) and admins. |
| Connected social accounts | `connected_social_accounts` | Publishing to X after confirmation | Tokens are encrypted with `CIVIC_SOCIAL_TOKEN_KEY` and never exported or logged. |
| Reports, appeals, moderation decisions | moderation tables | Safety and accountability | Moderators within their scope; the affected user sees decisions about them. |
| Audit log | `audit_logs` | Who did what; append-only | Admins. |
| Engagement events, trend snapshots | `engagement_events`, `trend_snapshots` | Transparent trending | Aggregates only, and only above a minimum number of distinct people (`CIVIC_TREND_MIN_PARTICIPANTS`). |

## Rights

- **Access / portability.** `GET /api/v1/me/export` returns everything above that belongs to the user as one JSON file
  (account, profile, consents, posts including private and removed ones, exact issue points, engagement, moderation
  decisions about them, notifications, connected accounts without tokens, share history). Limited to 3 per day; each
  export is audit-logged. Web: Profile → Your data → Download.
- **Erasure.** `POST /api/v1/me/delete` with `{"confirm": "DELETE"}`, 3 per day. Web: Profile → Your data → Delete.
- **Correction.** Profile and post editing; corrections to public statements follow the published corrections flow.
- **On someone's behalf.** If a person cannot use the app, a support admin can download their data and a super admin can erase the account (Admin → People → Data request). A written reason (who asked, how they were identified, ticket number) is required and is stored in the audit log. Staff accounts and your own account cannot be erased this way.
- **Grievance.** Appeals against moderation decisions are open for 30 days and are reviewed by a different person.

## What erasure does

Immediately, in one transaction:

- Deletes sessions (refresh tokens), OTP challenges, likes, reposts, bookmarks, follows, campaign memberships,
  notifications and engagement events. Counters on other people's posts are corrected.
- Revokes and deletes stored social tokens, and cancels share jobs that were awaiting confirmation.
- Replaces the body of posts and comments with `[deleted]`, blanks issue titles, and removes issue GPS points, place
  text and embeddings.
- Deletes uploaded media files from storage and their database rows.
- Anonymises the profile (`deleted-…` username, "Deleted user") and clears phone, email and external ids, so the phone
  number can be used for a new account.

**What is kept, and why.** Moderation actions, consents and the audit log are kept, because they are the record of how the
platform treated content and people, and removing them would let a moderator's decision disappear. They refer to the
anonymised account, not to a phone number. Other people's replies to a deleted post remain (they are theirs). Backups
age out with the database retention window (14 days in the Terraform).

## Retention

| Item | Today | Decision needed before launch |
|---|---|---|
| Live content | Until the user deletes it | Confirm |
| OTP challenges, refresh tokens | Purged daily by `scripts.purge_expired`: OTPs one day after expiry, refresh tokens seven days after | Confirm |
| Audit log, moderation records | Kept indefinitely | Set a period with counsel |
| Database backups | 14 days (RDS) | Confirm |
| Application logs | 90 days (API, jobs), 30 days (web) in CloudWatch | Confirm. The only place a phone number and OTP are logged is the `console` SMS backend, which production refuses to start with. |

## Children

Sign-up does **not** ask for date of birth or age, and there is **no verifiable parental consent flow**. The Act requires
verifiable consent from a parent or guardian for anyone under 18. This must be decided and built (or the audience
restricted) before an India-wide launch.

## Not done

- A grievance officer contact and a published response time (a process and a page, not code).
- Notification to users and the Board in case of a breach (see `docs/runbook.md` for the technical steps only).
- Data-processor agreements with AWS and any SMS provider.
- Cross-border transfer review: the region is `ap-south-1` (Mumbai). Bedrock model choice and X publishing send some text outside it.
