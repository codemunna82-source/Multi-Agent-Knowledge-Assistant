import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.db.models.enums import AppealStatus, ReportReason, ReportStatus, UserRole

TargetType = Literal["post", "comment", "user", "campaign"]
Action = Literal["dismiss", "hold", "remove", "restore", "warn", "suspend_user"]
REASON_CODES = {r.value for r in ReportReason}


class ReportIn(BaseModel):
    target_type: TargetType
    target_id: uuid.UUID
    reason: ReportReason
    detail: str | None = Field(default=None, max_length=1000)


class ReportOut(BaseModel):
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    reason: ReportReason
    status: ReportStatus
    created_at: datetime


class QueueItem(BaseModel):
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    reason: ReportReason
    detail: str | None
    status: ReportStatus
    created_at: datetime
    preview: str
    target_state: str  # visible | held | removed | suspended | active ...
    people_reporting: int  # distinct reporters of this target. Information only: it never acts by itself
    reporter_hidden: Literal[True] = True


class QueuePage(BaseModel):
    items: list[QueueItem]


class ActionIn(BaseModel):
    action: Action
    reason_code: str = Field(default="other", max_length=60)
    note: str | None = Field(default=None, max_length=1000)  # shown to the affected person

    @field_validator("reason_code")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in REASON_CODES:
            raise ValueError("Unknown reason")
        return v


class ActionOut(BaseModel):
    id: uuid.UUID
    action: str
    target_type: str
    target_id: uuid.UUID
    reason_code: str
    note: str | None
    created_at: datetime
    appeal_status: AppealStatus | None = None
    appealable: bool = False


class NoticePage(BaseModel):
    items: list[ActionOut]


class AppealIn(BaseModel):
    moderation_action_id: uuid.UUID
    statement: str = Field(min_length=20, max_length=2000)


class AppealOut(BaseModel):
    id: uuid.UUID
    moderation_action_id: uuid.UUID
    status: AppealStatus
    statement: str
    created_at: datetime
    decided_at: datetime | None = None


class AppealItem(AppealOut):
    action: str
    target_type: str
    target_id: uuid.UUID
    reason_code: str
    preview: str


class AppealPage(BaseModel):
    items: list[AppealItem]


class AppealDecision(BaseModel):
    decision: Literal["upheld", "overturned"]
    note: str | None = Field(default=None, max_length=1000)


class CorrectionIn(BaseModel):
    statement: str = Field(min_length=20, max_length=2000)
    evidence_url: str | None = Field(default=None, max_length=500)

    @field_validator("evidence_url")
    @classmethod
    def _http(cls, v: str | None) -> str | None:
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("Use a web link that starts with http:// or https://")
        return v


class CorrectionPublic(BaseModel):
    id: uuid.UUID
    statement: str
    evidence_url: str | None
    created_at: datetime
    note: str = "A correction or reply that moderators reviewed and published. It does not change the original post."


class CorrectionItem(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    statement: str
    evidence_url: str | None
    status: ReportStatus
    preview: str
    created_at: datetime


class CorrectionPage(BaseModel):
    items: list[CorrectionItem]


class CorrectionDecision(BaseModel):
    accept: bool


class Stats(BaseModel):
    scope: str
    users_total: int | None
    users_active_30d: int | None
    issues_total: int
    issues_by_state: dict[str, int]
    issues_by_district: dict[str, int]
    open_reports: int
    held_posts: int
    open_appeals: int
    open_corrections: int
    trending_campaigns: list[str]
    integrations: dict[str, object]
    directory: dict[str, int]


class AdminUser(BaseModel):
    id: uuid.UUID
    username: str | None
    display_name: str | None
    role: UserRole
    status: str
    phone_masked: str | None
    created_at: datetime
    last_seen_at: datetime | None


class UserPage(BaseModel):
    items: list[AdminUser]


class UserStatusIn(BaseModel):
    status: Literal["active", "suspended"]
    reason_code: str = Field(default="other", max_length=60)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("reason_code")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in REASON_CODES:
            raise ValueError("Unknown reason")
        return v


class RoleIn(BaseModel):
    role: UserRole
    scope_location_id: uuid.UUID | None = None


class AuditItem(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    target_type: str | None
    target_id: uuid.UUID | None
    meta: dict | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditItem]


class DataRequestIn(BaseModel):
    reason: str = Field(
        min_length=10, max_length=300, description="Who asked, how they were identified, and the ticket reference"
    )


class EraseRequestIn(DataRequestIn):
    confirm: Literal["ERASE"]


class AiFlagItem(BaseModel):
    kind: str
    source: Literal["rule", "ai"]
    note: str


class AiFlagsOut(BaseModel):
    """Automatic suggestions for the person reviewing a report. They never act and are never stored or shown to the author."""

    flags: list[AiFlagItem]
    ai_enabled: bool
    checked_text_chars: int
    notice: str = (
        "Automatic suggestions only. Criticism of officials and governments is not abuse. Decide from the content and the rules."
    )
