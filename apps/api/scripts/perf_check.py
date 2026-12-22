"""Times the main read endpoints against a seeded database (see docs/performance.md).

    CIVIC_DATABASE_URL=postgresql+asyncpg://.../civic_perf python -m scripts.perf_check

Runs in-process through the ASGI app, so it measures the API and the database, not the network.
"""

import asyncio
import statistics
import time

import httpx
from sqlalchemy import text

from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.main import create_app


async def main() -> None:
    async with SessionLocal() as s:
        state = (await s.execute(text("select id from locations where lgd_code='P-S5'"))).scalar_one()
        district = (await s.execute(text("select id from locations where lgd_code='P-DP-S5-1'"))).scalar_one()
        block = (
            await s.execute(text("select id from locations where level='block' and district_id=:d limit 1"), {"d": district})
        ).scalar_one()
        uid = (await s.execute(text("select user_id from user_profiles where username='perf77'"))).scalar_one()
        title = (await s.execute(text("select title from issues limit 1 offset 500"))).scalar_one()
    token, _ = create_access_token(uid, "citizen")
    h = {"Authorization": f"Bearer {token}"}
    cases = [
        ("explore feed (India)", "/api/v1/feed/explore", {}),
        ("state feed", f"/api/v1/feed/location/{state}", {}),
        ("district feed", f"/api/v1/feed/location/{district}", {}),
        ("block feed", f"/api/v1/feed/location/{block}", {}),
        ("home feed (signed in)", "/api/v1/feed/home", {}),
        ("following feed", "/api/v1/feed/following", {}),
        ("issues list, by category", "/api/v1/issues", {"category": "roads", "limit": 20}),
        ("issues list, in a district", "/api/v1/issues", {"location_id": str(district)}),
        ("similar issues (trigram)", "/api/v1/issues/similar", {"title": title, "location_id": str(district)}),
        ("trending issues, state, 24h", "/api/v1/trending", {"location_id": str(state), "window_hours": 24}),
        ("trending issues, India, 7d", "/api/v1/trending", {"window_hours": 168}),
        ("campaigns list", "/api/v1/campaigns", {}),
        ("place search", "/api/v1/geo/search", {"q": "Block 3"}),
    ]
    app = create_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers=h) as c:
        print(f"{'case':34} {'p50 ms':>8} {'p95 ms':>8} {'max ms':>8}  status")
        for name, path, q in cases:
            if "india" in name.lower() and "trending" in name:
                q = {**q, "location_id": str(await _india(c))}
            times, status = [], 0
            for i in range(25):
                t = time.perf_counter()
                r = await c.get(path, params=q)
                times.append((time.perf_counter() - t) * 1000)
                status = r.status_code
                if i == 0:
                    times.pop()  # first call warms the pool and caches; trending also computes once here
            times.sort()
            print(
                f"{name:34} {statistics.median(times):8.1f} {times[int(len(times) * 0.95) - 1]:8.1f} {times[-1]:8.1f}  {status}"
            )


async def _india(c: httpx.AsyncClient):
    async with SessionLocal() as s:
        return (await s.execute(text("select id from locations where level='country'"))).scalar_one()


if __name__ == "__main__":
    asyncio.run(main())
