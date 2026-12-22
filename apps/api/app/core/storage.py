"""Object storage. Local disk for development and tests, S3 + CloudFront in production."""

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings

_KEY_RE = re.compile(r"^[a-z0-9/_.-]{1,200}$")


@dataclass
class UploadTarget:
    url: str
    method: str = "PUT"
    headers: dict[str, str] | None = None


class ObjectStore(Protocol):
    def upload_target(self, media_id: str, key: str, mime: str, max_bytes: int) -> UploadTarget: ...
    async def put(self, key: str, data: bytes, mime: str) -> None: ...
    async def get(self, key: str) -> bytes | None: ...
    async def size(self, key: str) -> int | None: ...
    async def delete(self, key: str) -> None: ...
    def public_url(self, media_id: str, key: str) -> str: ...


def _safe(key: str) -> str:
    if not _KEY_RE.match(key) or ".." in key:
        raise ValueError("unsafe storage key")
    return key


class LocalDiskStore:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        p = (self.root / _safe(key)).resolve()
        if not str(p).startswith(str(self.root.resolve())):
            raise ValueError("unsafe storage key")
        return p

    def upload_target(self, media_id: str, key: str, mime: str, max_bytes: int) -> UploadTarget:  # noqa: ARG002
        return UploadTarget(url=f"/api/v1/media/{media_id}/content", headers={"Content-Type": mime})

    async def put(self, key: str, data: bytes, mime: str) -> None:  # noqa: ARG002
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(p.write_bytes, data)

    async def get(self, key: str) -> bytes | None:
        p = self._path(key)
        return await asyncio.to_thread(p.read_bytes) if p.exists() else None

    async def size(self, key: str) -> int | None:
        p = self._path(key)
        return p.stat().st_size if p.exists() else None

    async def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def public_url(self, media_id: str, key: str) -> str:  # noqa: ARG002
        return f"/api/v1/media/{media_id}/file"


class S3Store:  # pragma: no cover  (needs AWS; exercised in the phase 12 staging run)
    def __init__(self, bucket: str, cdn_base: str) -> None:
        import boto3

        self.bucket, self.cdn_base = bucket, cdn_base.rstrip("/")
        self.client = boto3.client("s3")

    def upload_target(self, media_id: str, key: str, mime: str, max_bytes: int) -> UploadTarget:  # noqa: ARG002
        # Presigned PUT pins the content type. Size is re-checked after upload, before processing.
        url = self.client.generate_presigned_url(
            "put_object", Params={"Bucket": self.bucket, "Key": key, "ContentType": mime}, ExpiresIn=600
        )
        return UploadTarget(url=url, headers={"Content-Type": mime})

    async def put(self, key: str, data: bytes, mime: str) -> None:
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=mime,
            CacheControl="public, max-age=31536000, immutable",
        )

    async def get(self, key: str) -> bytes | None:
        try:
            obj = await asyncio.to_thread(self.client.get_object, Bucket=self.bucket, Key=key)
        except self.client.exceptions.NoSuchKey:
            return None
        return await asyncio.to_thread(obj["Body"].read)

    async def size(self, key: str) -> int | None:
        try:
            head = await asyncio.to_thread(self.client.head_object, Bucket=self.bucket, Key=key)
        except Exception:  # noqa: BLE001
            return None
        return int(head["ContentLength"])

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=key)

    def public_url(self, media_id: str, key: str) -> str:  # noqa: ARG002
        return f"{self.cdn_base}/{key}"


_store: ObjectStore | None = None


def get_store() -> ObjectStore:
    global _store
    if _store is None:
        s = get_settings()
        _store = S3Store(s.media_bucket, s.media_cdn_base) if s.media_backend == "s3" else LocalDiskStore(s.media_dir)
    return _store
