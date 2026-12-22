# ruff: noqa: ASYNC109, ASYNC110
import asyncio
import json

import uvicorn
import websockets

from app.modules.realtime import hub
from tests.conftest import new_phone_user


async def serve(app):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    return server, task, f"ws://127.0.0.1:{port}/api/v1/ws"


async def next_event(ws, kind, timeout=5):
    async with asyncio.timeout(timeout):
        while True:
            msg = json.loads(await ws.recv())
            if msg["type"] == kind:
                return msg


async def test_notifications_and_trending_arrive_live_and_tickets_are_single_use(client, sms):
    alice = await new_phone_user(client, sms)
    bob = await new_phone_user(client, sms)
    server, task, url = await serve(client.app)
    try:
        # no ticket, junk ticket: refused
        for bad in (url, url + "?ticket=nope"):
            try:
                async with websockets.connect(bad) as ws:
                    await ws.recv()
                raise AssertionError("connected without a valid ticket")
            except websockets.exceptions.InvalidStatus as e:
                assert e.response.status_code == 403
        assert (await client.post("/api/v1/ws/ticket")).status_code == 401

        t = (await client.post("/api/v1/ws/ticket", headers=alice["headers"])).json()["ticket"]
        async with websockets.connect(f"{url}?ticket={t}") as ws:
            # a second use of the same ticket is refused
            try:
                async with websockets.connect(f"{url}?ticket={t}") as ws2:
                    await ws2.recv()
                raise AssertionError("ticket reused")
            except websockets.exceptions.InvalidStatus as e:
                assert e.response.status_code == 403  # refused before the handshake completes

            # bob follows alice -> alice gets a live notification pointer, bob gets nothing
            tb = (await client.post("/api/v1/ws/ticket", headers=bob["headers"])).json()["ticket"]
            async with websockets.connect(f"{url}?ticket={tb}") as wsb:
                r = await client.put(f"/api/v1/follows/user/{alice['username']}", headers=bob["headers"])
                assert r.status_code in (200, 204), r.text
                assert (await next_event(ws, "notification"))["type"] == "notification"
                try:
                    await next_event(wsb, "notification", timeout=0.7)
                    raise AssertionError("bob received alice's event")
                except TimeoutError:
                    pass
            await hub.publish(hub.BROADCAST, "trending")
            assert (await next_event(ws, "trending"))["type"] == "trending"
    finally:
        server.should_exit = True
        await task
