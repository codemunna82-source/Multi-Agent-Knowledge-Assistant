import uuid

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, uuid_pk
from app.db.models._types import Ltree, enum_type
from app.db.models.enums import LocationLevel


class Location(Base):
    """One self-referencing table for the whole India hierarchy.

    Keyed by Local Government Directory (LGD) code. State-specific names
    (Prakhand, Taluka, Mandal...) live in `local_label`. `path` is an ltree of
    ancestor ids so 'everything under district X' is one indexed lookup.
    """

    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("level", "lgd_code", name="uq_locations_level_lgd_code"),
        Index("ix_locations_parent", "parent_id"),
        Index("ix_locations_level_state", "level", "state_id"),
        Index("ix_locations_path", "path", postgresql_using="gist"),
        Index("ix_locations_geom", "geom", postgresql_using="gist"),
        Index("ix_locations_name_trgm", "name_en", postgresql_using="gin", postgresql_ops={"name_en": "gin_trgm_ops"}),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id", ondelete="RESTRICT"))
    level: Mapped[LocationLevel] = mapped_column(enum_type(LocationLevel, "location_level"))
    lgd_code: Mapped[str | None] = mapped_column(String(20))
    name_en: Mapped[str] = mapped_column(String(200))
    name_hi: Mapped[str | None] = mapped_column(String(200))
    local_label: Mapped[str | None] = mapped_column(String(60))  # e.g. "Prakhand", "Taluka"
    # Denormalised ancestors for cheap filtering (null above the node's own level)
    state_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id"))
    district_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id"))
    block_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id"))
    path = mapped_column(Ltree(), nullable=True)
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True)
    centroid = mapped_column(Geometry("POINT", srid=4326, spatial_index=False), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
