"""Usage: python -m scripts.compute_trends

Recomputes trending snapshots for India, every state and every district with posts, in both windows.
Run on a schedule (every 15 minutes). In production this is an EventBridge-scheduled ECS task (phase 12).
The API also recomputes a scope on demand when its snapshot is older than CIVIC_TREND_MAX_AGE_SECONDS.
"""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.modules.trending.service import compute_all


async def main() -> None:
    engine = create_async_engine(get_settings().database_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        n = await compute_all(session)
    await engine.dispose()
    print(f"computed {n} snapshots")


if __name__ == "__main__":
    asyncio.run(main())
