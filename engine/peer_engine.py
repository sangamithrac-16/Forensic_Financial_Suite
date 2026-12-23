"""
Peer Engine — cross-entity competitive benchmarking.

Examples:
  "Compare Apple vs Microsoft R&D spend 2019–2023"
  "Benchmark Google's operating margin against Meta over 5 years"

Strategy:
  1. Retrieve table + text chunks from EACH company's collection
  2. Merge and rerank with Cohere across all companies
  3. Stream Claude's side-by-side comparison with company-column table
"""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator

from engine.reranker    import CohereReranker
from engine.synthesizer import stream_claude_answer

logger = logging.getLogger("PEER_ENGINE")

SYSTEM_PROMPT = """\
You are a financial benchmarking analyst. For peer comparison queries:
1. Create a **comparison table** with companies as columns and years as rows
2. Identify which company LEADS on each metric and by what margin
3. Explain the key strategic or operational drivers behind each difference
4. Never compare without evidence — cite every figure as [Source N]
5. End with **Key Takeaway**: which company wins on this metric and why"""


class PeerEngine:
    def __init__(
        self,
        qdrant_store,
        intent:   dict,
        reranker: CohereReranker,
    ) -> None:
        self.store    = qdrant_store
        self.intent   = intent
        self.reranker = reranker

    async def stream(
        self,
        question:    str,
        company_ids: list[str],
    ) -> AsyncIterator[str]:
        year_range = self.intent.get("year_range")
        sections   = self.intent.get("sections") or ["financials", "mda"]

        # Fetch from all companies concurrently
        async def fetch_company(company_id: str) -> list[dict]:
            table_chunks = await self.store.search(
                question, company_id, "table",
                year_range=year_range, top_k=20,
            )
            text_chunks = await self.store.search(
                question, company_id, "text",
                year_range=year_range, sections=sections, top_k=15,
            )
            return table_chunks + text_chunks

        results = await asyncio.gather(*[fetch_company(cid) for cid in company_ids])
        all_candidates = [chunk for company_chunks in results for chunk in company_chunks]

        reranked = await self.reranker.rerank(question, all_candidates, top_n=14)

        logger.info(
            "[PEER] companies=%s years=%s → %d final chunks",
            company_ids, year_range, len(reranked),
        )

        async for event in stream_claude_answer(question, reranked, SYSTEM_PROMPT):
            yield event
