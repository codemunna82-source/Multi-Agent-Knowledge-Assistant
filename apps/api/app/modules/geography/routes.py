import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models.enums import LocationLevel
from app.db.session import get_session
from app.modules.geography import service
from app.modules.geography.schemas import ChildrenPage, LocationDetail, LocationOut

router = APIRouter(prefix="/geo", tags=["geography"])

# India's bounding box, with margin. Rejects obviously wrong coordinates before a spatial query.
LAT_RANGE, LNG_RANGE = (6.0, 38.0), (68.0, 98.0)


async def _detail(session: AsyncSession, id_: uuid.UUID) -> LocationDetail:
    loc = await service.get_location(session, id_)
    if loc is None or not loc.is_active:
        raise AppError("not_found", "Location not found", 404)
    chain = await service.ancestors_of(session, loc)
    return LocationDetail(
        **LocationOut.model_validate(loc).model_dump(),
        ancestors=[LocationOut.model_validate(a) for a in chain],
        has_children=await service.has_children(session, loc.id),
    )


@router.get("/states", response_model=list[LocationOut])
async def states(session: AsyncSession = Depends(get_session)) -> list[LocationOut]:
    return [LocationOut.model_validate(x) for x in await service.list_states(session)]


@router.get("/search", response_model=list[LocationOut])
async def search(
    q: str = Query(min_length=2, max_length=80),
    level: LocationLevel | None = None,
    within: uuid.UUID | None = None,
    limit: int = Query(20, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> list[LocationOut]:
    return [LocationOut.model_validate(x) for x in await service.search(session, q.strip(), level, within, limit)]


@router.get("/resolve", response_model=LocationDetail)
async def resolve(
    lat: float = Query(ge=LAT_RANGE[0], le=LAT_RANGE[1]),
    lng: float = Query(ge=LNG_RANGE[0], le=LNG_RANGE[1]),
    session: AsyncSession = Depends(get_session),
) -> LocationDetail:
    loc = await service.resolve_point(session, lat, lng)
    if loc is None:
        raise AppError("not_found", "No known area contains this point", 404)
    return await _detail(session, loc.id)


@router.get("/{location_id}", response_model=LocationDetail)
async def detail(location_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> LocationDetail:
    return await _detail(session, location_id)


@router.get("/{location_id}/children", response_model=ChildrenPage)
async def children(
    location_id: uuid.UUID,
    level: LocationLevel | None = None,
    limit: int = Query(200, ge=1, le=500),
    cursor: str | None = None,
    session: AsyncSession = Depends(get_session),
) -> ChildrenPage:
    if await service.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    try:
        rows, nxt = await service.children_page(session, location_id, limit, cursor, level)
    except ValueError as exc:
        raise AppError("invalid_cursor", "Invalid cursor", 400) from exc
    return ChildrenPage(items=[LocationOut.model_validate(r) for r in rows], next_cursor=nxt)
