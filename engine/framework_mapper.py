"""
Framework Mapper — Specialized in mapping unstructured disclosures to 
standardized frameworks (SASB, GRI, ESG).
"""

import logging
import json
from typing import List, Dict, Any
from openai import AsyncOpenAI

logger = logging.getLogger("FRAMEWORK_MAPPER")

FRAMEWORK_SYSTEM_PROMPT = """\
You are a senior ESG Auditor specializing in SASB (Sustainability Accounting Standards Board) mapping.
Your goal is to identify specific disclosures in the provided text and map them to the closest SASB standard.

OUTPUT FORMAT:
Return a JSON object with a single key "mappings" containing an array of objects with these keys:
- "standard_id": The SASB code (e.g., EM-MM-120a.1) or "General"
- "topic": The ESG topic (e.g., Air Quality, Labor Practices)
- "disclosure": A 2-3 sentence summary of the finding from the document.
- "data_point": If a number exists, extract it (e.g., "4.2 metric tons").
- "citation": The source citation provided in the text (e.g., [Source 5]).

If no disclosure is found for a specific standard, do not include it.
Only report what is explicitly stated in the text.
"""

class FrameworkMapper:
    def __init__(self, qdrant_store, openai_client: AsyncOpenAI):
        self.store = qdrant_store
        self.client = openai_client

    async def map_to_sasb(self, company_id: str, fiscal_year: int) -> List[Dict[str, Any]]:
        """
        Retrieves ESG-related content and maps it to SASB frameworks.
        """
        # Search for broad ESG keywords
        esg_keywords = "environmental impact carbon emissions climate change diversity equity inclusion diversity labor practices human rights waste management energy consumption"
        
        candidates = await self.store.search(
            esg_keywords, 
            company_id, 
            "text", 
            year_range=[fiscal_year, fiscal_year],
            top_k=50
        )
        
        if not candidates:
            return []

        # Prepare context with original source indices for citation grounding
        context_blocks = []
        for i, c in enumerate(candidates):
            source_id = i + 1
            # FIX: Use 'text' key instead of 'content'
            text_val = c.get('text') or c.get('content') or ""
            if not text_val:
                continue
            context_blocks.append(f"[Source {source_id}]: {text_val}")

        full_context = "\n\n".join(context_blocks)

        try:
            response = await self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": FRAMEWORK_SYSTEM_PROMPT},
                    {"role": "user", "content": f"Map the following disclosures to SASB for {company_id} in {fiscal_year}:\n\n{full_context}"}
                ],
                response_format={"type": "json_object"}
            )
            
            raw_json = response.choices[0].message.content
            data = json.loads(raw_json)
            
            # Robust extraction of the list
            mappings = []
            if isinstance(data, dict):
                # Try common keys or find the first list in the dict
                mappings = data.get("mappings") or data.get("disclosures") or data.get("kpis") or []
                if not mappings:
                    # If it's a flat object (single disclosure), wrap it
                    if "standard_id" in data or "disclosure" in data:
                        mappings = [data]
                    else:
                        for v in data.values():
                            if isinstance(v, list):
                                mappings = v
                                break
            elif isinstance(data, list):
                mappings = data
            
            return mappings

        except Exception as e:
            logger.error(f"Framework mapping failed: {e}")
            return []
