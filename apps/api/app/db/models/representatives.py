import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_col, updated_col, uuid_pk
from app.db.models._types import enum_type
from app.db.models.enums import ConstituencyKind, IssueCategory, OfficeKind, OfficeLevel


class Constituency(Base):
    __tablename__ = "constituencies"
    __table_args__ = (UniqueConstraint("kind", "state_id", "code", name="uq_constituencies_kind_state_code"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[ConstituencyKind] = mapped_column(enum_type(ConstituencyKind, "constituency_kind"))
    state_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    code: Mapped[str] = mapped_column(String(30))  # ECI / delimitation number
    name: Mapped[str] = mapped_column(String(200))
    delimitation_year: Mapped[int | None] = mapped_column(Integer)


class ConstituencyLocation(Base):
    """Which administrative areas a constituency covers (many-to-many, possibly partial)."""

    __tablename__ = "constituency_locations"

    constituency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("constituencies.id", ondelete="CASCADE"), primary_key=True)
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True)
    is_partial: Mapped[bool] = mapped_column(default=False, server_default="false")
    source_url: Mapped[str | None] = mapped_column(Text)


Index("ix_constituency_locations_location", ConstituencyLocation.location_id)


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(250))
    level: Mapped[OfficeLevel] = mapped_column(enum_type(OfficeLevel, "department_level"))
    state_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    parent_department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    website: Mapped[str | None] = mapped_column(Text)
    contact: Mapped[dict | None] = mapped_column(JSONB)
    source_url: Mapped[str | None] = mapped_column(Text)


class DepartmentJurisdiction(Base):
    __tablename__ = "department_jurisdictions"

    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True)
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True)


class Office(Base):
    """A post (MP for X, Mayor of Y, District Magistrate of Z). Outlives its holders."""

    __tablename__ = "offices"
    __table_args__ = (
        Index("ix_offices_location", "location_id"),
        Index("ix_offices_constituency", "constituency_id"),
        CheckConstraint(
            "constituency_id IS NOT NULL OR location_id IS NOT NULL OR department_id IS NOT NULL", name="has_jurisdiction"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[OfficeKind] = mapped_column(enum_type(OfficeKind, "office_kind"))
    level: Mapped[OfficeLevel] = mapped_column(enum_type(OfficeLevel, "office_level"))
    constituency_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("constituencies.id"))
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    responsibilities: Mapped[str | None] = mapped_column(Text)  # publicly documented duties
    responsibilities_source_url: Mapped[str | None] = mapped_column(Text)


class OfficeHolder(Base):
    """A person holding an office for a term. Every row carries its source and verifier."""

    __tablename__ = "office_holders"
    __table_args__ = (
        Index("ix_office_holders_office_term", "office_id", "term_end"),
        CheckConstraint("term_end IS NULL OR term_end >= term_start", name="term_order"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id", ondelete="CASCADE"))
    full_name: Mapped[str] = mapped_column(String(200))
    party: Mapped[str | None] = mapped_column(String(120))
    photo_url: Mapped[str | None] = mapped_column(Text)
    term_start: Mapped[date] = mapped_column(Date)
    term_end: Mapped[date | None] = mapped_column(Date)
    official_contact: Mapped[dict | None] = mapped_column(JSONB)  # only what is publicly published
    social_links: Mapped[dict | None] = mapped_column(JSONB)  # official handles only
    source_url: Mapped[str] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    claimed_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))  # verified responder account
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = updated_col()


class CategoryRouting(Base):
    """Verified mapping: issue category in an area -> responsible department/office.

    The ONLY source for suggested responsibility. AI output never writes here.
    """

    __tablename__ = "category_routing"
    __table_args__ = (
        UniqueConstraint("category", "location_id", "department_id", "office_id", name="uq_category_routing_target"),
        CheckConstraint("department_id IS NOT NULL OR office_id IS NOT NULL", name="has_target"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    category: Mapped[IssueCategory] = mapped_column(enum_type(IssueCategory, "routing_category"))
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("locations.id"))  # area the rule covers
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"))
    source_url: Mapped[str | None] = mapped_column(Text)
    set_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_col()
