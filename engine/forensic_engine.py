"""
Forensic Engine — Specialized investigative suite for corporate accountability.
Modes: Integrity (Promise vs Reality), Anomaly Detection, Sentiment Divergence.
"""

import logging
import json
from typing import List, Dict, Any, Optional
from openai import AsyncOpenAI
from engine.retriever import retrieve_with_filter

logger = logging.getLogger("FORENSIC_ENGINE")

FORENSIC_SYSTEM_PROMPT = """\
You are a senior Corporate Investigator and Forensic Auditor.
Your goal is to identify contradictions, anomalies, and broken promises in corporate filings.

MODES:
1. INTEGRITY: Compare past goals/promises with current results. Verify if "we will" became "we did".
2. ANOMALY: Identify significant shifts in "Risk Factor" or legal language between years.
3. DIVERGENCE: Contrast the tone of the CEO with the cold facts in the Financial Footnotes.

OUTPUT FORMAT:
Return a JSON object with:
- "findings": A list of specific evidence-based findings.
- "integrity_score": A score from 0-100 (100 = full alignment, 0 = pure contradiction).
- "anomalies": (Only for Anomaly mode) List of linguistic or risk shifts.
- "summary": A 2-3 sentence forensic synthesis.
"""

class ForensicEngine:
    def __init__(self, qdrant_store, openai_client: AsyncOpenAI):
        self.store = qdrant_store
        self.client = openai_client

    async def run_audit(self, company_id: str, mode: str, lens: str = "Finance") -> Dict[str, Any]:
        """Orchestrates the forensic audit based on the selected mode."""
        if mode == "integrity":
            return await self._audit_integrity(company_id, lens)
        elif mode == "anomaly":
            return await self._detect_anomalies(company_id)
        elif mode == "divergence":
            return await self._analyze_divergence(company_id)
        else:
            raise ValueError(f"Unknown forensic mode: {mode}")

    async def _audit_integrity(self, company_id: str, lens: str) -> Dict[str, Any]:
        """Promise vs Reality: Compare earliest year with latest year."""
        # 1. Get temporal bounds
        # For simplicity, we assume 2018 (Past) vs 2023 (Present) for this demonstration
        # In production, we would query the DB for the min/max years.
        past_year = 2018
        present_year = 2023
        
        # 2. Retrieve Past Promises
        sections_past = ["ceo_letter", "mda", "business"]
        if lens == "Environment": sections_past = ["ceo_letter", "esg"]
        
        past_chunks = await retrieve_with_filter(
            self.store, f"{lens} goals targets promises strategy roadmap", 
            company_id, year_range=[past_year, past_year], sections=sections_past,
            text_top_k=20
        )
        
        # 3. Retrieve Present Reality
        sections_present = ["financials", "mda", "esg"]
        present_chunks = await retrieve_with_filter(
            self.store, f"{lens} actual results achievements metrics performance", 
            company_id, year_range=[present_year, present_year], sections=sections_present,
            text_top_k=20
        )
        
        # 4. Synthesize
        context = f"--- PAST PROMISES ({past_year}) ---\n"
        context += "\n".join([c['text'] for c in past_chunks])
        context += f"\n\n--- PRESENT REALITY ({present_year}) ---\n"
        context += "\n".join([c['text'] for c in present_chunks])
        
        return await self._call_llm("integrity", context, f"Analyze the {lens} integrity of {company_id} comparing {past_year} to {present_year}.")

    async def _detect_anomalies(self, company_id: str) -> Dict[str, Any]:
        """Risk Factor Diffing: Compare most recent two years."""
        # Assume 2022 vs 2023
        y1, y2 = 2022, 2023
        
        chunks1 = await retrieve_with_filter(
            self.store, "Risk Factors items", company_id, 
            year_range=[y1, y1], sections=["risk_factors"], text_top_k=30
        )
        chunks2 = await retrieve_with_filter(
            self.store, "Risk Factors items", company_id, 
            year_range=[y2, y2], sections=["risk_factors"], text_top_k=30
        )
        
        context = f"--- RISK FACTORS {y1} ---\n"
        context += "\n".join([c['text'] for c in chunks1])
        context += f"\n\n--- RISK FACTORS {y2} ---\n"
        context += "\n".join([c['text'] for c in chunks2])
        
        return await self._call_llm("anomaly", context, f"Identify semantic anomalies and shifts in Risk Factor language between {y1} and {y2} for {company_id}.")

    async def _analyze_divergence(self, company_id: str) -> Dict[str, Any]:
        """Contrast CEO Letter with Financial Footnotes for the latest year (2023)."""
        year = 2023
        
        letter_chunks = await retrieve_with_filter(
            self.store, "CEO letter strategy vision optimism", company_id, 
            year_range=[year, year], sections=["ceo_letter"], text_top_k=20
        )
        footnote_chunks = await retrieve_with_filter(
            self.store, "Notes to financial statements risk litigation liquidity contingencies", company_id, 
            year_range=[year, year], sections=["footnotes"], text_top_k=30
        )
        
        context = f"--- CEO LETTER ({year}) ---\n"
        context += "\n".join([c['text'] for c in letter_chunks])
        context += f"\n\n--- FINANCIAL FOOTNOTES ({year}) ---\n"
        context += "\n".join([c['text'] for c in footnote_chunks])
        
        return await self._call_llm("divergence", context, f"Detect sentiment or factual divergence between the CEO's narrative and the technical footnotes for {company_id} in {year}.")

    async def _call_llm(self, mode: str, context: str, user_query: str) -> Dict[str, Any]:
        try:
            response = await self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": FORENSIC_SYSTEM_PROMPT},
                    {"role": "user", "content": f"Mode: {mode.upper()}\n{user_query}\n\nCONTEXT:\n{context}"}
                ],
                response_format={"type": "json_object"}
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            logger.error(f"Forensic audit failed: {e}")
            return {"findings": [], "integrity_score": 0, "summary": "Error: Detailed audit failed."}
