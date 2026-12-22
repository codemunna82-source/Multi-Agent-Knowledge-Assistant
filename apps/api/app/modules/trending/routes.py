import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Location
from app.db.models.enums import LocationLevel
from app.db.session import get_session
from app.modules.trending import formula, service
from app.modules.trending.schemas import Methodology, TrendPage

router = APIRouter(prefix="/trending", tags=["trending"])


@router.get("/methodology", response_model=Methodology)
async def methodology() -> Methodology:
    """The published rules, with their constants. The web app's 'How trending works' page renders this."""
    return service.methodology()


@router.get("", response_model=TrendPage)
async def trending(
    location_id: uuid.UUID | None = None,
    window_hours: int = Query(24),
    subject: Literal["issue", "hashtag", "campaign"] = "issue",
    session: AsyncSession = Depends(get_session),
) -> TrendPage:
    """Trending in an area (India when omitted). Each item carries its per-factor breakdown."""
    if window_hours not in formula.WINDOWS:
        raise AppError("invalid_window", f"window_hours must be one of {list(formula.WINDOWS)}", 422)
    if location_id is None:
        location_id = await session.scalar(select(Location.id).where(Location.level == LocationLevel.country).limit(1))
        if location_id is None:
            raise AppError("not_found", "No locations have been loaded yet", 404)
    try:
        return await service.read(session, location_id, window_hours, subject)
    except LookupError as exc:
        raise AppError("not_found", "Location not found", 404) from exc
