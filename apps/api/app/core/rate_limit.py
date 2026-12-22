from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.errors import AppError

_client: Redis | None = None


def get_redis() -> Redis:
    global _client
    if _client is None:
        _client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    return _client


async def hit(key: str, limit: int, window_seconds: int, *, redis: Redis | None = None) -> None:
    """Fixed-window counter. Raises 429 over the limit. Fails CLOSED (503) if Redis is down:
    for OTP endpoints, allowing unlimited SMS sends is worse than a brief outage."""
    r = redis or get_redis()
    try:
        async with r.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = await pipe.execute()
    except Exception as exc:  # noqa: BLE001
        raise AppError("rate_limiter_unavailable", "Please try again shortly", 503) from exc
    if count > limit:
        raise AppError("rate_limited", "Too many attempts. Please wait and try again.", 429)
