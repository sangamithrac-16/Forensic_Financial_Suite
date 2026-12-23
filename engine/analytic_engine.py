"""
Analytic Engine — specialized in structured KPI extraction and mathematical modeling.
Converts RAG context into chart-ready JSON.
"""

import logging
import json
import re
from typing import List, Dict, Any, Optional
from openai import AsyncOpenAI

logger = logging.getLogger("ANALYTIC_ENGINE")

ANALYTICS_SYSTEM_PROMPT = """\
You are a precision Financial Data Extractor.
Your goal is to extract specific key performance indicators (KPIs) from the provided financial tables and text.

RULES:
1. Return a JSON object with a single key "kpis" containing an array of objects.
2. Each object in the array must have keys: "year" (int), "metric" (str), "key" (str), "value" (float), and "unit" (str).
3. "key" must be one of these EXACT slugs: 
   - "total_revenue"
   - "net_income"
   - "total_assets"
   - "total_liabilities"
   - "total_debt"
   - "total_equity"
4. If a value is in "billions", multiply by 1000 and return as "millions". 
5. Normalize all currency to "USD".
6. Use 0.0 only if the value is explicitly zero; otherwise, use null if missing.
7. Extract metrics for EVERY year provided in the context.

CRITICAL: 
- IGNORE Table of Contents, Index pages, and lists of "Items". 
- ONLY extract data from actual financial statement tables or narrative segments containing concrete dollar amounts.
- If you see multiple values for the same metric/year, use the one from the "Consolidated" statements.

METRICS TO SEARCH FOR:
- Total Revenue
- Net Income
- Total Assets
- Total Liabilities
- Total Debt (Short-term + Long-term)
- Total Equity
"""

class AnalyticEngine:
    def __init__(self, qdrant_store, openai_client: AsyncOpenAI):
        self.store = qdrant_store
        self.client = openai_client

    async def get_kpis(self, company_id: str, year_range: List[int]) -> List[Dict[str, Any]]:
        """
        Divide the year range into batches of 3 years to ensure context density and AI accuracy.
        """
        sorted_years = sorted(year_range)
        batches = [sorted_years[i:i + 3] for i in range(0, len(sorted_years), 3)]
        
        all_kpis = []
        for batch in batches:
            logger.info(f"Processing batch: {batch} for {company_id}")
            batch_kpis = await self._get_kpis_batch(company_id, batch)
            all_kpis.extend(batch_kpis)
            
        # Deduplicate by year and metric (favouring later batch if overlap occurs)
        unique_kpis = {}
        for k in all_kpis:
            uid = f"{k['year']}_{k['key']}"
            unique_kpis[uid] = k
            
        final_list = list(unique_kpis.values())
        
        # Finally, add calculated ratios on the entire aggregated set
        return self._add_calculations(final_list)

    async def _get_kpis_batch(self, company_id: str, years: List[int]) -> List[Dict[str, Any]]:
        """Core extraction logic for a single batch of years."""
        # 1. Targeted Search
        queries = [
            "Consolidated Statements of Earnings income revenue net loss",
            "Consolidated Balance Sheets assets liabilities debt equity"
        ]
        
        all_candidates = []
        y_filter = [min(years), max(years)] if len(years) > 1 else [years[0], years[0]]

        for query in queries:
            t_candidates = await self.store.search(
                query, company_id, "table", 
                year_range=y_filter, top_k=50
            )
            all_candidates.extend(t_candidates)
            
            if len(t_candidates) < 10:
                text_candidates = await self.store.search(
                    query, company_id, "text", 
                    year_range=y_filter, top_k=25
                )
                all_candidates.extend(text_candidates)

        if not all_candidates:
            return []

        # 2. Numerical Density Reranker
        def numeric_density(text: str) -> float:
            if not text: return 0.0
            numbers = re.findall(r'\d+[\d,.]*', text)
            num_chars = sum(len(n) for n in numbers)
            return num_chars / len(text)

        seen_ids = set()
        unique_candidates = []
        for c in all_candidates:
            cid = c.get('chunk_id')
            if cid not in seen_ids:
                unique_candidates.append(c)
                seen_ids.add(cid)

        unique_candidates.sort(key=lambda x: numeric_density(x['text']), reverse=True)
        top_candidates = unique_candidates[:40] # 40 high-density chunks per batch

        # 3. Build Batch Context
        context_blocks = []
        for c in top_candidates:
            year = c['metadata'].get('fiscal_year', 'Unknown')
            text_content = c['text']
            # Only include chunks with some minimum text to avoid garbage
            if len(text_content.strip()) > 50:
                context_blocks.append(f"--- YEAR: {year} ---\n{text_content}")

        full_context = "\n\n".join(context_blocks)
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": ANALYTICS_SYSTEM_PROMPT},
                    {"role": "user", "content": f"Extract the KPIs for years {years} from these tables:\n\n{full_context}"}
                ],
                response_format={"type": "json_object"}
            )
            
            data = json.loads(response.choices[0].message.content)
            kpis = []
            if isinstance(data, dict):
                # Check for direct KPI keys in case LLM returns a single flat object
                if "year" in data and "metric" in data:
                    kpis = [data]
                else:
                    kpis = data.get("kpis") or data.get("metrics") or []
                    if not kpis:
                        for v in data.values():
                            if isinstance(v, list):
                                kpis = v
                                break
            elif isinstance(data, list):
                kpis = data

            # Ensure only valid dicts make it out with mandatory keys
            clean_kpis = []
            for k in kpis:
                if not isinstance(k, dict): continue
                # Fallback slugification for the chart keys
                if 'key' not in k and 'metric' in k:
                    k['key'] = k['metric'].lower().replace(" ", "_").replace("-", "_")
                
                if 'key' in k and 'year' in k and 'value' in k:
                    try:
                        # Normalize types
                        k['year'] = int(float(k['year']))
                        v = k['value']
                        if v is None:
                            k['value'] = 0.0
                        else:
                            k['value'] = float(v)
                        clean_kpis.append(k)
                    except (ValueError, TypeError):
                        continue
                    
            return clean_kpis

        except Exception as e:
            logger.error(f"Batch extraction failed for {years}: {e}")
            return []

    def _add_calculations(self, kpis: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Adds calculated metrics like Debt-to-Equity."""
        # Group by year
        by_year = {}
        for k in kpis:
            y = k['year']
            if y not in by_year: by_year[y] = {}
            # Use the key as the internal lookup
            slug = k.get('key') or k['metric'].lower().replace(" ", "_")
            by_year[y][slug] = k['value']

        results = list(kpis)
        
        for year, val in by_year.items():
            # Use total_debt if available, otherwise fall back to total_liabilities to ensure consistency
            debt = val.get('total_debt')
            if debt is None:
                debt = val.get('total_liabilities')
                
            equity = val.get('total_equity')
            revenue = val.get('total_revenue')
            net_income = val.get('net_income')

            if debt is not None and equity is not None and equity != 0:
                results.append({
                    "year": year,
                    "metric": "Debt-to-Equity Ratio",
                    "key": "debt_to_equity",
                    "value": round(debt / equity, 2),
                    "unit": "ratio"
                })
            
            if net_income and revenue and revenue != 0:
                results.append({
                    "year": year,
                    "metric": "Net Margin",
                    "key": "net_margin",
                    "value": round((net_income / revenue) * 100, 2),
                    "unit": "percent"
                })

        return results
