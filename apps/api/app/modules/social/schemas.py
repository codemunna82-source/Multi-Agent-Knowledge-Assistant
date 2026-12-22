import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.db.models.enums import NotificationType
from app.modules.posts.schemas import AuthorOut


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    parent_id: uuid.UUID | None = None  # replies go one level deep: a reply to a reply attaches to the same top-level comment


class CommentOut(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    parent_id: uuid.UUID | None
    author: AuthorOut
    body: str
    reply_count: int
    created_at: datetime
    is_mine: bool = False


class CommentPage(BaseModel):
    items: list[CommentOut]
    next_cursor: str | None = None


class EngagementOut(BaseModel):
    liked: bool
    reposted: bool
    bookmarked: bool
    like_count: int
    repost_count: int
    comment_count: int


class FollowOut(BaseModel):
    following: bool


FollowKind = Literal["user", "location", "office", "issue", "hashtag"]


class FollowItem(BaseModel):
    type: FollowKind
    id: uuid.UUID
    label: str
    username: str | None = None  # for users


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: NotificationType
    actor: AuthorOut | None
    target_type: str | None
    target_id: uuid.UUID | None
    snippet: str | None
    created_at: datetime
    read: bool


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    next_cursor: str | None = None


class MarkReadIn(BaseModel):
    ids: list[uuid.UUID] | None = Field(default=None, max_length=100)  # omitted = everything


class UnreadOut(BaseModel):
    count: int
