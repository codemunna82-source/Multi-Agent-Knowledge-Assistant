import asyncio
import contextlib
import json

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.core import rate_limit
from app.core.deps import current_user
from app.core.rate_limit import get_redis
from app.db.models import User
from app.db.models.enums import UserStatus
from app.db.session import get_session
from app.modules.realtime import hub

router = APIRouter(tags=["realtime"])

MAX_SOCKETS_PER_USER = 5
PING_SECONDS = 25


class TicketOut(BaseModel):
    ticket: str
    expires_in: int = hub.TICKET_TTL


@router.post("/ws/ticket", response_model=TicketOut)
async def ticket(user: User = Depends(current_user)) -> TicketOut:
    await rate_limit.hit(f"rl:ws-ticket:{user.id}", limit=60, window_seconds=3600)
    return TicketOut(ticket=await hub.make_ticket(user.id))


@router.websocket("/ws")
async def live(ws: WebSocket, ticket: str = "") -> None:
    user_id = await hub.redeem_ticket(ticket) if ticket else None
    if user_id is None:
        await ws.close(code=4401)
        return
    user = None
    factory = ws.app.dependency_overrides.get(get_session, get_session)  # short-lived: not held while the socket is open
    async for s in factory():  # the account must still be active when the socket opens
        user = await s.get(User, user_id)
    if user is None or user.status != UserStatus.active:
        await ws.close(code=4401)
        return
    r = get_redis()
    counter = f"ws:open:{user_id}"
    if await r.incr(counter) > MAX_SOCKETS_PER_USER:
        await r.decr(counter)
        await ws.close(code=4429)
        return
    await r.expire(counter, 3600)
    await ws.accept()
    pubsub = r.pubsub()
    await pubsub.subscribe(hub.user_channel(user_id), hub.BROADCAST)

    async def pump() -> None:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=PING_SECONDS)
            await ws.send_text(msg["data"] if msg else json.dumps({"type": "ping"}))

    async def listen() -> None:
        while True:  # the client sends nothing meaningful; reading detects a closed connection
            await ws.receive_text()

    tasks = [asyncio.create_task(pump()), asyncio.create_task(listen())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
        with contextlib.suppress(Exception):
            await pubsub.aclose()
        with contextlib.suppress(Exception):
            await r.decr(counter)
        with contextlib.suppress(WebSocketDisconnect, RuntimeError):
            await ws.close()
