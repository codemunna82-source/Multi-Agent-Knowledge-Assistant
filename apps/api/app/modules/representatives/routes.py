import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import current_user
from app.core.errors import AppError
from app.db.models import Office, OfficeHolder, User
from app.db.models.enums import IssueCategory
from app.db.session import get_session
from app.modules.geography import service as geo
from app.modules.issues.service import is_reviewer
from app.modules.representatives import service
from app.modules.representatives.schemas import DirectoryOut, OfficeDetail, OfficeOut, RoutingOut

router = APIRouter(prefix="/representatives", tags=["representatives"])


@router.get("", response_model=DirectoryOut)
async def directory(location_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> DirectoryOut:
    """Offices whose published jurisdiction covers this area."""
    if await geo.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    ids, partial = await service.offices_covering(session, location_id)
    return DirectoryOut(location_id=location_id, offices=await service.build_offices(session, ids, partial))  # type: ignore[arg-type]


@router.get("/search", response_model=list[OfficeOut])
async def search(q: str = Query(min_length=2, max_length=80), session: AsyncSession = Depends(get_session)) -> list[OfficeOut]:
    return await service.search(session, q)


@router.get("/routing", response_model=list[RoutingOut])
async def routing(
    location_id: uuid.UUID, category: IssueCategory, session: AsyncSession = Depends(get_session)
) -> list[RoutingOut]:
    """Published rules for this kind of problem in this area, most specific first. Shown with their sources."""
    if await geo.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    return [r for r, _ in await service.routing_rules(session, location_id, category)]


@router.get("/{office_id}", response_model=OfficeDetail)
async def office(office_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> OfficeDetail:
    if await session.get(Office, office_id) is None:
        raise AppError("not_found", "Office not found", 404)
    return (await service.build_offices(session, [office_id], detail=True))[0]  # type: ignore[return-value]


@router.post("/holders/{holder_id}/verify", status_code=204)
async def verify_holder(
    holder_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    """A reviewer confirms the person and term against the row's source page."""
    if not is_reviewer(user):
        raise AppError("forbidden", "Only reviewers can verify a record", 403)
    holder = await session.get(OfficeHolder, holder_id)
    if holder is None:
        raise AppError("not_found", "Record not found", 404)
    holder.verified_at, holder.verified_by_id = datetime.now(UTC), user.id
    await session.commit()
