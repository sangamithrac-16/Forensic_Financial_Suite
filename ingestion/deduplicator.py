"""
Document deduplicator.

Computes SHA-256 of raw PDF bytes and checks against the documents table
(which has a UNIQUE constraint on doc_hash). If the doc already exists,
returns the existing record and raises DuplicateDocumentError so the upload
route can return 409 Conflict without triggering re-processing.

This prevents double-entries in the vector store that would degrade retrieval.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Optional

logger = logging.getLogger("DEDUPLICATOR")


class DuplicateDocumentError(Exception):
    """Raised when a PDF with the same SHA-256 hash was already indexed."""
    def __init__(self, doc_hash: str, existing_id: str) -> None:
        self.doc_hash    = doc_hash
        self.existing_id = existing_id
        super().__init__(
            f"Document with hash {doc_hash[:16]}… already indexed (id={existing_id})"
        )


def compute_hash(file_bytes: bytes) -> str:
    """Return SHA-256 hex digest of raw file bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


async def check_duplicate(doc_hash: str, db_session) -> Optional[str]:
    """
    Check if a document with this hash exists in the DB.
    Returns the existing document UUID string if found, else None.
    """
    from sqlalchemy import text

    result = await db_session.execute(
        text("SELECT id FROM documents WHERE doc_hash = :h LIMIT 1"),
        {"h": doc_hash},
    )
    row = result.fetchone()
    if row:
        existing_id = str(row[0])
        logger.warning(
            "Duplicate detected: hash=%s → existing doc_id=%s",
            doc_hash[:16], existing_id,
        )
        return existing_id
    return None
