"""Backfill embeddings for issues that have none. Safe to re-run: `python -m scripts.embed_issues`."""

import asyncio

from sqlalchemy import select

from app.db.models import Issue
from app.db.session import SessionLocal
from app.modules.ai import client, service


async def main() -> int:
    if client.get_backend() is None:
        print("AI is off (CIVIC_AI_BACKEND). Nothing to do.")
        return 0
    done = 0
    async with SessionLocal() as s:
        ids = (await s.execute(select(Issue.post_id).where(Issue.embedding.is_(None)))).scalars().all()
        for pid in ids:
            done += await service.embed_issue(s, pid)
    print(f"embedded {done} of {len(ids)} issues")
    return done


if __name__ == "__main__":
    asyncio.run(main())
