import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.deps import current_user
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_session
from app.modules.sharing import service
from app.modules.sharing.schemas import (
    AccountOut,
    ChoosePageIn,
    ConfirmIn,
    ConnectOut,
    JobOut,
    JobPage,
    MetaPageOut,
    ShareConfig,
    ShareIn,
)

router = APIRouter(prefix="/share", tags=["sharing"])


@router.get("/config", response_model=ShareConfig)
async def get_config() -> ShareConfig:
    return service.config()


@router.post("/preview", response_model=JobOut, status_code=201)
async def preview(body: ShareIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> JobOut:
    await rate_limit.hit(f"rl:share:preview:{user.id}", limit=30, window_seconds=3600)
    return await service.preview(session, user, body)


@router.post("/jobs/{job_id}/confirm", response_model=JobOut)
async def confirm(
    job_id: uuid.UUID, body: ConfirmIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> JobOut:
    await rate_limit.hit(f"rl:share:publish:{user.id}", limit=10, window_seconds=86400)
    return await service.confirm(session, user, job_id, body.preview_sha)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
async def cancel(job_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> JobOut:
    return await service.cancel(session, user, job_id)


@router.get("/jobs", response_model=JobPage)
async def jobs(
    limit: int = Query(20, ge=1, le=50), user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> JobPage:
    return JobPage(items=await service.my_jobs(session, user, limit))


@router.get("/accounts", response_model=list[AccountOut])
async def accounts(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> list[AccountOut]:
    rows = await service.accounts(session, user)
    return [AccountOut(id=a.id, platform=a.platform, handle=a.handle, connected_at=a.created_at) for a in rows]


@router.delete("/accounts/{account_id}", status_code=204)
async def disconnect(
    account_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    await service.disconnect(session, user, account_id)


@router.post("/connect/x", response_model=ConnectOut)
async def connect_x(user: User = Depends(current_user)) -> ConnectOut:
    await rate_limit.hit(f"rl:share:connect:{user.id}", limit=10, window_seconds=3600)
    return ConnectOut(authorize_url=await service.start_connect(user))


@router.get("/callback/x", include_in_schema=False)
async def callback_x(
    state: str = Query(max_length=100),
    code: str | None = Query(default=None, max_length=500),
    session: AsyncSession = Depends(get_session),
) -> RedirectResponse:
    base = get_settings().public_base_url.rstrip("/")
    if not code:  # the person pressed "Cancel" on X
        return RedirectResponse(f"{base}/profile?share=cancelled", status_code=302)
    try:
        await service.finish_connect(session, state, code)
    except AppError:
        return RedirectResponse(f"{base}/profile?share=failed", status_code=302)
    return RedirectResponse(f"{base}/profile?share=connected", status_code=302)


@router.post("/connect/meta", response_model=ConnectOut)
async def connect_meta(user: User = Depends(current_user)) -> ConnectOut:
    await rate_limit.hit(f"rl:share:connect:{user.id}", limit=10, window_seconds=3600)
    return ConnectOut(authorize_url=await service.start_connect_meta(user))


@router.get("/callback/meta", include_in_schema=False)
async def callback_meta(
    state: str = Query(max_length=100), code: str | None = Query(default=None, max_length=1000)
) -> RedirectResponse:
    base = get_settings().public_base_url.rstrip("/")
    if not code:
        return RedirectResponse(f"{base}/profile?share=cancelled", status_code=302)
    try:
        await service.finish_connect_meta(state, code)
    except AppError:
        return RedirectResponse(f"{base}/profile?share=failed", status_code=302)
    return RedirectResponse(f"{base}/profile?share=choose_page", status_code=302)


@router.get("/meta/pages", response_model=list[MetaPageOut])
async def meta_pages(user: User = Depends(current_user)) -> list[MetaPageOut]:
    return [
        MetaPageOut(id=p["id"], name=p["name"], instagram_username=p["ig_username"]) for p in await service.pending_pages(user)
    ]


@router.post("/meta/pages", response_model=list[AccountOut])
async def choose_meta_page(
    body: ChoosePageIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[AccountOut]:
    await service.choose_page(session, user, body.page_id, body.with_instagram)
    return [
        AccountOut(id=a.id, platform=a.platform, handle=a.handle, connected_at=a.created_at)
        for a in await service.accounts(session, user)
    ]
