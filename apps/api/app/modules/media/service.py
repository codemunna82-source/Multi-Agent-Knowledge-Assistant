import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.storage import ObjectStore
from app.db.models import MediaAsset, Post
from app.db.models.enums import MediaKind, ModerationState, ScanStatus, Visibility
from app.modules.media import processing, scan, video

MAX_IMAGES_PER_POST = 4


async def create_upload(session: AsyncSession, store: ObjectStore, owner_id: uuid.UUID, mime: str, size: int):
    if mime not in processing.ALLOWED_MIMES:
        raise AppError(
            "type_not_allowed", "Only JPEG, PNG, WebP images and MP4 or WebM video are allowed", 422, {"mime_type": "Not allowed"}
        )
    is_image = mime in processing.IMAGE_MIMES
    limit = processing.MAX_IMAGE_BYTES if is_image else processing.MAX_VIDEO_BYTES
    if size <= 0 or size > limit:
        raise AppError("too_large", f"Files must be under {limit // (1024 * 1024)} MB", 422, {"size_bytes": "Too large"})
    media_id = uuid.uuid4()
    key = f"original/{owner_id.hex}/{media_id.hex}.{processing.EXT[mime]}"
    asset = MediaAsset(
        id=media_id,
        owner_id=owner_id,
        kind=MediaKind.image if is_image else MediaKind.video,
        s3_key=key,
        mime_type=mime,
        size_bytes=size,
    )
    session.add(asset)
    await session.commit()
    return asset, store.upload_target(str(media_id), key, mime, limit)


async def process(session: AsyncSession, store: ObjectStore, asset: MediaAsset) -> MediaAsset:
    """Idempotent: safe to run again from a queue retry."""
    if asset.scan_status != ScanStatus.pending:
        return asset
    data = await store.get(asset.s3_key)
    if data is None:
        raise AppError("upload_missing", "No file was uploaded for this item", 409)
    outcome = processing.inspect(data, asset.mime_type)
    if outcome.status == "clean":
        verdict = await scan.scan(data)
        if verdict != "clean":
            outcome = processing.Outcome(
                "infected" if verdict == "infected" else "rejected",
                "malware_signature" if verdict == "infected" else "scan_unavailable",
            )
    if outcome.status == "clean" and asset.mime_type in processing.VIDEO_MIMES and get_settings().video_backend == "ffmpeg":
        v = await video.transcode(data, "." + processing.EXT[asset.mime_type])
        if v.ok:
            outcome = processing.Outcome("clean", detected_mime="video/mp4", width=v.width, height=v.height, data=v.data)
        else:
            outcome = processing.Outcome("rejected", v.reason)
    asset.uploaded_at = datetime.now(UTC)
    asset.detected_mime = outcome.detected_mime
    asset.reject_reason = outcome.reason
    asset.scan_status = ScanStatus(outcome.status)
    if outcome.status == "clean" and outcome.data is not None:
        processed_key = asset.s3_key.replace("original/", "public/", 1)
        ext = processing.EXT.get(outcome.detected_mime or "")
        if ext and not processed_key.endswith("." + ext):
            processed_key = processed_key.rsplit(".", 1)[0] + "." + ext  # a re-encoded .webm is now an .mp4
        await store.put(processed_key, outcome.data, asset.detected_mime or asset.mime_type)
        asset.processed_key = processed_key
        asset.width, asset.height, asset.exif_stripped = outcome.width, outcome.height, outcome.exif_stripped
    # Original bytes are never kept once judged: they are the dangerous copy.
    await store.delete(asset.s3_key)
    await session.commit()
    return asset


def can_view(asset: MediaAsset, post: Post | None, viewer_id: uuid.UUID | None) -> bool:
    if asset.scan_status != ScanStatus.clean:
        return False
    if viewer_id is not None and viewer_id == asset.owner_id:
        return True
    return bool(
        post
        and post.visibility == Visibility.public
        and post.moderation_state == ModerationState.visible
        and post.deleted_at is None
    )


async def owned_clean_unattached(session: AsyncSession, owner_id: uuid.UUID, ids: list[uuid.UUID]) -> list[MediaAsset]:
    rows = list((await session.execute(select(MediaAsset).where(MediaAsset.id.in_(ids)))).scalars())
    by_id = {a.id: a for a in rows}
    out = []
    for i in ids:
        a = by_id.get(i)
        if a is None or a.owner_id != owner_id:
            raise AppError("invalid_media", "One of the attachments is not available", 422, {"media_ids": "Unknown attachment"})
        if a.scan_status != ScanStatus.clean:
            raise AppError(
                "media_not_ready", "An attachment is still being checked or was rejected", 422, {"media_ids": "Not ready"}
            )
        if a.post_id is not None:
            raise AppError("invalid_media", "An attachment is already used by another post", 422, {"media_ids": "Already used"})
        out.append(a)
    return out
