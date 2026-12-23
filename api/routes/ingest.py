"""
POST /api/ingest — upload a PDF for processing.

Flow:
  1. Read file bytes → compute SHA-256 hash
  2. Dedup check (409 if already indexed)
  3. Save temp file to disk
  4. Create Document row in Postgres (status=pending)
  5. Dispatch Celery task (non-blocking)
  6. Return task_id so frontend can poll progress
"""
from __future__ import annotations

import os
import uuid
import logging
from pathlib import Path

import aiofiles
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ingestion.deduplicator import compute_hash, check_duplicate
from store.postgres_store import get_session

logger = logging.getLogger("ROUTE_INGEST")
router = APIRouter()

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/tmp/fis_uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("")
async def ingest_pdf(
    file:         UploadFile = File(..., description="Annual report PDF"),
    company_id:   str        = Form(..., description="Short slug: 'apple', 'msft'"),
    company_name: str        = Form(..., description="Full name: 'Apple Inc.'"),
    fiscal_year:  int        = Form(..., description="e.g. 2023"),
    db: AsyncSession         = Depends(get_session),
):
    """
    Upload a PDF annual report for ingestion into the knowledge graph.
    Returns 409 if the identical file was already ingested (SHA-256 dedup).
    """
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    raw_bytes = await file.read()
    doc_hash  = compute_hash(raw_bytes)

    # ── Deduplication check
    existing_id = await check_duplicate(doc_hash, db)
    if existing_id:
        return JSONResponse(
            status_code=409,
            content={
                "detail":      "Document already indexed — skipping re-ingestion.",
                "existing_id": existing_id,
                "doc_hash":    doc_hash[:16] + "…",
            },
        )

    # ── Save to disk for Celery worker to process
    doc_id   = str(uuid.uuid4())
    save_path = UPLOAD_DIR / f"{doc_id}.pdf"
    async with aiofiles.open(save_path, "wb") as f:
        await f.write(raw_bytes)

    # ── Create Document row (status: pending)
    await db.execute(
        text(
            """INSERT INTO documents
               (id, company_id, company_name, fiscal_year, filename, doc_hash,
                page_count, parse_status, created_at)
               VALUES (:id, :cid, :cname, :fy, :fn, :hash,
                       NULL, 'pending', NOW())"""
        ),
        {
            "id":    doc_id,
            "cid":   company_id,
            "cname": company_name,
            "fy":    fiscal_year,
            "fn":    file.filename,
            "hash":  doc_hash,
        },
    )
    await db.commit()

    # ── Dispatch Celery task
    try:
        from workers.tasks import ingest_document_task
        task = ingest_document_task.delay(
            doc_id       = doc_id,
            pdf_path     = str(save_path),
            company_id   = company_id,
            company_name = company_name,
            fiscal_year  = fiscal_year,
            filename     = file.filename or "upload.pdf",
            doc_hash     = doc_hash,
        )
        task_id = task.id
    except Exception as e:
        logger.warning("Celery unavailable — returning task_id only: %s", e)
        task_id = f"direct_{doc_id}"

    logger.info(
        "Ingestion queued: doc_id=%s company=%s year=%d task_id=%s",
        doc_id, company_id, fiscal_year, task_id,
    )

    return {
        "doc_id":   doc_id,
        "task_id":  task_id,
        "status":   "queued",
        "message":  f"PDF '{file.filename}' queued for ingestion.",
    }


@router.get("/status/{doc_id}")
async def ingest_status(
    doc_id: str,
    db: AsyncSession = Depends(get_session),
):
    """Poll ingestion status for a specific document."""
    result = await db.execute(
        text(
            "SELECT parse_status, chunk_count, ocr_engine, indexed_at "
            "FROM documents WHERE id = :id LIMIT 1"
        ),
        {"id": doc_id},
    )
    row = result.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {
        "doc_id":      doc_id,
        "status":      row[0],
        "chunk_count": row[1],
        "ocr_engine":  row[2],
        "indexed_at":  str(row[3]) if row[3] else None,
    }
