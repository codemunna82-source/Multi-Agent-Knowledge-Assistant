"""The only place that talks to a model. Everything else depends on `AIBackend`, so tests use a fake and the app runs with AI off."""

import asyncio
import json
import logging
from typing import Protocol

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models.content import EMBED_DIM

log = logging.getLogger(__name__)


class AIBackend(Protocol):
    model_id: str

    async def complete(self, system: str, user: str, max_tokens: int = 500) -> str: ...
    async def embed(self, text: str) -> list[float]: ...


class BedrockBackend:
    def __init__(self) -> None:
        import boto3  # imported lazily so the app starts without AWS configured

        s = get_settings()
        self._rt = boto3.client("bedrock-runtime", region_name=s.aws_region)
        self.model_id = s.ai_model_id
        self._embed_id = s.ai_embed_model_id

    async def complete(self, system: str, user: str, max_tokens: int = 500) -> str:
        def call() -> str:
            r = self._rt.converse(
                modelId=self.model_id,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user}]}],
                inferenceConfig={"maxTokens": max_tokens, "temperature": 0},
            )
            return "".join(b.get("text", "") for b in r["output"]["message"]["content"])

        try:
            return await asyncio.to_thread(call)
        except Exception as exc:  # noqa: BLE001
            log.warning("bedrock converse failed: %s", type(exc).__name__)  # the exception text may echo user input
            raise AppError("ai_failed", "The AI service could not answer right now. Please try again.", 502) from exc

    async def embed(self, text: str) -> list[float]:
        def call() -> list[float]:
            body = json.dumps({"inputText": text, "dimensions": EMBED_DIM, "normalize": True})
            r = self._rt.invoke_model(
                modelId=self._embed_id, body=body, contentType="application/json", accept="application/json"
            )
            return json.loads(r["body"].read())["embedding"]

        try:
            return await asyncio.to_thread(call)
        except Exception as exc:  # noqa: BLE001
            log.warning("bedrock embed failed: %s", type(exc).__name__)
            raise AppError("ai_failed", "The AI service could not answer right now. Please try again.", 502) from exc


_override: AIBackend | None = None
_cached: AIBackend | None = None


def set_backend(b: AIBackend | None) -> None:
    """Tests and scripts only."""
    global _override
    _override = b


def get_backend() -> AIBackend | None:
    global _cached
    if _override is not None:
        return _override
    if get_settings().ai_backend != "bedrock":
        return None
    if _cached is None:
        _cached = BedrockBackend()
    return _cached


def require_backend() -> AIBackend:
    b = get_backend()
    if b is None:
        raise AppError("ai_unavailable", "AI features are not turned on", 503)
    return b
