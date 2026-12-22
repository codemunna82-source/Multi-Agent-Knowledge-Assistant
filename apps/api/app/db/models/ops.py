import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_col, uuid_pk
from app.db.models._types import enum_type
from app.db.models.enums import (
    AppealStatus,
    ModerationActionType,
    NotificationType,
    PublishState,
    ReportReason,
    ReportStatus,
    SocialPlatform,
)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[NotificationType] = mapped_column(enum_type(NotificationType, "notification_type"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    target_type: Mapped[str | None] = mapped_column(String(30))
    target_id: Mapped[uuid.UUID | None] = mapped_column()
    payload: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_col()
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    type: Mapped[NotificationType] = mapped_column(enum_type(NotificationType, "preference_type"), primary_key=True)
    in_app: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    push: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        Index("ix_reports_status_created", "status", "created_at"),
        Index("ix_reports_target", "target_type", "target_id"),
        UniqueConstraint("reporter_id", "target_type", "target_id", name="uq_reports_reporter_target"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    target_type: Mapped[str] = mapped_column(String(30))  # post | comment | user | campaign
    target_id: Mapped[uuid.UUID] = mapped_column()
    reason: Mapped[ReportReason] = mapped_column(enum_type(ReportReason, "report_reason"))
    detail: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ReportStatus] = mapped_column(
        enum_type(ReportStatus, "report_status"), default=ReportStatus.open, server_default="open"
    )
    # Scope used to route to the right district/state moderator
    state_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    district_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    created_at: Mapped[datetime] = created_col()


class ModerationAction(Base):
    __tablename__ = "moderation_actions"
    __table_args__ = (Index("ix_moderation_actions_target", "target_type", "target_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    moderator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    report_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reports.id"))
    action: Mapped[ModerationActionType] = mapped_column(enum_type(ModerationActionType, "moderation_action_type"))
    target_type: Mapped[str] = mapped_column(String(30))
    target_id: Mapped[uuid.UUID] = mapped_column()
    reason_code: Mapped[str] = mapped_column(String(60))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_col()


class Appeal(Base):
    __tablename__ = "appeals"

    id: Mapped[uuid.UUID] = uuid_pk()
    moderation_action_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("moderation_actions.id"), unique=True)
    appellant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    statement: Mapped[str] = mapped_column(Text)
    status: Mapped[AppealStatus] = mapped_column(
        enum_type(AppealStatus, "appeal_status"), default=AppealStatus.open, server_default="open"
    )
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_col()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Correction(Base):
    """Right of reply / correction request, e.g. from a named official or the subject of an allegation."""

    __tablename__ = "corrections"

    id: Mapped[uuid.UUID] = uuid_pk()
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    statement: Mapped[str] = mapped_column(Text)
    evidence_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ReportStatus] = mapped_column(
        enum_type(ReportStatus, "correction_status"), default=ReportStatus.open, server_default="open"
    )
    shown_publicly: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = created_col()


class ConnectedSocialAccount(Base):
    __tablename__ = "connected_social_accounts"
    __table_args__ = (UniqueConstraint("user_id", "platform", "external_id", name="uq_social_user_platform_external"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    platform: Mapped[SocialPlatform] = mapped_column(enum_type(SocialPlatform, "social_platform"))
    external_id: Mapped[str] = mapped_column(String(100))
    handle: Mapped[str | None] = mapped_column(String(100))
    scopes: Mapped[list | None] = mapped_column(JSONB)
    # KMS-envelope-encrypted OAuth tokens. Never selected by default, never logged.
    token_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_col()
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SocialPublishJob(Base):
    __tablename__ = "social_publish_jobs"
    __table_args__ = (
        Index("ix_publish_jobs_state", "state", "created_at"),
        Index("ix_publish_jobs_user", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("connected_social_accounts.id"))
    post_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("posts.id"))
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("campaigns.id"))
    platform: Mapped[SocialPlatform] = mapped_column(enum_type(SocialPlatform, "publish_platform"))
    state: Mapped[PublishState] = mapped_column(
        enum_type(PublishState, "publish_state"), default=PublishState.draft, server_default="draft"
    )
    preview_text: Mapped[str] = mapped_column(Text)  # exactly what the user saw and approved
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # NULL => may never publish
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True)
    external_post_id: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = created_col()


class SocialPublishLog(Base):
    __tablename__ = "social_publish_logs"
    __table_args__ = (Index("ix_publish_logs_job", "job_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("social_publish_jobs.id", ondelete="CASCADE"))
    event: Mapped[str] = mapped_column(String(40))
    http_status: Mapped[int | None] = mapped_column()
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_col()


class EngagementEvent(Base):
    """Append-only input to the trending engine. Partitioning by month arrives in phase 7."""

    __tablename__ = "engagement_events"
    __table_args__ = (
        Index("ix_engagement_events_target_time", "target_post_id", "created_at"),
        Index("ix_engagement_events_district_time", "district_id", "created_at"),
        Index("ix_engagement_events_time", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    target_post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(20))  # like | comment | repost | evidence | join
    state_id: Mapped[uuid.UUID | None] = mapped_column()
    district_id: Mapped[uuid.UUID | None] = mapped_column()
    block_id: Mapped[uuid.UUID | None] = mapped_column()
    village_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = created_col()


class TrendSnapshot(Base):
    __tablename__ = "trend_snapshots"
    __table_args__ = (Index("ix_trend_snapshots_lookup", "location_id", "window_hours", "computed_at", "rank"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("locations.id"))
    window_hours: Mapped[int] = mapped_column()
    subject_type: Mapped[str] = mapped_column(String(20))  # issue | campaign | hashtag
    subject_id: Mapped[uuid.UUID] = mapped_column()
    rank: Mapped[int] = mapped_column()
    score: Mapped[float] = mapped_column()
    unique_participants: Mapped[int] = mapped_column()
    formula_version: Mapped[str] = mapped_column(String(20))
    breakdown: Mapped[dict | None] = mapped_column(JSONB)  # per-factor values, shown on the methodology UI
    computed_at: Mapped[datetime] = created_col()


class AuditLog(Base):
    """Append-only; a trigger in the initial migration rejects UPDATE and DELETE."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_actor_time", "actor_id", "created_at"),
        Index("ix_audit_logs_target", "target_type", "target_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[uuid.UUID | None] = mapped_column()
    ip: Mapped[str | None] = mapped_column(INET)
    meta: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_col()
