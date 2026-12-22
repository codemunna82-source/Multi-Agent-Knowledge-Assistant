"""Inspect and sanitise an uploaded file. Never trusts the client's declared type or filename.

Images are decoded and RE-ENCODED, which drops EXIF (GPS!), embedded payloads and polyglot tricks; only the re-encoded copy is
ever served. Videos are checked by container signature and size here; transcoding and AV scanning at scale arrive with the
phase 12 pipeline (MediaConvert + ClamAV), so video stays behind the same `clean` gate.
"""

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

# Pillow's default limit warns instead of failing; make it a hard error well under anything that could exhaust memory.
Image.MAX_IMAGE_PIXELS = 40_000_000

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_EDGE = 2048

IMAGE_MIMES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
VIDEO_MIMES = {"video/mp4", "video/webm"}
ALLOWED_MIMES = set(IMAGE_MIMES) | VIDEO_MIMES
EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "video/mp4": "mp4", "video/webm": "webm"}


@dataclass
class Outcome:
    status: str  # clean | infected | rejected
    reason: str | None = None
    detected_mime: str | None = None
    width: int | None = None
    height: int | None = None
    data: bytes | None = None  # the bytes that will be served (re-encoded for images)
    exif_stripped: bool = False


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp":
        return "video/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


def inspect(data: bytes, declared_mime: str) -> Outcome:
    if declared_mime not in ALLOWED_MIMES:
        return Outcome("rejected", "type_not_allowed")
    is_image = declared_mime in IMAGE_MIMES
    if len(data) == 0:
        return Outcome("rejected", "empty_file")
    if len(data) > (MAX_IMAGE_BYTES if is_image else MAX_VIDEO_BYTES):
        return Outcome("rejected", "too_large")
    if EICAR in data:
        return Outcome("infected", "malware_signature")
    detected = sniff(data)
    if detected is None or detected != declared_mime:
        return Outcome("rejected", "content_does_not_match_type", detected_mime=detected)
    if not is_image:
        return Outcome("clean", detected_mime=detected, data=data)
    try:
        # Pillow only WARNS between 1x and 2x the pixel limit; treat that as a hard failure too.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)  # honour rotation, then discard the tag
            if max(img.size) > MAX_EDGE:
                img.thumbnail((MAX_EDGE, MAX_EDGE))
            fmt = IMAGE_MIMES[declared_mime]
            if fmt == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            out = io.BytesIO()
            # Saving without exif/icc/info arguments writes a fresh file with no metadata.
            img.save(out, format=fmt, **({"quality": 85, "optimize": True} if fmt == "JPEG" else {}))
            return Outcome(
                "clean", detected_mime=detected, width=img.width, height=img.height, data=out.getvalue(), exif_stripped=True
            )
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        return Outcome("rejected", "image_too_large_pixels", detected_mime=detected)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        return Outcome("rejected", "corrupt_image", detected_mime=detected)
