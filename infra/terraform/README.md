# Infrastructure (Terraform)

AWS stack for Nagrik: ECS Fargate (API, web, jobs), RDS PostgreSQL, ElastiCache Redis, S3 + CloudFront, ALB + WAF,
Secrets Manager, CloudWatch alarms, EventBridge schedule. **Not applied and not validated**; see `docs/deployment.md`.

| File | Contents |
|---|---|
| `versions.tf`, `variables.tf` | Providers, S3 backend, inputs |
| `main.tf` | Secrets, security groups, RDS, Redis, media bucket + CloudFront, ECR, log groups |
| `ecs.tf` | IAM roles, task definitions, ALB, services, autoscaling, scheduled trending job |
| `waf_alarms.tf` | WAF rules (managed sets + per-IP rate), alarms and SNS topic |
