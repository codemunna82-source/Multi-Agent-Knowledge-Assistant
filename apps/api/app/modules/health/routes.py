from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness: process is up. No dependencies touched."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(response: Response, session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Readiness: database reachable and PostGIS/pgvector present."""
    try:
        row = (
            await session.execute(text("select postgis_version(), (select extversion from pg_extension where extname='vector')"))
        ).one()
    except Exception:  # noqa: BLE001
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ok", "postgis": row[0].split()[0], "pgvector": row[1]}
