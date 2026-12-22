"""Editing the directory and place names. Everything here is audit-logged with the before/after values.

Rules that keep the directory trustworthy:
- Every person needs a source page (http/https). Editing a verified record clears its verification: a reviewer must
  check the new facts against the source again.
- Only reviewers edit people and offices; only a super admin edits places, and places can be renamed or switched off
  but not moved or created here (bulk changes go through the importer so paths and ids stay consistent).
- Routing rules say who is responsible for a category in an area. They are never guessed from proximity or by AI.
"""

import uuid
from datetime import date, datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import client_ip, current_user
from app.core.errors import AppError
from app.db.models import (
    AuditLog,
    CategoryRouting,
    Constituency,
    Department,
    Location,
    Office,
    OfficeHolder,
    User,
)
from app.db.models.enums import IssueCategory, OfficeKind, OfficeLevel, UserRole
from app.db.session import get_session
from app.modules.issues.service import is_reviewer
from app.modules.representatives.service import CONTACT_KEYS, SOCIAL_KEYS

router = APIRouter(prefix="/admin/directory", tags=["admin-directory"])


def _url(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    p = urlparse(v)
    if p.scheme not in {"http", "https"} or not p.netloc or len(v) > 1000:
        raise ValueError("must be an http or https address")
    return v


def _reviewer(user: User) -> None:
    if not is_reviewer(user):
        raise AppError("forbidden", "Only reviewers can edit the directory", 403)


def _super(user: User) -> None:
    if user.role != UserRole.super_admin:
        raise AppError("forbidden", "Only a super admin can change places", 403)


def _log(session: AsyncSession, user: User, action: str, kind: str, target: uuid.UUID, ip: str | None, meta: dict) -> None:
    session.add(AuditLog(actor_id=user.id, action=action, target_type=kind, target_id=target, ip=ip, meta=meta))


def _clean_map(d: dict[str, str] | None, allowed: set[str], urls: bool) -> dict[str, str] | None:
    if d is None:
        return None
    out = {}
    for k, v in d.items():
        if k not in allowed:
            raise ValueError(f"unknown key {k}")
        v = str(v).strip()
        if v:
            out[k] = _url(v) if urls and k != "email" else v
    return out


class HolderIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    party: str | None = Field(default=None, max_length=120)
    photo_url: str | None = None
    term_start: date
    term_end: date | None = None
    official_contact: dict[str, str] | None = None
    social_links: dict[str, str] | None = None
    source_url: str

    _u = field_validator("photo_url", "source_url")(_url)

    @field_validator("official_contact")
    @classmethod
    def _c(cls, v):
        return _clean_map(v, CONTACT_KEYS, urls=False)

    @field_validator("social_links")
    @classmethod
    def _s(cls, v):
        return _clean_map(v, SOCIAL_KEYS, urls=True)


class HolderPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    party: str | None = Field(default=None, max_length=120)
    photo_url: str | None = None
    term_start: date | None = None
    term_end: date | None = None
    official_contact: dict[str, str] | None = None
    social_links: dict[str, str] | None = None
    source_url: str | None = None

    _u = field_validator("photo_url", "source_url")(_url)

    @field_validator("official_contact")
    @classmethod
    def _c(cls, v):
        return _clean_map(v, CONTACT_KEYS, urls=False)

    @field_validator("social_links")
    @classmethod
    def _s(cls, v):
        return _clean_map(v, SOCIAL_KEYS, urls=True)


class OfficeIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    kind: OfficeKind
    level: OfficeLevel
    constituency_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    responsibilities: str | None = Field(default=None, max_length=2000)
    responsibilities_source_url: str | None = None

    _u = field_validator("responsibilities_source_url")(_url)


class OfficePatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    responsibilities: str | None = Field(default=None, max_length=2000)
    responsibilities_source_url: str | None = None

    _u = field_validator("responsibilities_source_url")(_url)


class EndTermIn(BaseModel):
    term_end: date


class PlacePatch(BaseModel):
    name_en: str | None = Field(default=None, min_length=1, max_length=200)
    name_hi: str | None = Field(default=None, max_length=200)
    local_label: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None


class RoutingIn(BaseModel):
    category: IssueCategory
    location_id: uuid.UUID
    department_id: uuid.UUID | None = None
    office_id: uuid.UUID | None = None
    source_url: str

    _u = field_validator("source_url")(_url)


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=250)
    level: OfficeLevel
    state_id: uuid.UUID | None = None
    website: str | None = None
    source_url: str

    _u = field_validator("website", "source_url")(_url)


