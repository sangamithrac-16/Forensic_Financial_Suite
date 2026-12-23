"""
Temporal Engine — handles year-range trend queries.

Examples:
  "Trace Apple's operating margins from 2018 to 2024"
  "Explain the narrative shifts in R&D spend during the 2020 pandemic"

Strategy:
  1. Retrieve text (MD&A, financials) + table chunks for the year range
  2. Rerank with Cohere
  3. Organize chunks by year for temporal prompting
  4. Stream Claude's year-by-year analysis with citations
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

from engine.retriever   import retrieve_with_filter
from engine.reranker    import CohereReranker
from engine.synthesizer import stream_claude_answer

logger = logging.getLogger("TEMPORAL_ENGINE")

SYSTEM_PROMPT = """\
You are a senior financial analyst specializing in temporal trend analysis.
When answering trend questions:
1. Start with a year-by-year **markdown data table** (Year | Value | YoY Change)
2. Write a trend narrative explaining what changed and WHY (macro events, strategy, competition)
3. Call out key inflection points explicitly (pandemic year, market downturns, product launches)
4. Use [Source N] citations for EVERY data point — never state a number without a source
5. End with **Key Takeaway**: one-paragraph synthesis of the overall trend arc
Never extrapolate or estimate — only cite numbers that appear in the provided sources."""


class TemporalEngine:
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
        sections   = self.intent.get("sections") or ["financials", "mda"]

        candidates = await retrieve_with_filter(
            self.store, question, company_id,
            year_range=year_range, sections=sections,
            text_top_k=40, table_top_k=20,
        )
        reranked = await self.reranker.rerank(question, candidates, top_n=12)

        # Sort chronologically so Claude sees years in order
        reranked.sort(key=lambda x: x["metadata"].get("fiscal_year", 9999))

        logger.info(
            "[TEMPORAL] company=%s years=%s → %d final chunks",
            company_id, year_range, len(reranked),
        )

        async for event in stream_claude_answer(question, reranked, SYSTEM_PROMPT):
            yield event
