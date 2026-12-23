"""
Intent classifier — routes queries to the correct engine.

Uses gpt-4o-mini (cheap + fast) for JSON-structured classification.
Extracts: intent_type, companies, year_range, metrics, sections.
Falls back to regex-based classification if the API call fails.
"""
from __future__ import annotations

import json
import logging
import re

from openai import AsyncOpenAI

logger = logging.getLogger("INTENT_CLASSIFIER")

CLASSIFICATION_PROMPT = """\
You are a financial query classifier. Analyze the query and return ONLY valid JSON with:
1. intent_type : one of [temporal, cross_entity, pivot_detection, metric_extraction, general]
2. companies   : list of company names mentioned (lowercase, e.g. ["apple", "microsoft"])
3. year_range  : [start_year, end_year] if mentioned, else null
4. metrics     : list of financial metrics (e.g. ["operating_margin", "revenue", "rd_spend"])
5. sections    : list from [risk_factors, mda, financials, ceo_letter, esg, footnotes, business]

Examples:
Query: "Trace Apple's operating margins from 2018 to 2023"
{"intent_type":"temporal","companies":["apple"],"year_range":[2018,2023],"metrics":["operating_margin"],"sections":["financials","mda"]}

Query: "Compare Microsoft vs Google R&D spend over the last 5 years"
{"intent_type":"cross_entity","companies":["microsoft","google"],"year_range":[2019,2024],"metrics":["rd_spend"],"sections":["financials"]}

Query: "When did Amazon shift its primary focus from retail to cloud?"
{"intent_type":"pivot_detection","companies":["amazon"],"year_range":null,"metrics":["revenue"],"sections":["ceo_letter","mda","business"]}

Query: "What were Apple's total assets in 2022?"
{"intent_type":"metric_extraction","companies":["apple"],"year_range":[2022,2022],"metrics":["total_assets"],"sections":["financials"]}
"""


class IntentClassifier:
    def __init__(self, openai_client: AsyncOpenAI) -> None:
        self.client = openai_client

    async def classify(self, question: str) -> dict:
        """Return intent dict. Falls back to regex if classification fails."""
        try:
            resp = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": CLASSIFICATION_PROMPT},
                    {"role": "user",   "content": f"Query: {question}"},
                ],
                temperature=0,
                max_tokens=300,
                response_format={"type": "json_object"},
            )
            intent = json.loads(resp.choices[0].message.content)
            logger.info("[INTENT] %s → %s", question[:60], intent.get("intent_type"))
        except Exception as e:
            logger.warning("LLM classification failed: %s — using regex fallback", e)
            intent = self._regex_fallback(question)

        # Normalise defaults
        intent.setdefault("intent_type", "general")
        intent.setdefault("companies",   [])
        intent.setdefault("year_range",  None)
        intent.setdefault("metrics",     [])
        intent.setdefault("sections",    [])

        return intent

    # ------------------------------------------------------------------
    def _regex_fallback(self, question: str) -> dict:
        q = question.lower()

        if any(w in q for w in ["trend", "from 20", "evolution", "over time", "history", "trace"]):
            intent_type = "temporal"
        elif any(w in q for w in ["compare", " vs ", "versus", "benchmark", "peer"]):
            intent_type = "cross_entity"
        elif any(w in q for w in ["pivot", "shift", "changed", "moved to", "transition"]):
            intent_type = "pivot_detection"
        else:
            intent_type = "general"

        years = sorted({int(y) for y in re.findall(r"\b(20\d{2})\b", question)})
        year_range = [min(years), max(years)] if len(years) >= 2 else None

        return {
            "intent_type": intent_type,
            "year_range":  year_range,
            "companies":   [],
            "metrics":     [],
            "sections":    [],
        }
