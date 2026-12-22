# Deploying to AWS

> **Status: written, not applied.** The Terraform in `infra/terraform` was syntax-parsed but never run through
> `terraform validate`/`plan`/`apply` (no Terraform binary or AWS account was available while building). Expect to fix
> small things on the first `plan`. Docker images have **not** been built in CI yet either; the web build, standalone
> output and response headers were checked locally.

## Shape

```
Route 53 ─▶ ALB (TLS, WAF) ─┬─ api.<domain> ─▶ ECS Fargate: FastAPI (2+ tasks, autoscaled on CPU)
                            └─ <domain>     ─▶ ECS Fargate: Next.js (standalone)
ECS ─▶ RDS PostgreSQL 16 (Multi-AZ, PostGIS + pgvector + ltree + pg_trgm, TLS only)
    ─▶ ElastiCache Redis (TLS) ─ rate limits, OTP, trending snapshots
    ─▶ S3 media bucket (private) ◀─ CloudFront (origin access control) ─▶ browsers
    ─▶ SNS (OTP SMS) · Bedrock (optional) · X API (optional, after user confirms)
EventBridge (every 15 min) ─▶ ECS task `python -m scripts.compute_trends`
Secrets Manager: database URL, JWT secret, social-token key · CloudWatch logs + alarms → SNS email
```

Sign-in is first-party (phone OTP + JWT, ADR 0006), so there is no Cognito. API Gateway and Lambda are not used: the
API is a long-running ASGI app, and ALB + Fargate is simpler for it.

## One-time setup

1. Create a state bucket and lock table; fill the backend via `-backend-config` flags (see `deploy.yml`).
2. Have a VPC with two public and two private subnets (private ones need NAT or VPC endpoints for ECR, S3,
   Secrets Manager, CloudWatch, SNS, Bedrock).
3. Request one ACM certificate in the region that covers both the API and web domains.
4. Copy `infra/terraform/terraform.tfvars.example`, fill it in. `terraform init … && terraform plan`.
5. Because image tags are immutable and the services need an image, apply in two steps: first
   `terraform apply -target=aws_ecr_repository.api -target=aws_ecr_repository.web`, push the first images, then apply
   everything.
6. Run migrations (below), then create the first admin (see `docs/runbook.md`) and import geography and
   representatives (`scripts/lgd_import.py`, `scripts/reps_import.py`) as one-off tasks.
7. Point DNS at `alb_dns_name`.
8. SNS SMS: move the account out of the SMS sandbox, register the sender/DLT details India requires, and set a monthly
   spend limit. Without this OTP sign-in will not work in production.

## Each release

`deploy.yml` (manual, OIDC to an IAM role you create) builds both images, pushes them, runs
`alembic upgrade head` as a one-off ECS task (`scripts/ecs-run.sh`), and applies Terraform with the new tags. The ECS
deployment circuit breaker rolls back a release whose tasks fail health checks.

Migrations run **before** the new code, so they must stay backwards compatible with the previous release (add, don't
rename or drop, in the same release).

The web image bakes `NEXT_PUBLIC_API_URL` at build time; build it with the public API origin.

## Configuration

Production refuses to start (`Settings.validate_for_runtime`) with a weak JWT secret, console SMS, local media, a
short social-token key, a non-https `CIVIC_PUBLIC_BASE_URL`, or insecure cookies. Terraform sets all of these.
X sharing needs `CIVIC_X_CLIENT_ID` / `CIVIC_X_CLIENT_SECRET`, which are not in the Terraform: add two secrets and map
them in `local.api_secrets` when the X app is approved. Leave them out to keep sharing to manual links.
AI stays off unless `bedrock_model_id` is set; the model must be enabled for the account in Bedrock first.

## Optional pieces

- **Malware scanning:** run ClamAV (`clamav/clamav`, port 3310) somewhere the app subnets can reach and set `clamav_host`. Not in the Terraform.
- **Video:** the API image installs ffmpeg and the Terraform sets `CIVIC_VIDEO_BACKEND=ffmpeg`. Re-encoding a minute of video takes several seconds of CPU inside the upload request; if uploads become heavy, move it to a queue.
- **Live updates:** WebSockets (`/api/v1/ws`) work through the ALB without changes. They use Redis pub/sub, so any API task can serve any socket.
- **Facebook Pages and Instagram:** set `CIVIC_META_APP_ID`, `CIVIC_META_APP_SECRET`, `CIVIC_META_REDIRECT_URI` (`https://<api>/api/v1/share/callback/meta`) from a Meta app that has passed app review for `pages_manage_posts`, `instagram_content_publish` and the other scopes in `providers.META_SCOPES`. Without them both stay manual links.

## Cost notes

The defaults (Multi-AZ `db.t4g.medium`, two Fargate tasks each for API and web, NAT, ALB, WAF, ElastiCache with a
replica) are a real production footprint, not a cheap one. Use `env = "staging"` (single-AZ, one cache node, no deletion
protection) for a pilot. No cost estimate was made.

## Launch checklist

- [ ] `terraform plan` reviewed by a second person; state bucket versioned
- [ ] Migrations applied; geography and representative data imported; first admin created
- [ ] SNS sandbox exit and India SMS sender registration done; test OTP received on two carriers
- [ ] Alarm email confirmed (SNS subscription), one alarm fired deliberately
- [ ] Restore test: restore an RDS snapshot to a new instance and run the app against it
- [ ] `docs/security-checklist.md` completed
- [ ] Privacy notice and grievance contact published; counsel has read `docs/dpdp.md`
- [ ] Parental-consent question for under-18s decided
- [ ] Load test on staging at the expected opening traffic (none has been run)
- [ ] Moderators trained on `docs/runbook.md`; the political-neutrality rules in the brief are in their guidelines
