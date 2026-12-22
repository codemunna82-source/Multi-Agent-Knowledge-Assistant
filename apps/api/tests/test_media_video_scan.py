# ruff: noqa: ASYNC221  (the test helpers run ffmpeg synchronously on purpose)
import asyncio
import shutil
import struct
import subprocess

import pytest

from app.core.config import get_settings
from app.modules.media import processing, scan, video


@pytest.fixture
def settings_override():
    s = get_settings()
    saved = (s.scan_backend, s.clamav_host, s.clamav_port, s.video_backend)
    yield s
    s.scan_backend, s.clamav_host, s.clamav_port, s.video_backend = saved


async def fake_clamd(reply: bytes):
    """A tiny server that speaks enough of clamd's INSTREAM protocol to test the client."""
    got = {}

    async def handle(r, w):
        assert await r.readexactly(10) == b"zINSTREAM\0"
        body = b""
        while True:
            (n,) = struct.unpack("!I", await r.readexactly(4))
            if n == 0:
                break
            body += await r.readexactly(n)
        got["body"] = body
        w.write(reply)
        await w.drain()
        w.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], got


async def test_clamav_client_reports_clean_infected_and_fails_closed(settings_override):
    s = settings_override
    assert await scan.scan(b"anything") == "clean"  # off by default
    s.scan_backend, s.clamav_host = "clamav", "127.0.0.1"
    for reply, expect in [
        (b"stream: OK\0", "clean"),
        (b"stream: Eicar-Signature FOUND\0", "infected"),
        (b"INSTREAM size limit exceeded. ERROR\0", "error"),
    ]:
        server, port, got = await fake_clamd(reply)
        s.clamav_port = port
        payload = b"x" * 200_000  # more than one chunk
        assert await scan.scan(payload) == expect
        assert got["body"] == payload
        server.close()
    s.clamav_port = 1  # nothing listens here
    assert await scan.scan(b"abc") == "error"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
@pytest.mark.filterwarnings("ignore")
async def test_videos_are_reencoded_stripped_and_limited(tmp_path):
    src = tmp_path / "in.webm"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1280x960:rate=10:duration=2", "-f", "lavfi", "-i", "sine=duration=2",
         "-metadata", "location=+28.6139+077.2090/", "-metadata", "title=secret place", "-c:v", "libvpx", "-c:a", "libvorbis", "-shortest", str(src)],
        check=True,
    )  # fmt: skip
    r = await video.transcode(src.read_bytes(), ".webm")
    assert r.ok and r.height == 720 and r.width == 960  # scaled down, aspect kept
    out = tmp_path / "out.mp4"
    out.write_bytes(r.data)
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(out)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "mov,mp4" in info and "h264" in info and "aac" in info
    assert "secret place" not in info and "28.6139" not in info  # metadata is gone

    long = tmp_path / "long.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=5:duration=70", "-c:v", "libx264", str(long)],
        check=True,
    )
    assert (await video.transcode(long.read_bytes(), ".mp4")).reason == "video_too_long"
    assert (await video.transcode(processing.EICAR + b"not a video" * 50, ".mp4")).reason == "corrupt_video"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
async def test_upload_pipeline_serves_the_reencoded_mp4(client, sms, settings_override, tmp_path):
    from tests.conftest import new_phone_user, upload_media

    settings_override.video_backend = "ffmpeg"
    src = tmp_path / "clip.webm"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=1", "-c:v", "libvpx", str(src)],
        check=True,
    )
    u = await new_phone_user(client, sms)
    done = await upload_media(client, u["headers"], src.read_bytes(), "video/webm")
    assert done["status"] == "clean", done
    served = await client.get(f"/api/v1/media/{done['id']}/file", headers=u["headers"])
    assert served.status_code == 200 and served.headers["content-type"].startswith("video/mp4")
    assert served.content[4:8] == b"ftyp"
    bad = await upload_media(client, u["headers"], b"\x1a\x45\xdf\xa3" + b"junk" * 100, "video/webm")
    assert bad["status"] == "rejected"
