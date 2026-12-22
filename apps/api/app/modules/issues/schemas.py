import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.db.models.enums import ClaimType, IssueCategory, IssueStatus
from app.modules.posts.schemas import AuthorOut, PostMediaOut, PostOut
from app.modules.representatives.schemas import ResponsibilityOut

# A rough box around India (incl. islands). It catches swapped lat/lng and typos, it is not a border.
LAT_RANGE = (6.0, 37.6)
LNG_RANGE = (68.0, 97.5)


def _no_self_verified(v: ClaimType) -> ClaimType:
    # Only reviewers can mark something as a verified fact.
    if v == ClaimType.verified_fact:
        raise ValueError("Only reviewers can mark something as a verified fact")
    return v


class IssueIn(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    category: IssueCategory
    body: str = Field(min_length=1, max_length=5000)
    claim_type: ClaimType = ClaimType.user_allegation
    location_id: uuid.UUID | None = None  # defaults to the reporter's home area
    locality_text: str | None = Field(default=None, max_length=160)  # "Near the Rajiv Chowk water tank"
    latitude: float | None = None
    longitude: float | None = None
    gps_public: bool = False  # the exact point stays private unless the reporter opts in
    media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=4)

    @field_validator("claim_type")
    @classmethod
    def _claim(cls, v: ClaimType) -> ClaimType:
        return _no_self_verified(v)

    @model_validator(mode="after")
    def _point(self) -> "IssueIn":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Give both latitude and longitude, or neither")
        if self.latitude is not None and self.longitude is not None:
            if not (LAT_RANGE[0] <= self.latitude <= LAT_RANGE[1] and LNG_RANGE[0] <= self.longitude <= LNG_RANGE[1]):
                raise ValueError("That point is outside India")
        if self.gps_public and self.latitude is None:
            raise ValueError("gps_public needs a point")
        return self


class UpdateIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)
    new_status: IssueStatus | None = None
    claim_type: ClaimType = ClaimType.user_allegation
    media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=4)

    @field_validator("claim_type")
    @classmethod
    def _claim(cls, v: ClaimType) -> ClaimType:
        return v  # reviewers may use verified_fact; the service rejects it for everyone else


class UpdateOut(BaseModel):
    id: uuid.UUID
    author: AuthorOut
    body: str
    new_status: IssueStatus | None
    claim_type: ClaimType
    is_official_response: bool
    by_reviewer: bool = False
    media: list[PostMediaOut]
    created_at: datetime


class PointOut(BaseModel):
    latitude: float
    longitude: float


class IssueDetail(BaseModel):
    post: PostOut
    title: str
    category: IssueCategory
    status: IssueStatus
    status_changed_at: datetime
    locality_text: str | None
    point: PointOut | None  # only when the reporter chose to make it public (rounded to ~100 m), or it is the reporter looking
    has_precise_location: bool
    responsibility: ResponsibilityOut | None = None  # from a published routing rule or a reviewer, never guessed
    updates: list[UpdateOut]
    allowed_statuses: list[IssueStatus]  # what this viewer may set next


class SimilarOut(BaseModel):
    post_id: uuid.UUID
    title: str
    category: IssueCategory
    status: IssueStatus
    similarity: float
    area: str | None = None


class ResponsibilityIn(BaseModel):
    office_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one(self) -> "ResponsibilityIn":
        if self.office_id is None and self.department_id is None:
            raise ValueError("Choose an office or a department")
        return self
