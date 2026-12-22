import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.db.models.enums import IssueCategory
from app.modules.issues.schemas import SimilarOut

NOTICE = "Written by AI. It can be wrong. Check it before you rely on it."


class AIConfig(BaseModel):
    enabled: bool
    languages: dict[str, str]


class TextIn(BaseModel):
    text: str = Field(min_length=5, max_length=2000)


class AssistOut(BaseModel):
    category: IssueCategory
    title: str
    hashtags: list[str]
    language: str
    authority_hint: str  # fixed text per category, never chosen by the model
    ai_generated: Literal[True] = True
    notice: str = NOTICE


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    target: str = Field(min_length=2, max_length=3)


class TranslateOut(BaseModel):
    text: str
    target: str
    ai_generated: Literal[True] = True
    notice: str = "Machine translation. It can be wrong."


class SummarizeIn(BaseModel):
    post_id: uuid.UUID
    language: Literal["en", "hi"] = "en"


class SummaryOut(BaseModel):
    summary: str
    language: str
    ai_generated: Literal[True] = True
    notice: str = NOTICE


class AreaSummaryOut(BaseModel):
    summary: str
    language: str
    issue_count: int
    window_days: int
    by_category: dict[str, int]  # counted from the database, not by the model
    by_status: dict[str, int]
    basis: str
    ai_generated: Literal[True] = True
    notice: str = "Written by AI from what people reported. Reports are user allegations unless marked verified."


class SimilarIn(BaseModel):
    text: str = Field(min_length=10, max_length=2000)
    location_id: uuid.UUID


class Flag(BaseModel):
    kind: Literal["phone_number", "aadhaar_number", "email", "spam", "abuse", "toxicity", "hate", "threat"]
    source: Literal["rule", "ai"]
    note: str


class CheckOut(BaseModel):
    flags: list[Flag]
    blocking: Literal[False] = False  # advisory only: nothing here stops a post or removes content


__all__ = ["SimilarOut"]
