"""Re-encode every uploaded video with ffmpeg. Like images, only the re-encoded copy is ever served.

Re-encoding drops metadata (GPS, device ids), embedded extra streams and malformed containers, and gives every phone one
format that plays everywhere: H.264 + AAC in MP4, at most 720p, 60 seconds, faststart so it starts playing before it finishes loading.
"""

import asyncio
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAX_SECONDS = 60
MAX_HEIGHT = 720
TIMEOUT_SECONDS = 180


@dataclass
class VideoResult:
    ok: bool
    reason: str | None = None
    data: bytes | None = None
    width: int | None = None
    height: int | None = None


async def _run(*cmd: str) -> tuple[int, bytes]:
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), TIMEOUT_SECONDS)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return -9, b""
    return proc.returncode or 0, out


async def probe(path: Path) -> dict | None:
    code, out = await _run(
        "ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-select_streams", "v:0", str(path)
    )
    if code != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


async def transcode(data: bytes, suffix: str) -> VideoResult:
    with tempfile.TemporaryDirectory(prefix="civic-video-") as tmp:
        src, dst = Path(tmp) / f"in{suffix}", Path(tmp) / "out.mp4"
        src.write_bytes(data)
        info = await probe(src)
        streams = (info or {}).get("streams") or []
        if not streams or streams[0].get("codec_type") != "video":
            return VideoResult(False, "corrupt_video")
        try:
            duration = float((info or {}).get("format", {}).get("duration") or streams[0].get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0
        if duration <= 0:
            return VideoResult(False, "corrupt_video")
        if duration > MAX_SECONDS + 0.5:
            return VideoResult(False, "video_too_long")
        code, _ = await _run(
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-map", "0:v:0", "-map", "0:a:0?",
            "-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn",
            "-vf", f"scale=-2:'min({MAX_HEIGHT},ih)',format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-profile:v", "main",
            "-c:a", "aac", "-b:a", "96k", "-ac", "2",
            "-t", str(MAX_SECONDS), "-movflags", "+faststart", str(dst),
        )  # fmt: skip
        if code != 0 or not dst.exists() or dst.stat().st_size == 0:
            return VideoResult(False, "corrupt_video")
        out = await probe(dst)
        v = ((out or {}).get("streams") or [{}])[0]
        return VideoResult(True, data=dst.read_bytes(), width=v.get("width"), height=v.get("height"))
