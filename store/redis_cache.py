"""
Redis embedding cache.

Key  : emb:{sha256(text[:200])}
Value: JSON-serialised list[float]  (1536-dim)
TTL  : 30 days

This prevents re-embedding identical chunks when the same passage appears
across multiple company reports (e.g. boilerplate legal text).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os

from typing import Optional

import redis.asyncio as aioredis  # type: ignore

logger = logging.getLogger("REDIS_CACHE")

CACHE_TTL = 60 * 60 * 24 * 30  # 30 days in seconds


class EmbeddingCache:
    def __init__(self, redis_url: Optional[str] = None):
        url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        self._client = aioredis.from_url(url, decode_responses=True)

    def _key(self, text: str) -> str:
        digest = hashlib.sha256(text[:200].encode()).hexdigest()
        return f"emb:{digest}"

    async def get(self, text: str) -> Optional[list[float]]:
        try:
            raw = await self._client.get(self._key(text))
            if raw:
                return json.loads(raw)
        except Exception as e:
            logger.debug("Cache get failed: %s", e)
        return None

    async def set(self, text: str, embedding: list[float]) -> None:
        try:
            await self._client.setex(
                self._key(text),
                CACHE_TTL,
                json.dumps(embedding),
            )
        except Exception as e:
            logger.debug("Cache set failed: %s", e)

    async def ping(self) -> bool:
        try:
            return await self._client.ping()
        except Exception:
            return False
