import uuid

from pydantic import BaseModel, ConfigDict

from app.db.models.enums import LocationLevel


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    level: LocationLevel
    name_en: str
    name_hi: str | None = None
    local_label: str | None = None
    lgd_code: str | None = None
    parent_id: uuid.UUID | None = None


class LocationDetail(LocationOut):
    """A location with its ancestors, root first, excluding itself."""

    ancestors: list[LocationOut]
    has_children: bool


class ChildrenPage(BaseModel):
    items: list[LocationOut]
    next_cursor: str | None = None
