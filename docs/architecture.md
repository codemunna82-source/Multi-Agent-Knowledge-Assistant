# Architecture summary

Modular monolith (FastAPI) + workers on ECS Fargate, PostgreSQL with PostGIS and pgvector, Redis, S3 + CloudFront,
Bedrock (optional). Sign-in is first-party phone OTP (ADR 0006), so no Cognito. Next.js front end. Full plan, ER diagram and roadmap are in the shared architecture document.

Module boundaries (`apps/api/app/modules/*`): identity, geography, representatives, content, graph, trending, campaigns,
social, notifications, moderation, ai, admin. Modules call each other only through service functions or events.
