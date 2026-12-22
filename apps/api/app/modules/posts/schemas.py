import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.db.models.enums import ClaimType, IssueCategory, IssueStatus, LocationLevel, Visibility


class PostIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    visibility: Visibility = Visibility.public
    claim_type: ClaimType = ClaimType.opinion
    location_id: uuid.UUID | None = None  # defaults to the author's home area
    media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=4)

    @field_validator("claim_type")
    @classmethod
    def _no_self_verified(cls, v: ClaimType) -> ClaimType:
        # "Verified fact" is a platform judgement made by moderators after reviewing evidence. Authors cannot award it to themselves.
        if v == ClaimType.verified_fact:
            raise ValueError("Only reviewers can mark something as a verified fact")
        return v


class AuthorOut(BaseModel):
    username: str
    display_name: str
    avatar_url: str | None = None
    verified: bool = False


class PostLocationOut(BaseModel):
    id: uuid.UUID
    level: LocationLevel
    label: str  # deepest first, country omitted: "Markacho, Koderma, Jharkhand"


class PostMediaOut(BaseModel):
    id: uuid.UUID
    kind: str
    url: str
    width: int | None = None
    height: int | None = None


class CountsOut(BaseModel):
    likes: int = 0
    comments: int = 0
    reposts: int = 0


class ViewerState(BaseModel):
    liked: bool = False
    reposted: bool = False
    bookmarked: bool = False


class IssueBrief(BaseModel):
    """The structured part of an issue, shown on cards in every feed."""

    title: str
    category: IssueCategory
    status: IssueStatus
    status_changed_at: datetime


class PostOut(BaseModel):
    id: uuid.UUID
    author: AuthorOut
    body: str
    language: str | None
    visibility: Visibility
    claim_type: ClaimType
    kind: str
    location: PostLocationOut | None
    issue: IssueBrief | None = None
    media: list[PostMediaOut]
    hashtags: list[str]
    mentions: list[str]
    counts: CountsOut
    viewer: ViewerState = ViewerState()
    created_at: datetime
    is_mine: bool = False


class FeedPage(BaseModel):
    items: list[PostOut]
    next_cursor: str | None = None
