"""
FastAPI dependency providers shared across all routes.
"""
from __future__ import annotations

import os

from openai import AsyncOpenAI

from engine.intent_classifier import IntentClassifier
from engine.reranker           import CohereReranker
from store.postgres_store      import get_session  # noqa: F401  (re-exported)
from store.qdrant_store        import QdrantStore
from store.redis_cache         import EmbeddingCache

# Singletons (created once per worker process)
_openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
_reranker      = CohereReranker()
_embed_cache   = EmbeddingCache()


def get_openai() -> AsyncOpenAI:
    return _openai_client


def get_reranker() -> CohereReranker:
    return _reranker


def get_qdrant() -> QdrantStore:
    return QdrantStore(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        openai_client=_openai_client,
    )


def get_classifier() -> IntentClassifier:
    return IntentClassifier(_openai_client)


def get_embed_cache() -> EmbeddingCache:
    return _embed_cache
