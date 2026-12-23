"""
Embedder — OpenAI text-embedding-3-large with Redis cache.

Skips re-embedding chunks whose text hash already exists in Redis.
Batch size: 50 (OpenAI limit is 2048 inputs, but 50 keeps latency tight).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional, Union

from openai import AsyncOpenAI

if TYPE_CHECKING:
    from store.redis_cache import EmbeddingCache
    from ingestion.chunker import Chunk

logger = logging.getLogger("EMBEDDER")

EMBED_MODEL = "text-embedding-3-large"
BATCH_SIZE  = 50


class Embedder:
    def __init__(
        self,
        openai_client: AsyncOpenAI,
        cache: Optional["EmbeddingCache"] = None,
    ) -> None:
        self.client = openai_client
        self.cache  = cache

    async def embed_chunks(self, chunks: list["Chunk"]) -> list[list[float]]:
        """
        Return embeddings in the same order as input chunks.
        Uses Redis cache to skip chunks already embedded.
        """
        vectors: list[Optional[list[float]]] = [None] * len(chunks)
        to_embed: list[tuple[int, "Chunk"]] = []

        # Cache lookup
        for i, chunk in enumerate(chunks):
            if self.cache:
                cached = await self.cache.get(chunk.text)
                if cached:
                    vectors[i] = cached

            if vectors[i] is None:
                to_embed.append((i, chunk))

        logger.info(
            "Embedding %d chunks (%d cache hits)",
            len(to_embed), len(chunks) - len(to_embed),
        )

        # Batch embed remaining
        for batch_start in range(0, len(to_embed), BATCH_SIZE):
            batch = to_embed[batch_start : batch_start + BATCH_SIZE]
            texts = [chunk.text for _, chunk in batch]

            resp = await self.client.embeddings.create(
                model=EMBED_MODEL,
                input=texts,
                dimensions=1536,
            )

            for (orig_idx, chunk), emb_obj in zip(batch, resp.data):
                vec = emb_obj.embedding
                vectors[orig_idx] = vec
                if self.cache:
                    await self.cache.set(chunk.text, vec)

        return [v for v in vectors if v is not None]
