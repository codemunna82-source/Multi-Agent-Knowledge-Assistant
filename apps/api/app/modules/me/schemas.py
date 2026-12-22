import re
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.db.models.enums import UserRole, VerificationStatus
from app.modules.geography.schemas import LocationOut

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")
RESERVED = {"admin", "administrator", "support", "moderator", "nagrik", "official", "help", "root", "system", "staff", "null"}


class ProfileIn(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    display_name: str = Field(min_length=1, max_length=100)
    bio: str | None = Field(default=None, max_length=300)
    accept_notice_version: str

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        v = v.strip().lower()
        if not USERNAME_RE.match(v):
            raise ValueError("Use 3-30 letters, numbers or underscores")
        if v in RESERVED:
            raise ValueError("That username is not available")
        return v

    @field_validator("display_name")
    @classmethod
    def _display(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name is required")
        return v


class ProfilePatch(BaseModel):
    avatar_media_id: uuid.UUID | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    bio: str | None = Field(default=None, max_length=300)
    locality_text: str | None = Field(default=None, max_length=120)


class LocationIn(BaseModel):
    location_id: uuid.UUID


class ProfileOut(BaseModel):
    username: str
    display_name: str
    bio: str | None
    locality_text: str | None
    verification_status: VerificationStatus
    avatar_url: str | None = None


class MeOut(BaseModel):
    id: uuid.UUID
    role: UserRole
    phone_last4: str | None
    profile: ProfileOut | None
    location: LocationOut | None
    location_path: list[LocationOut]
    notice_version_required: str


class DeleteIn(BaseModel):
    confirm: Literal["DELETE"]  # typed on purpose: erasure cannot be undone
