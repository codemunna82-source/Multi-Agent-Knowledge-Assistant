"""Live events over WebSockets. Redis pub/sub carries them between API servers, so any server can serve any socket.

Events are tiny pointers ("you have a new notification", "trending changed"), never content: the browser then asks the normal,
permission-checked API for the data. A missed event only means the page refreshes a little later, so publishing is best effort.
"""

import asyncio
import json
import logging
import secrets
import uuid

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.rate_limit import get_redis
from app.db.models import Notification

log = logging.getLogger("civic.realtime")

TICKET_TTL = 30
BROADCAST = "live:all"
_BACKGROUND: set[asyncio.Task] = set()


def user_channel(user_id: uuid.UUID | str) -> str:
    return f"live:user:{user_id}"


async def make_ticket(user_id: uuid.UUID) -> str:
    """One-time, 30-second ticket so the access token never travels in a WebSocket URL (URLs end up in logs)."""
    ticket = secrets.token_urlsafe(24)
    await get_redis().set(f"ws:ticket:{ticket}", str(user_id), ex=TICKET_TTL)
    return ticket


async def redeem_ticket(ticket: str) -> uuid.UUID | None:
    raw = await get_redis().getdel(f"ws:ticket:{ticket}")
    try:
        return uuid.UUID(raw) if raw else None
    except ValueError:
        return None


async def publish(channel: str, kind: str, **data: object) -> None:
    try:
        await get_redis().publish(channel, json.dumps({"type": kind, **data}))
    except Exception:  # noqa: BLE001
        log.warning("live event not published", exc_info=True)


def publish_soon(channel: str, kind: str, **data: object) -> None:
    """For code that runs inside a database commit hook (synchronous, but on the event loop)."""
    try:
        task = asyncio.get_running_loop().create_task(publish(channel, kind, **data))
    except RuntimeError:  # no running loop (scripts): nothing is listening anyway
        return
    _BACKGROUND.add(task)
    task.add_done_callback(_BACKGROUND.discard)


# ---- every new notification, wherever in the code it is created, reaches its owner's open pages after the commit
@event.listens_for(Session, "after_flush")
def _collect(session: Session, _ctx) -> None:
    owners = session.info.setdefault("live_notify", set())
    for obj in session.new:
        if isinstance(obj, Notification):
            owners.add(obj.user_id)


@event.listens_for(Session, "after_commit")
def _announce(session: Session) -> None:
    for user_id in session.info.pop("live_notify", ()):
        publish_soon(user_channel(user_id), "notification")


@event.listens_for(Session, "after_rollback")
def _forget(session: Session) -> None:
    session.info.pop("live_notify", None)
