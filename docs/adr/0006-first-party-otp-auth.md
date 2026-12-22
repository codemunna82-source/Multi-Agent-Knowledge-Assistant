# ADR 0006: First-party phone OTP and JWT now, behind an interface; Cognito stays an option
Status: accepted (changes the earlier plan, which named Cognito).
Why: OTP login needs an SMS route that works for Indian numbers (DLT sender and template registration) whichever identity service sits above it. Building the
flow in the app makes it fully testable in CI without AWS, and keeps the data model (users, consents, audit) in our database.
How: `SmsSender` is an interface (console for local, SNS for production). Access tokens are 15-minute HS256 JWTs held in memory by the browser. Refresh tokens are
random, stored only as HMAC hashes, rotate on every use, live in an HttpOnly SameSite=Strict cookie scoped to `/api/v1/auth`, and replaying a rotated token revokes
the whole family. Cookie-authenticated POSTs also need a custom header (CSRF). OTP codes are HMAC-hashed, expire in 5 minutes, allow 5 attempts, and are rate limited
per phone and per IP in Redis (fail closed). Requests for unknown numbers look identical to known ones.
Consequence: the app refuses to start outside local/test with a default secret, console SMS or insecure cookies. Moving to Cognito later means replacing the
verify step and token issuing, not the user, consent or audit tables. Revisit before launch with the security review.
