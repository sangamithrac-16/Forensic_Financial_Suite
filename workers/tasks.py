"""
Celery ingestion task — the full PDF processing pipeline.

Steps (each emits a progress update to Redis pub/sub):
  1. Extract pages via OCR router
  2. Chunk into 4-level hierarchy
  3. Ensure Qdrant collections exist
  4. Embed + upsert chunks
  5. Mark document as indexed in Postgres

Progress events are published to Redis channel `ingest:{doc_id}` so the
frontend can show a live pipeline progress bar.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from workers.celery_app import celery_app  # type: ignore

logger = logging.getLogger("CELERY_TASK")


def _publish_progress(redis_client, doc_id: str, step: str, pct: int, detail: str = "") -> None:
    """Push a progress event to Redis pub/sub channel."""
    try:
        msg = json.dumps({"step": step, "pct": pct, "detail": detail})
        redis_client.publish(f"ingest:{doc_id}", msg)
    except Exception as e:
        logger.debug("Progress publish failed: %s", e)


@celery_app.task(bind=True, name="ingest_document")
def ingest_document_task(
    self,
    doc_id:       str,
    pdf_path:     str,
    company_id:   str,
    company_name: str,
    fiscal_year:  int,
    filename:     str,
    doc_hash:     str,
) -> dict:
    """
    Synchronous Celery task that runs the async ingestion pipeline
    via asyncio.run().
    """
    return asyncio.run(
        _run_ingestion(
            task=self,
            doc_id=doc_id,
            pdf_path=pdf_path,
            company_id=company_id,
            company_name=company_name,
            fiscal_year=fiscal_year,
            filename=filename,
            doc_hash=doc_hash,
        )
    )


async def _run_ingestion(
    task,
    doc_id:       str,
    pdf_path:     str,
    company_id:   str,
    company_name: str,
    fiscal_year:  int,
    filename:     str,
    doc_hash:     str,
) -> dict:
    import redis as redis_sync
    from openai import AsyncOpenAI
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    import sys
    import os
    root_val = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root_val not in sys.path:
        sys.path.insert(0, root_val)

    from ingestion.pdf_extractor import extract_pdf      # type: ignore
    from ingestion.chunker       import HierarchicalChunker # type: ignore
    from store.qdrant_store      import QdrantStore       # type: ignore
    from store.redis_cache       import EmbeddingCache     # type: ignore

    redis_client   = redis_sync.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
    openai_client  = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    EmbeddingCache()
    qdrant         = QdrantStore(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        openai_client=openai_client,
    )

    db_engine = create_async_engine(
        os.getenv("DATABASE_URL", "postgresql+asyncpg://fis:fis@localhost:5432/fis_db"),
        echo=False,
    )

    doc_metadata = {
        "company_id":   company_id,
        "company_name": company_name,
        "fiscal_year":  fiscal_year,
        "doc_type":     "annual_report",
        "doc_hash":     doc_hash,
        "filename":     filename,
    }

    try:
        # ── Step 1: Update status → processing
        async with AsyncSession(db_engine) as db:
            await db.execute(
                text("UPDATE documents SET parse_status='processing' WHERE id=:id"),
                {"id": doc_id},
            )
            await db.commit()

        _publish_progress(redis_client, doc_id, "ocr", 10, "Extracting text from PDF…")

        # ── Step 2: OCR + table extraction
        logger.info("[TASK] Extracting %s", filename)
        pages = extract_pdf(pdf_path)
        page_count = len(pages)
        engines_used = list({p["engine_used"] for p in pages})

        _publish_progress(redis_client, doc_id, "ocr", 30,
                          f"{page_count} pages extracted via {engines_used}")

        # ── Step 3: Chunking
        _publish_progress(redis_client, doc_id, "chunk", 40, "Chunking into hierarchy…")
        chunker = HierarchicalChunker(doc_metadata)
        chunks  = chunker.chunk(pages)
        logger.info("[TASK] %d chunks created for %s %d", len(chunks), company_id, fiscal_year)

        _publish_progress(redis_client, doc_id, "chunk", 55,
                          f"{len(chunks)} chunks (L0–L3) created")

        # ── Step 4: Ensure Qdrant collections
        _publish_progress(redis_client, doc_id, "index", 60, "Preparing vector store…")
        await qdrant.ensure_collections(company_id)

        # ── Step 5: Embed + upsert
        _publish_progress(redis_client, doc_id, "index", 65, "Embedding and indexing…")
        await qdrant.index_chunks(chunks, company_id)

        _publish_progress(redis_client, doc_id, "index", 90, "Vectors indexed in Qdrant")

        # ── Step 6: Mark as indexed
        async with AsyncSession(db_engine) as db:
            await db.execute(
                text(
                    "UPDATE documents SET parse_status='indexed', chunk_count=:cc, "
                    "page_count=:pc, ocr_engine=:eng, indexed_at=NOW() WHERE id=:id"
                ),
                {
                    "id":  doc_id,
                    "cc":  len(chunks),
                    "pc":  page_count,
                    "eng": ",".join(engines_used),
                },
            )
            await db.commit()

        _publish_progress(redis_client, doc_id, "done", 100,
                          f"Indexed {len(chunks)} chunks from {page_count} pages")
        logger.info("[TASK] Ingestion complete: %s", doc_id)

        return {
            "doc_id":      doc_id,
            "status":      "indexed",
            "chunk_count": len(chunks),
            "page_count":  page_count,
            "ocr_engines": engines_used,
        }

    except Exception as exc:
        logger.error("[TASK] Ingestion failed for %s: %s", doc_id, exc, exc_info=True)
        _publish_progress(redis_client, doc_id, "error", 0, str(exc))

        async with AsyncSession(db_engine) as db:
            await db.execute(
                text("UPDATE documents SET parse_status='failed' WHERE id=:id"),
                {"id": doc_id},
            )
            await db.commit()

        raise
