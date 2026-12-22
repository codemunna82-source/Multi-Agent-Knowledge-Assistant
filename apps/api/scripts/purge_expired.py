"""Delete login records that can no longer be used. Run daily (EventBridge in production).

- OTP challenges: gone one day after they expire (consumed or not).
- Refresh tokens: gone seven days after they expire. Revoked-but-unexpired tokens are kept until then, because
  seeing a revoked token again is how token theft is detected.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import OtpChallenge, RefreshToken


async def purge(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    otp = await session.execute(delete(OtpChallenge).where(OtpChallenge.expires_at < now - timedelta(days=1)))
    tok = await session.execute(delete(RefreshToken).where(RefreshToken.expires_at < now - timedelta(days=7)))
    await session.commit()
    return {"otp_challenges": otp.rowcount, "refresh_tokens": tok.rowcount}


async def main() -> None:
    engine = create_async_engine(get_settings().database_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        print(await purge(session))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
