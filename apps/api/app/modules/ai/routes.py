import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import current_user
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_session
from app.modules.ai import client, service
from app.modules.ai.schemas import (
    AIConfig,
    AreaSummaryOut,
    AssistOut,
    CheckOut,
    SimilarIn,
    SummarizeIn,
    SummaryOut,
    TextIn,
    TranslateIn,
    TranslateOut,
)
from app.modules.geography import service as geo
from app.modules.issues.schemas import SimilarOut

router = APIRouter(prefix="/ai", tags=["ai"])


async def _budget(user: User) -> None:
    await rate_limit.hit(f"rl:ai:h:{user.id}", limit=30, window_seconds=3600)
    await rate_limit.hit(f"rl:ai:d:{user.id}", limit=150, window_seconds=86400)


@router.get("/config", response_model=AIConfig)
async def get_config() -> AIConfig:
    return AIConfig(enabled=client.get_backend() is not None, languages=service.LANGUAGES)


@router.post("/issue-assist", response_model=AssistOut)
async def issue_assist(body: TextIn, user: User = Depends(current_user)) -> AssistOut:
    client.require_backend()
    await _budget(user)
    return await service.assist(body.text)


@router.post("/translate", response_model=TranslateOut)
async def translate(body: TranslateIn, user: User = Depends(current_user)) -> TranslateOut:
    client.require_backend()
    await _budget(user)
    return await service.translate(body.text, body.target)


@router.post("/summarize", response_model=SummaryOut)
async def summarize(
    body: SummarizeIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> SummaryOut:
    client.require_backend()
    await _budget(user)
    return await service.summarize_post(session, body.post_id, body.language)


@router.get("/area-summary", response_model=AreaSummaryOut)
async def area_summary(
    location_id: uuid.UUID,
    language: Literal["en", "hi"] = "en",
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> AreaSummaryOut:
    client.require_backend()
    await _budget(user)
    if await geo.get_location(session, location_id) is None:
        raise AppError("not_found", "Location not found", 404)
    return await service.area_summary(session, location_id, language)


@router.post("/similar-issues", response_model=list[SimilarOut])
async def similar_issues(
    body: SimilarIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[SimilarOut]:
    client.require_backend()
    await _budget(user)
    return await service.similar_issues(session, user, body.text, body.location_id)


@router.post("/check-text", response_model=CheckOut)
async def check_text(body: TextIn, user: User = Depends(current_user)) -> CheckOut:
    """Works without AI (it still catches phone and Aadhaar numbers). Advisory only."""
    await rate_limit.hit(f"rl:ai:check:{user.id}", limit=120, window_seconds=3600)
    if client.get_backend() is not None:
        await _budget(user)
    return await service.check_text(body.text)
