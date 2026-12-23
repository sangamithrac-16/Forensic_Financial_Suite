"""
Cohere Rerank v3 — cross-encoder reranking.

Takes top-50 Qdrant candidates → returns top-N with precise relevance scores.
Gracefully falls back to vector scores if no API key is configured.
Using async wrapper because Cohere's Python client is synchronous.
"""
from __future__ import annotations

import asyncio
import logging
import os
import typing

logger = logging.getLogger("RERANKER")


class CohereReranker:
    def __init__(self) -> None:
        self._api_key = os.getenv("COHERE_API_KEY", "")
        self._client: typing.Any = None
        if self._api_key:
            try:
                import cohere  # type: ignore
                self._client = cohere.Client(api_key=self._api_key)
            except ImportError:
                logger.warning("cohere package not installed — reranking disabled")

    async def rerank(
        self,
        query: str,
        candidates: list[dict],
        top_n: int = 8,
    ) -> list[dict]:
        if not candidates:
            return []

        if not self._client or not self._api_key:
            logger.warning("No Cohere key — returning top-%d by vector score", top_n)
            return sorted(candidates, key=lambda x: x.get("score", 0), reverse=True)[:top_n]

        try:
            docs = [c["text"][:2_000] for c in candidates]

            # Run sync Cohere call in thread pool to avoid blocking the event loop
            loop    = asyncio.get_event_loop()
            results = await loop.run_in_executor(
                None,
                lambda: self._client.rerank(
                    model="rerank-english-v3.0",
                    query=query,
                    documents=docs,
                    top_n=top_n,
                ),
            )

            reranked = []
            for r in results.results:
                c = dict(candidates[r.index])
                c["rerank_score"] = r.relevance_score
                reranked.append(c)

            if reranked:
                logger.info(
                    "[RERANKER] %d → %d candidates (top=%.3f)",
                    len(candidates), len(reranked), reranked[0]["rerank_score"],
                )
            return reranked

        except Exception as e:
            logger.error("Reranking failed: %s — falling back to vector scores", e)
            return sorted(candidates, key=lambda x: x.get("score", 0), reverse=True)[:top_n]
