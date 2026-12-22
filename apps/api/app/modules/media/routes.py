import uuid

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.deps import current_user, optional_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import MediaAsset, Post, User
from app.db.models.enums import ScanStatus
from app.db.session import get_session
from app.modules.media import processing, service

router = APIRouter(prefix="/media", tags=["media"])


class UploadIn(BaseModel):
    mime_type: str = Field(max_length=100)
    size_bytes: int


class UploadOut(BaseModel):
    id: uuid.UUID
    upload_url: str
    method: str
    headers: dict[str, str]


class MediaOut(BaseModel):
    id: uuid.UUID
    kind: str
    status: str
    reject_reason: str | None = None
    width: int | None = None
    height: int | None = None
    url: str | None = None


def media_out(asset: MediaAsset, store: ObjectStore) -> MediaOut:
    clean = asset.scan_status == ScanStatus.clean and asset.processed_key
    return MediaOut(
        id=asset.id,
        kind=asset.kind.value,
        status=asset.scan_status.value,
        reject_reason=asset.reject_reason,
        width=asset.width,
        height=asset.height,
        url=store.public_url(str(asset.id), asset.processed_key) if clean else None,
    )


async def _own(session: AsyncSession, user: User, media_id: uuid.UUID) -> MediaAsset:
    asset = await session.get(MediaAsset, media_id)
    if asset is None or asset.owner_id != user.id:
        raise AppError("not_found", "Not found", 404)  # same answer for 'missing' and 'not yours'
    return asset


@router.post("/uploads", response_model=UploadOut, status_code=201)
async def start_upload(
    body: UploadIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> UploadOut:
    await rate_limit.hit(f"rl:media:{user.id}", limit=60, window_seconds=3600)
    asset, target = await service.create_upload(session, store, user.id, body.mime_type, body.size_bytes)
    return UploadOut(id=asset.id, upload_url=target.url, method=target.method, headers=target.headers or {})


@router.put("/{media_id}/content", status_code=204)
async def upload_content(
    media_id: uuid.UUID,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> None:
    """Local/dev upload target. In production the browser PUTs straight to S3 with a presigned URL."""
    asset = await _own(session, user, media_id)
    if asset.scan_status != ScanStatus.pending or asset.uploaded_at is not None:
        raise AppError("already_uploaded", "This upload has already been processed", 409)
    limit = processing.MAX_IMAGE_BYTES if asset.kind.value == "image" else processing.MAX_VIDEO_BYTES
    chunks, total = [], 0
    async for chunk in request.stream():  # stop reading as soon as the limit is crossed
        total += len(chunk)
        if total > min(limit, asset.size_bytes + 1024):
            raise AppError("too_large", "File is larger than declared", 413)
        chunks.append(chunk)
    await store.put(asset.s3_key, b"".join(chunks), asset.mime_type)


@router.post("/{media_id}/complete", response_model=MediaOut)
async def complete(
    media_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> MediaOut:
    asset = await _own(session, user, media_id)
    # Production hands this to the media worker (SQS); the function is the same and idempotent.
    asset = await service.process(session, store, asset)
    return media_out(asset, store)


@router.get("/{media_id}", response_model=MediaOut)
async def status(
    media_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> MediaOut:
    return media_out(await _own(session, user, media_id), store)


@router.get("/{media_id}/file")
async def file(
    media_id: uuid.UUID,
    viewer: User | None = Depends(optional_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> Response:
    """Local/dev file server. Serves only the sanitised copy, only when the viewer may see it."""
    asset = await session.get(MediaAsset, media_id)
    post = await session.get(Post, asset.post_id) if asset and asset.post_id else None
    if asset is None or not asset.processed_key or not service.can_view(asset, post, viewer.id if viewer else None):
        raise AppError("not_found", "Not found", 404)
    data = await store.get(asset.processed_key)
    if data is None:
        raise AppError("not_found", "Not found", 404)
    return Response(
        data,
        media_type=asset.detected_mime or "application/octet-stream",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, max-age=3600",
        },
    )
