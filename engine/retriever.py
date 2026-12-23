"""
Retriever helper — shared by all three engines.

Handles the retrieve-from-both-collections pattern so each engine
doesn't duplicate this logic.
"""
from __future__ import annotations

import logging

from typing import Optional

logger = logging.getLogger("RETRIEVER")


async def retrieve_with_filter(
    store,
    question:   str,
    company_id: str,
    year_range: Optional[list[int]] = None,
    sections:   Optional[list[str]] = None,
    text_top_k: int = 40,
    table_top_k: int = 20,
) -> list[dict]:
    """
    Retrieves from both text and table collections, merges deduped results.
    """
    text_candidates = await store.search(
        question, company_id, "text",
        year_range=year_range, sections=sections, top_k=text_top_k,
    )
    table_candidates = await store.search(
        question, company_id, "table",
        year_range=year_range, top_k=table_top_k,
    )

    # Deduplicate by chunk_id in case same chunk appears in both collections
    seen: set[str] = set()
    merged: list[dict] = []
    for chunk in text_candidates + table_candidates:
        cid = chunk.get("chunk_id", "")
        if cid not in seen:
            seen.add(cid)
            merged.append(chunk)

    logger.info(
        "[RETRIEVER] company=%s year=%s sections=%s → %d text + %d table = %d unique",
        company_id, year_range, sections,
        len(text_candidates), len(table_candidates), len(merged),
    )
    return merged
