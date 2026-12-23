"""
Pivot Engine — strategic shift detection.

Examples:
  "Identify the year Amazon shifted from retail to cloud"
  "When did Apple pivot its revenue mix from hardware to services?"

Strategy:
  1. Search CEO letters + MD&A + business sections (language signals)
  2. Also fetch revenue table chunks (quantitative proof of pivot)
  3. Sort by year for chronological narrative
  4. Claude identifies exact year using both qualitative + quantitative evidence
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

from engine.reranker    import CohereReranker
from engine.synthesizer import stream_claude_answer

logger = logging.getLogger("PIVOT_ENGINE")

SYSTEM_PROMPT = """\
You are a corporate strategy analyst specializing in strategic pivot detection.
To identify a strategic pivot, look for CONVERGENT EVIDENCE:
1. **Language shifts** in CEO letters across years (new emphasis, new terminology, new priorities)
2. **Revenue segment mix** changes in financial tables (% share shifting across business units)
3. **Capital allocation** changes in MD&A (R&D, acquisitions, capex redirected to new segment)
4. Identify the EXACT year(s) the shift FIRST becomes visible — not when it's complete
5. Distinguish stated intentions (CEO letter) from realized results (financial tables)
Cite every piece of evidence as [Source N] including the year, section, and page number.
End with a **Timeline of the Pivot** showing: Year | Signal Type | Evidence."""

PIVOT_SECTIONS = ["ceo_letter", "mda", "business"]


class PivotEngine:
    def __init__(
        self,
        qdrant_store,
        intent:   dict,
        reranker: CohereReranker,
    ) -> None:
        self.store    = qdrant_store
        self.intent   = intent
        self.reranker = reranker

    async def stream(self, question: str, company_id: str) -> AsyncIterator[str]:
        year_range = self.intent.get("year_range")
        all_candidates: list[dict] = []

        # Fetch narrative sections for language-shift signals
        for section in PIVOT_SECTIONS:
            chunks = await self.store.search(
                question, company_id, "text",
                year_range=year_range, sections=[section], top_k=15,
            )
            all_candidates.extend(chunks)

        # Fetch revenue table chunks for quantitative pivot evidence
        table_chunks = await self.store.search(
            f"{question} revenue breakdown segment mix",
            company_id, "table",
            year_range=year_range, top_k=15,
        )
        all_candidates.extend(table_chunks)

        reranked = await self.reranker.rerank(question, all_candidates, top_n=14)

        # Sort chronologically — pivots are detected by year-over-year change
        reranked.sort(key=lambda x: x["metadata"].get("fiscal_year", 9999))

        logger.info(
            "[PIVOT] company=%s years=%s → %d final chunks",
            company_id, year_range, len(reranked),
        )

        async for event in stream_claude_answer(question, reranked, SYSTEM_PROMPT):
            yield event
