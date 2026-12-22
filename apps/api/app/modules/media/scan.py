"""Malware scan of uploads with ClamAV (clamd), over its plain TCP INSTREAM protocol. Nothing else is needed on the app side.

Fails closed: if the scanner is configured but cannot answer, the upload is rejected ("scan_unavailable") rather than published
unscanned. With CIVIC_SCAN_BACKEND=off (the default for local work) only the built-in EICAR test-signature check in
processing.inspect runs.
"""

import asyncio
import struct

from app.core.config import get_settings

CHUNK = 64 * 1024


async def scan(data: bytes) -> str:
    """Returns 'clean', 'infected' or 'error'."""
    s = get_settings()
    if s.scan_backend != "clamav":
        return "clean"
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(s.clamav_host, s.clamav_port), 5)
        try:
            writer.write(b"zINSTREAM\0")
            for i in range(0, len(data), CHUNK):
                chunk = data[i : i + CHUNK]
                writer.write(struct.pack("!I", len(chunk)) + chunk)
            writer.write(struct.pack("!I", 0))
            await writer.drain()
            reply = (await asyncio.wait_for(reader.read(1024), 60)).rstrip(b"\0\n ").decode(errors="replace")
        finally:
            writer.close()
    except (OSError, TimeoutError):
        return "error"
    if reply.endswith("OK"):
        return "clean"
    if reply.endswith("FOUND"):
        return "infected"
    return "error"
