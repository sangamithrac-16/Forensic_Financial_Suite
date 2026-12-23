"""
GPT-4o streaming synthesizer.

SSE event sequence:
  1. {type:"intent", intent:{...}}    — classification result
  2. {type:"sources", sources:[...]}  — citation list (renders panel immediately)
  3. {type:"token",  text:"..."}      — streamed answer tokens
  4. {type:"done"}                    — stream complete
  5. {type:"chart_data", chart:{...}} — OPTIONAL: only emitted when the answer
                                        contains quantitative trends/comparisons

Every source includes company, year, section, page_number, bbox, chunk_id, score
so the frontend can render page-level citations and PDF highlights.
"""
from __future__ import annotations

import json
import logging
import os
from typing import AsyncIterator

from openai import AsyncOpenAI

logger = logging.getLogger("SYNTHESIZER")

_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))

MODEL = "gpt-4o"
MAX_TOK = 2500


async def stream_claude_answer(
    question:     str,
    chunks:       list[dict],
    system_prompt: str,
) -> AsyncIterator[str]:
    """
    Yields SSE-formatted strings.
    Caller should write these directly to a StreamingResponse.
    """
    # ── Build sources for the citation panel
    sources       = []
    context_parts = []

    for i, chunk in enumerate(chunks, 1):
        meta = chunk.get("metadata", {})
        sources.append({
            "index":       i,
            "company":     meta.get("company_name", "Unknown"),
            "company_id":  meta.get("company_id"),
            "year":        meta.get("fiscal_year"),
            "section":     meta.get("section"),
            "page":        meta.get("page_number"),    # explicit page for grounding
            "bbox":        meta.get("bbox"),           # explicit bbox for highlight
            "chunk_id":    chunk.get("chunk_id"),
            "score":       round(chunk.get("rerank_score", chunk.get("score", 0)), 3),
            "text_preview": chunk["text"][:200],
        })

        context_parts.append(
            f"[Source {i} | {meta.get('company_name')} | {meta.get('fiscal_year')} | "
            f"{meta.get('section')} | Page {meta.get('page_number')}]\n{chunk['text']}"
        )

    context = "\n\n---\n\n".join(context_parts)

    user_message = (
        f"Question: {question}\n\n"
        f"Sources from annual reports:\n\n{context}\n\n"
        "Instructions:\n"
        "- Cite every specific claim as [Source N]\n"
        "- For trend queries: include a markdown table with Year | Value | Change columns\n"
        "- For comparisons: include a side-by-side markdown comparison table\n"
        "- End with a '**Key Takeaway**' paragraph in bold\n"
        "- If a data point is not available in the sources, explicitly say "
        "'not available in provided sources'"
    )

    # Emit sources first so the frontend can render the citation panel immediately
    yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"

    full_answer = ""
    try:
        stream = await _client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            stream=True,
            max_tokens=MAX_TOK,
            temperature=0.1,
        )
        async for chunk in stream:
            token = chunk.choices[0].delta.content
            if token:
                full_answer += token
                yield f"data: {json.dumps({'type': 'token', 'text': token})}\n\n"
    except Exception as e:
        logger.error("OpenAI streaming failed: %s", e)
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
        return

    # ── Extract chart data BEFORE emitting done, so the SSE stream is still open
    if full_answer.strip():
        try:
            chart_response = await _client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a data extraction assistant. Analyze the provided financial answer and determine "
                            "whether it contains quantitative time-series or comparative numerical data suitable for a chart.\n\n"
                            "RULES:\n"
                            "1. If the answer contains year-over-year financial trends (revenue, income, debt, margins, ratios etc), "
                            "extract them as chart_type='line'.\n"
                            "2. If the answer compares two or more entities or metrics side-by-side with specific numbers, "
                            "extract as chart_type='bar'.\n"
                            "3. If the answer is PURELY narrative prose with NO specific numerical data points, "
                            "return {\"has_chart\": false}.\n"
                            "4. Each data point MUST have numeric x (year or category as string) and numeric y values.\n"
                            "5. Keep titles concise (< 60 chars).\n\n"
                            "OUTPUT FORMAT (strict JSON, no markdown):\n"
                            "{\"has_chart\": true, \"chart_type\": \"line\", \"title\": \"Apple Revenue Trend\", "
                            "\"y_label\": \"Revenue ($M)\", "
                            "\"series\": [{\"name\": \"Revenue\", \"data\": [{\"x\": \"2019\", \"y\": 260174}, {\"x\": \"2020\", \"y\": 274515}]}]}\n"
                            "OR if no chart needed: {\"has_chart\": false}"
                        )
                    },
                    {"role": "user", "content": f"Financial answer to analyze:\n\n{full_answer}"}
                ],
                response_format={"type": "json_object"},
                max_tokens=700,
                temperature=0,
            )
            chart_json = json.loads(chart_response.choices[0].message.content)
            if chart_json.get("has_chart"):
                yield f"data: {json.dumps({'type': 'chart_data', 'chart': chart_json})}\n\n"
        except Exception as e:
            logger.debug("Chart extraction skipped: %s", e)

    # ── Done must be LAST so frontend doesn't close the stream early
    yield f"data: {json.dumps({'type': 'done'})}\n\n"

