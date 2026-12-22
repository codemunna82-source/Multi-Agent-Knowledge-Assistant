import json
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import client_ip, current_user, user_even_if_suspended
from app.core.storage import ObjectStore, get_store
from app.db.models import User
from app.db.models.enums import AppealStatus, ReportReason, ReportStatus
from app.db.session import get_session
from app.modules.moderation import schemas as S
from app.modules.moderation import service

public = APIRouter(tags=["moderation"])
admin = APIRouter(prefix="/admin", tags=["admin"])


# ------------------------------------------------------------------ people
@public.post("/reports", response_model=S.ReportOut, status_code=201)
async def report(
    body: S.ReportIn, response: Response, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> S.ReportOut:
    await rate_limit.hit(f"rl:report:d:{user.id}", limit=20, window_seconds=86400)
    r, created = await service.submit_report(session, user, body)
    response.status_code = 201 if created else 200  # reporting twice is harmless
    return S.ReportOut(
        id=r.id, target_type=r.target_type, target_id=r.target_id, reason=r.reason, status=r.status, created_at=r.created_at
    )


@public.get("/me/moderation", response_model=S.NoticePage)
async def my_notices(user: User = Depends(user_even_if_suspended), session: AsyncSession = Depends(get_session)) -> S.NoticePage:
    return S.NoticePage(items=await service.my_notices(session, user))


@public.post("/appeals", response_model=S.AppealOut, status_code=201)
async def file_appeal(
    body: S.AppealIn, user: User = Depends(user_even_if_suspended), session: AsyncSession = Depends(get_session)
) -> S.AppealOut:
    await rate_limit.hit(f"rl:appeal:d:{user.id}", limit=10, window_seconds=86400)
    a = await service.file_appeal(session, user, body)
    return S.AppealOut(
        id=a.id, moderation_action_id=a.moderation_action_id, status=a.status, statement=a.statement, created_at=a.created_at
    )


@public.post("/posts/{post_id}/corrections", status_code=201)
async def ask_correction(
    post_id: uuid.UUID, body: S.CorrectionIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    await rate_limit.hit(f"rl:correction:d:{user.id}", limit=5, window_seconds=86400)
    c = await service.submit_correction(session, user, post_id, body)
    return {"id": str(c.id), "status": c.status.value}


@public.get("/posts/{post_id}/corrections", response_model=list[S.CorrectionPublic])
async def corrections_on_post(post_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> list[S.CorrectionPublic]:
    return await service.public_corrections(session, post_id)


# ------------------------------------------------------------------ staff
@admin.get("/stats", response_model=S.Stats)
async def stats(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> S.Stats:
    return await service.stats(session, user)


@admin.get("/reports", response_model=S.QueuePage)
async def queue(
    status: ReportStatus | None = None,
    reason: ReportReason | None = None,
    limit: int = Query(25, ge=1, le=50),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> S.QueuePage:
    return S.QueuePage(
        items=await service.queue(session, user, status.value if status else None, reason.value if reason else None, limit)
    )


@admin.post("/reports/{report_id}/action", response_model=S.ActionOut)
async def act(
    report_id: uuid.UUID, body: S.ActionIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> S.ActionOut:
    return await service.act(session, user, report_id, body)


@admin.get("/reports/{report_id}/ai-flags", response_model=S.AiFlagsOut)
async def report_ai_flags(
    report_id: uuid.UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> S.AiFlagsOut:
    await rate_limit.hit(f"rl:mod-ai:{user.id}", limit=300, window_seconds=3600)
    return await service.ai_flags(session, user, report_id)


@admin.get("/appeals", response_model=S.AppealPage)
async def appeals(
    status: AppealStatus = AppealStatus.open,
    limit: int = Query(25, ge=1, le=50),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> S.AppealPage:
    return S.AppealPage(items=await service.appeals(session, user, status.value, limit))


@admin.post("/appeals/{appeal_id}/decide", response_model=S.AppealOut)
async def decide(
    appeal_id: uuid.UUID, body: S.AppealDecision, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> S.AppealOut:
    return await service.decide_appeal(session, user, appeal_id, body)


@admin.get("/corrections", response_model=S.CorrectionPage)
async def corrections(
    status: ReportStatus = ReportStatus.open,
    limit: int = Query(25, ge=1, le=50),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> S.CorrectionPage:
    return S.CorrectionPage(items=await service.corrections(session, user, status.value, limit))


@admin.post("/corrections/{correction_id}/decide", status_code=204)
async def decide_correction(
    correction_id: uuid.UUID,
    body: S.CorrectionDecision,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decide_correction(session, user, correction_id, body.accept)


@admin.get("/users", response_model=S.UserPage)
async def users(
    q: str | None = Query(default=None, max_length=40),
    status: str | None = Query(default=None, pattern="^(active|suspended)$"),
    limit: int = Query(25, ge=1, le=50),
    offset: int = Query(0, ge=0, le=5000),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> S.UserPage:
    return S.UserPage(items=await service.list_users(session, user, q, status, limit, offset))


@admin.post("/users/{user_id}/status", response_model=S.AdminUser)
async def user_status(
    user_id: uuid.UUID, body: S.UserStatusIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> S.AdminUser:
    return await service.set_user_status(session, user, user_id, body)


@admin.put("/users/{user_id}/role", status_code=204)
async def user_role(
    user_id: uuid.UUID, body: S.RoleIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> None:
    await service.set_role(session, user, user_id, body)


@admin.post("/users/{user_id}/export")
async def export_for_user(
    user_id: uuid.UUID,
    body: S.DataRequestIn,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Access request made on someone's behalf. Support admin or super admin; the reason is audit-logged."""
    await rate_limit.hit(f"rl:admin-export:{user.id}", limit=30, window_seconds=86400)
    data = await service.export_for_user(session, user, user_id, body, client_ip(request))
    return Response(
        json.dumps(data, ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="nagrik-user-data.json"', "Cache-Control": "no-store"},
    )


@admin.post("/users/{user_id}/erase", status_code=204)
async def erase_for_user(
    user_id: uuid.UUID,
    body: S.EraseRequestIn,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> None:
    """Erasure request made on someone's behalf. Super admin only; cannot target staff or yourself."""
    await rate_limit.hit(f"rl:admin-erase:{user.id}", limit=10, window_seconds=86400)
    await service.erase_for_user(session, store, user, user_id, body, client_ip(request))


@admin.get("/audit", response_model=S.AuditPage)
async def audit(
    action: str | None = Query(default=None, max_length=40),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> S.AuditPage:
    return S.AuditPage(items=await service.audit_log(session, user, action, limit, offset))
