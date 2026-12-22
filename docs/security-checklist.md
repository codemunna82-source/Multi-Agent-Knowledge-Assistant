# Security checklist

"Done" means it exists in the code and has a test or a check. "Open" means someone must still do it.

## Application (done)

- [x] Phone OTP: only an HMAC of the code is stored, 5 attempts, short expiry; same response for unknown numbers.
- [x] Short-lived access JWT (15 min) + rotating refresh token in an HttpOnly, Secure, SameSite cookie scoped to
      `/api/v1/auth`; reuse is rejected. State-changing cookie requests need the `X-Requested-With: civic-web` header (CSRF).
- [x] Roles and scopes enforced on the server for every admin and moderation route; a moderator only sees reports in their area.
- [x] Rate limits on sign-in, posting, reporting, exports and deletion. They **fail closed** if Redis is down.
- [x] Production refuses to start with weak config (JWT secret, console SMS, local media, short token key, http base URL).
- [x] Uploads: type sniffed, size capped, images re-encoded with Pillow, videos re-encoded with ffmpeg (metadata dropped, 60 s and 720p limits), optional ClamAV scan; served from a separate CDN origin.
- [x] Private data: phone never in public responses, exact issue points only when the reporter allows, private/removed
      posts invisible to others.
- [x] Social tokens encrypted at rest (Fernet); nothing is posted to X without a preview, a confirmation of the same
      preview hash, and a signed-in user.
- [x] Audit log and moderation actions are append-only (database triggers).
- [x] Live updates over WebSocket use a one-time 30-second ticket, so the access token is never in a URL; events carry no content.
- [x] Container runs as a non-root user; web sends CSP, `X-Frame-Options`, `nosniff`, HSTS, Referrer-Policy.
- [x] Export and erasure of a user's data (`docs/dpdp.md`).
- [x] Terraform: private RDS/Redis, TLS enforced, encrypted storage, S3 public access blocked (CloudFront only), secrets in
      Secrets Manager, task roles limited to the media bucket, SNS and optional Bedrock, WAF managed rules + rate cap.

## Dependency audit (run this session)

| Package set | Result |
|---|---|
| Python (`pip-audit`) | Starlette and Pillow advisories fixed by upgrading to `fastapi 0.168` and `pillow 13`. **One Pillow advisory (CVE-2026-137940) still lists no fixed version**: re-check at release. |
| npm production (`npm audit --omit=dev`) | **0 vulnerabilities** after upgrading to Next.js 16.5 (this cleared the bundled PostCSS advisory). |

## Open before launch

- [ ] Independent penetration test, including the OTP flow, refresh-token rotation, the share flow and the admin screens.
- [ ] `terraform plan/apply` on a real account; confirm no resource is public that should not be (S3, RDS, Redis).
- [ ] CSP uses `'unsafe-inline'` for scripts and styles (Next.js inline bootstrap). Move to nonces if the threat model needs it.
- [ ] Malware scanning needs a ClamAV (`clamd`) service you run and point `CIVIC_CLAMAV_HOST` at; it is off until then and only a test signature is caught. The client fails closed (uploads are rejected if the scanner is down).
- [ ] Rotate-on-schedule for the JWT secret and DB password; Secrets Manager rotation is not configured.
- [ ] SMS pumping / OTP abuse: set an SNS spend limit and alarm; consider per-country allow-listing (India only).
- [ ] WAF rule tuning after real traffic (the per-IP cap of 2,000 per 5 minutes is a guess; shared mobile networks share IPs).
- [ ] CloudTrail and GuardDuty enabled on the account (not in this Terraform).
- [ ] Backups restore test; incident contact list.
- [ ] Review of what Bedrock and X receive (post text only; no phone numbers or exact points are sent, but verify with a log of one real call).
