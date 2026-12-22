import uuid
from datetime import date, datetime

from pydantic import BaseModel

from app.db.models.enums import IssueCategory, OfficeKind, OfficeLevel


class HolderOut(BaseModel):
    id: uuid.UUID
    full_name: str
    party: str | None
    photo_url: str | None
    term_start: date
    term_end: date | None
    is_current: bool
    official_contact: dict[str, str]  # only what the office itself publishes
    social_links: dict[str, str]  # official handles only
    source_url: str  # every person shown must point at where we learned it
    verified: bool  # a reviewer checked the source; unverified rows are labelled as such in the UI
    verified_at: datetime | None


class OfficeOut(BaseModel):
    id: uuid.UUID
    title: str
    kind: OfficeKind
    level: OfficeLevel
    area: str | None  # where the office is (state, district...) or the constituency name
    constituency: str | None
    constituency_partial: bool = False  # the constituency covers only part of this area: do not assume it is yours
    department: str | None
    responsibilities: str | None
    responsibilities_source_url: str | None
    holders: list[HolderOut]


class OfficeDetail(OfficeOut):
    past_holders: list[HolderOut]


class DirectoryOut(BaseModel):
    location_id: uuid.UUID
    offices: list[OfficeOut]
    note: str = "Shown where a published constituency or jurisdiction covers this area. Who is responsible for a specific problem is not decided here."


class RoutingOut(BaseModel):
    category: IssueCategory
    office_id: uuid.UUID | None
    office: str | None
    department_id: uuid.UUID | None
    department: str | None
    area: str
    source_url: str | None


class ResponsibilityOut(BaseModel):
    office_id: uuid.UUID | None = None
    office: str | None = None
    department_id: uuid.UUID | None = None
    department: str | None = None
    basis: str  # 'routing_rule' or 'reviewer'
    source_url: str | None = None