class Created(BaseModel):
    id: uuid.UUID


async def _get(session: AsyncSession, model, id_: uuid.UUID, what: str):
    row = await session.get(model, id_)
    if row is None:
        raise AppError("not_found", f"{what} not found", 404)
    return row


# ------------------------------------------------------------------ offices
@router.post("/offices", response_model=Created, status_code=201)
async def create_office(
    body: OfficeIn, request: Request, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> Created:
    _reviewer(user)
    await rate_limit.hit(f"rl:dir-edit:{user.id}", limit=300, window_seconds=3600)
    if sum(x is not None for x in (body.constituency_id, body.location_id, body.department_id)) < 1:
        raise AppError("invalid_office", "An office must belong to a constituency, a place or a department", 422)
    if body.constituency_id:
        await _get(session, Constituency, body.constituency_id, "Constituency")
    if body.location_id:
        await _get(session, Location, body.location_id, "Place")
    if body.department_id:
        await _get(session, Department, body.department_id, "Department")
    o = Office(**body.model_dump())
    session.add(o)
    await session.flush()
    _log(session, user, "directory.office_create", "office", o.id, client_ip(request), {"title": o.title})
    await session.commit()
    return Created(id=o.id)


@router.patch("/offices/{office_id}", status_code=204)
async def edit_office(
    office_id: uuid.UUID,
    body: OfficePatch,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    _reviewer(user)
    o = await _get(session, Office, office_id, "Office")
    changes = body.model_dump(exclude_unset=True)
    before = {k: getattr(o, k) for k in changes}
    for k, v in changes.items():
        setattr(o, k, v)
    _log(session, user, "directory.office_edit", "office", o.id, client_ip(request), {"before": before, "after": changes})
    await session.commit()


# ------------------------------------------------------------------ holders
@router.post("/offices/{office_id}/holders", response_model=Created, status_code=201)
async def add_holder(
    office_id: uuid.UUID,
    body: HolderIn,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Created:
    _reviewer(user)
    await rate_limit.hit(f"rl:dir-edit:{user.id}", limit=300, window_seconds=3600)
    await _get(session, Office, office_id, "Office")
    if body.term_end and body.term_end < body.term_start:
        raise AppError("invalid_term", "The term cannot end before it starts", 422)
    h = OfficeHolder(office_id=office_id, **body.model_dump())  # new people start unverified
    session.add(h)
    await session.flush()
    _log(
        session,
        user,
        "directory.holder_create",
        "office_holder",
        h.id,
        client_ip(request),
        {"name": h.full_name, "office_id": str(office_id)},
    )
    await session.commit()
    return Created(id=h.id)


@router.patch("/holders/{holder_id}", status_code=204)
async def edit_holder(
    holder_id: uuid.UUID,
    body: HolderPatch,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    _reviewer(user)
    h = await _get(session, OfficeHolder, holder_id, "Record")
    changes = body.model_dump(exclude_unset=True)
    if "source_url" in changes and changes["source_url"] is None:
        raise AppError("source_required", "Every person needs a source page", 422)
    for field in ("full_name", "term_start"):
        if field in changes and changes[field] is None:
            raise AppError("invalid_value", f"{field} cannot be empty", 422)
    before = {k: _plain(getattr(h, k)) for k in changes}
    for k, v in changes.items():
        setattr(h, k, v)
    if h.term_end and h.term_end < h.term_start:
        raise AppError("invalid_term", "The term cannot end before it starts", 422)
    was_verified = h.verified_at is not None
    if changes:
        h.verified_at = h.verified_by_id = None  # new facts need a new check against the source
    _log(
        session,
        user,
        "directory.holder_edit",
        "office_holder",
        h.id,
        client_ip(request),
        {
            "before": before,
            "after": {k: _plain(v) for k, v in changes.items()},
            "verification_cleared": was_verified and bool(changes),
        },
    )
    await session.commit()


@router.post("/holders/{holder_id}/end-term", status_code=204)
async def end_term(
    holder_id: uuid.UUID,
    body: EndTermIn,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """The person leaves the office. They move to the office's past holders; nothing is deleted."""
    _reviewer(user)
    h = await _get(session, OfficeHolder, holder_id, "Record")
    if body.term_end < h.term_start:
        raise AppError("invalid_term", "The term cannot end before it starts", 422)
    before = _plain(h.term_end)
    h.term_end = body.term_end
    h.verified_at = h.verified_by_id = None
    _log(
        session,
        user,
        "directory.holder_end_term",
        "office_holder",
        h.id,
        client_ip(request),
        {"before": before, "after": body.term_end.isoformat()},
    )
    await session.commit()


@router.delete("/holders/{holder_id}", status_code=204)
async def delete_holder(
    holder_id: uuid.UUID, request: Request, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    """For rows entered by mistake. A real change of office holder is an end-of-term, not a delete."""
    _reviewer(user)
    h = await _get(session, OfficeHolder, holder_id, "Record")
    if h.claimed_user_id is not None:
        raise AppError("claimed", "A verified responder account is linked to this person. End the term instead.", 409)
    _log(
        session,
        user,
        "directory.holder_delete",
        "office_holder",
        h.id,
        client_ip(request),
        {"name": h.full_name, "office_id": str(h.office_id)},
    )
    await session.delete(h)
    await session.commit()


# ------------------------------------------------------------------ departments and routing
@router.post("/departments", response_model=Created, status_code=201)
async def create_department(
    body: DepartmentIn, request: Request, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> Created:
    _reviewer(user)
    if body.state_id:
        await _get(session, Location, body.state_id, "State")
    d = Department(**body.model_dump())
    session.add(d)
    await session.flush()
    _log(session, user, "directory.department_create", "department", d.id, client_ip(request), {"name": d.name})
    await session.commit()
    return Created(id=d.id)


@router.post("/routing", response_model=Created, status_code=201)
async def create_routing_rule(
    body: RoutingIn, request: Request, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> Created:
    """Records, from a published source, which office or department handles a category in an area."""
    _reviewer(user)
    if (body.department_id is None) == (body.office_id is None):
        raise AppError("invalid_rule", "Give either a department or an office", 422)
    await _get(session, Location, body.location_id, "Place")
    if body.department_id:
        await _get(session, Department, body.department_id, "Department")
    if body.office_id:
        await _get(session, Office, body.office_id, "Office")
    r = CategoryRouting(**body.model_dump(), set_by_id=user.id)
    session.add(r)
    await session.flush()
    _log(
        session,
        user,
        "directory.routing_create",
        "routing",
        r.id,
        client_ip(request),
        {"category": body.category.value, "location_id": str(body.location_id)},
    )
    await session.commit()
    return Created(id=r.id)


@router.delete("/routing/{rule_id}", status_code=204)
async def delete_routing_rule(
    rule_id: uuid.UUID, request: Request, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    _reviewer(user)
    r = await _get(session, CategoryRouting, rule_id, "Rule")
    _log(
        session,
        user,
        "directory.routing_delete",
        "routing",
        r.id,
        client_ip(request),
        {"category": r.category.value, "location_id": str(r.location_id)},
    )
    await session.delete(r)
    await session.commit()


# ------------------------------------------------------------------ places
@router.patch("/places/{location_id}", status_code=204)
async def edit_place(
    location_id: uuid.UUID,
    body: PlacePatch,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    _super(user)
    loc = await _get(session, Location, location_id, "Place")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name_en") is None and "name_en" in changes:
        raise AppError("invalid_value", "The English name cannot be empty", 422)
    if changes.get("is_active") is False:
        active_children = await session.scalar(
            select(func.count()).select_from(Location).where(Location.parent_id == loc.id, Location.is_active.is_(True))
        )
        if active_children:
            raise AppError("has_active_children", "Switch off the places inside it first", 409)
    before = {k: getattr(loc, k) for k in changes}
    for k, v in changes.items():
        setattr(loc, k, v)
    _log(session, user, "directory.place_edit", "location", loc.id, client_ip(request), {"before": before, "after": changes})
    await session.commit()


def _plain(v):
    return v.isoformat() if isinstance(v, date | datetime) else v


__all__ = ["router"]
