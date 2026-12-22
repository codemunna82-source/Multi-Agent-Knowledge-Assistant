import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.db.models.enums import PublishState, SocialPlatform


class ShareIn(BaseModel):
    subject: Literal["post", "campaign"]
    id: uuid.UUID
    platform: SocialPlatform
    text: str | None = Field(default=None, max_length=500)  # the user's own edit of the suggested text


class ConfirmIn(BaseModel):
    preview_sha: str = Field(min_length=64, max_length=64)  # proves the user approved exactly this text


class JobOut(BaseModel):
    id: uuid.UUID
    platform: SocialPlatform
    state: PublishState
    mode: Literal["api", "manual"]
    preview_text: str
    preview_sha: str
    share_url: str
    intent_url: str | None = None  # manual mode: a link the user opens themselves
    manual_note: str | None = None
    external_url: str | None = None
    created_at: datetime
    confirmed_at: datetime | None = None


class JobPage(BaseModel):
    items: list[JobOut]


class AccountOut(BaseModel):
    id: uuid.UUID
    platform: SocialPlatform
    handle: str | None = None
    connected_at: datetime


class ShareConfig(BaseModel):
    platforms: dict[str, Literal["api", "manual"]]
    note: str


class ConnectOut(BaseModel):
    authorize_url: str


class MetaPageOut(BaseModel):
    id: str
    name: str
    instagram_username: str | None = None


class ChoosePageIn(BaseModel):
    page_id: str = Field(min_length=1, max_length=40)
    with_instagram: bool = False
