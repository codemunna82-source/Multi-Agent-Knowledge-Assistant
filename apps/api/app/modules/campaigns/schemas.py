import re
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.db.models.enums import CampaignStatus
from app.modules.posts.schemas import AuthorOut, IssueBrief, PostLocationOut

_TAG = re.compile(r"^[\w\u0900-\u097F]{2,50}$")


class CampaignIn(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=1, max_length=3000)
    hashtag: str = Field(min_length=2, max_length=51)  # with or without the leading '#'
    location_id: uuid.UUID
    goal_text: str | None = Field(default=None, max_length=300)
    issue_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    office_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)

    @field_validator("hashtag")
    @classmethod
    def _tag(cls, v: str) -> str:
        v = v.strip().lstrip("#")
        if not _TAG.match(v) or v.isdigit():
            raise ValueError("Use 2 to 50 letters, digits or underscores, not only digits")
        return v


class CampaignPatch(BaseModel):
    title: str | None = Field(default=None, min_length=5, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=3000)
    goal_text: str | None = Field(default=None, max_length=300)
    status: CampaignStatus | None = None
    issue_ids: list[uuid.UUID] | None = Field(default=None, max_length=10)
    office_ids: list[uuid.UUID] | None = Field(default=None, max_length=10)

    @field_validator("status")
    @classmethod
    def _status(cls, v: CampaignStatus | None) -> CampaignStatus | None:
        if v == CampaignStatus.removed:
            raise ValueError("Only moderators can remove a campaign")
        return v


class CampaignOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    hashtag: str
    location: PostLocationOut | None
    status: CampaignStatus
    goal_text: str | None
    creator: AuthorOut
    member_count: int
    post_count: int
    participant_count: int  # distinct people who posted under the tag
    created_at: datetime
    is_member: bool = False
    is_creator: bool = False


class LinkedIssue(BaseModel):
    post_id: uuid.UUID
    issue: IssueBrief


class MentionedOffice(BaseModel):
    id: uuid.UUID
    title: str


class CampaignDetail(CampaignOut):
    issues: list[LinkedIssue]
    offices: list[MentionedOffice]
    office_note: str = "Offices are listed because the campaign is about them. Being listed is not an endorsement and does not mean the office holder has taken part."


class CampaignPage(BaseModel):
    items: list[CampaignOut]
    next_cursor: str | None = None


class MembershipOut(BaseModel):
    member: bool
    member_count: int
