import uuid
from datetime import datetime

from pydantic import BaseModel

from app.modules.posts.schemas import IssueBrief


class TrendItem(BaseModel):
    rank: int
    subject_type: str  # issue | hashtag | campaign
    score: float
    participants: int  # distinct people. Raw like totals are not shown or used.
    breakdown: dict[str, float]
    post_id: uuid.UUID | None = None
    issue: IssueBrief | None = None
    area: str | None = None
    hashtag: str | None = None
    campaign_id: uuid.UUID | None = None
    title: str | None = None


class TrendPage(BaseModel):
    formula_version: str
    window_hours: int
    scope: str
    computed_at: datetime | None
    items: list[TrendItem]


class Methodology(BaseModel):
    formula_version: str
    windows_hours: list[int]
    min_participants: int
    summary: str
    factors: list[dict[str, str]]
    constants: dict[str, float]
    not_used: list[str]
