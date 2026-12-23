"""
GET /api/query/stream — SSE streaming query endpoint.

Flow:
  1. Classify intent (gpt-4o-mini)
  2. Emit {type:"intent"} event immediately
  3. Route to correct engine (temporal / peer / pivot / temporal as default)
  4. Stream Claude's answer token by token
  5. Log full Q&A to Postgres with latency
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_classifier, get_qdrant, get_reranker
from engine.intent_classifier import IntentClassifier
from engine.peer_engine       import PeerEngine
from engine.pivot_engine      import PivotEngine
from engine.reranker          import CohereReranker
from engine.temporal_engine   import TemporalEngine
from store.postgres_store     import get_session
from store.qdrant_store       import QdrantStore

logger = logging.getLogger("ROUTE_QUERY")
router = APIRouter()


# ── Industry Domain Map for Implicit Peer Selection ──
INDUSTRY_DOMAINS = {
    "tech_hardware": ["apple", "samsung", "amd", "intel", "nvidia"],
    "software_cloud": ["microsoft", "adobe", "salesforce", "oracle", "alphabet", "meta"],
    "ecommerce_retail": ["amazon", "walmart", "costco", "bestbuy", "ebay"],
    "apparel": ["nike", "puma", "adidas", "underarmour", "lululemon"],
    "beverages": ["cocacola", "pepsico", "kraftheinz", "generalmills"],
    "pharma_healthcare": ["johnson", "pfizer", "cvshealth", "merck", "abbvie"],
    "aerospace_defense": ["boeing", "lockheedmartin", "northropgrumman", "rtx"],
    "payment_finance": ["paypal", "block", "jpmorgan", "americanexpress", "visa", "mastercard"],
    "telecom": ["verizon", "att", "tmobile"],
    "gaming": ["activisionblizzard", "ea", "takedown"],
    "hospitality": ["mgmresorts", "marriott", "hilton"],
    "industrial": ["3m", "corning", "amcor", "caterpillar", "ge"],
    "automotive": ["tesla", "ford", "gm", "toyota", "honda"]
}

def get_implicit_peer(primary_company: str, active_companies: list[str]) -> str | None:
    primary_lower = primary_company.lower()
    for domain, companies_in_domain in INDUSTRY_DOMAINS.items():
        if primary_lower in companies_in_domain:
            # Find an active company in the same domain that IS NOT the primary company
            for candidate in companies_in_domain:
                if candidate != primary_lower and candidate in active_companies:
                    return candidate
    return None

@router.get("/stream")
async def stream_query(
    question:        str = Query(..., min_length=5, description="Natural language question"),
    company_id:      str = Query(..., description="Primary company slug"),
    peer_company_id: Optional[str] = Query(None, description="Second company for peer comparison"),
    year_start:      Optional[int] = Query(None, description="Override year range start"),
    year_end:        Optional[int] = Query(None, description="Override year range end"),
    session_id:      Optional[str] = Query(None, description="Session UUID for conversation history"),
    qdrant:     QdrantStore        = Depends(get_qdrant),
    classifier: IntentClassifier   = Depends(get_classifier),
    reranker:   CohereReranker     = Depends(get_reranker),
    db:         AsyncSession       = Depends(get_session),
):
    """SSE streaming endpoint — returns Server-Sent Events."""

    async def generate():
        start_time  = time.time()
        full_answer = ""
        sources     = []
        nonlocal peer_company_id

        # ── Step 1: Classify intent
        intent = await classifier.classify(question)
        if year_start and year_end:
            intent["year_range"] = [year_start, year_end]

        yield f"data: {json.dumps({'type': 'intent', 'intent': intent})}\n\n"
        logger.info("[QUERY] intent=%s companies=%s", intent["intent_type"], intent["companies"])

        # ── Step 2: Route to engine
        itype = intent["intent_type"]

        # If it's a cross_entity query but we lack a peer, attempt domain-based inference
        if itype == "cross_entity" and not peer_company_id:
            try:
                res = await db.execute(text("SELECT DISTINCT company_id FROM documents"))
                active_comps = [r[0].lower() for r in res.fetchall()]
                peer_company_id = get_implicit_peer(company_id, active_comps)
                if peer_company_id:
                    logger.info("[DOMAIN SYNC] Resolved implicit peer for '%s' -> '%s'", company_id, peer_company_id)
            except Exception as e:
                logger.warning("Failed to lookup active companies for implicit peer: %s", e)

        if itype == "cross_entity" and peer_company_id:
            engine = PeerEngine(qdrant, intent, reranker)
            stream = engine.stream(question, [company_id, peer_company_id])
        elif itype == "pivot_detection":
            engine = PivotEngine(qdrant, intent, reranker)
            stream = engine.stream(question, company_id)
        else:
            # temporal, metric_extraction, general → all use temporal engine
            engine = TemporalEngine(qdrant, intent, reranker)
            stream = engine.stream(question, company_id)


        # ── Step 3: Forward SSE events
        async for event in stream:
            yield event
            # Capture sources and tokens for Postgres logging
            if "data: " in event:
                try:
                    data = json.loads(event.split("data: ", 1)[1])
                    if data.get("type") == "sources":
                        sources = data.get("sources", [])
                    elif data.get("type") == "token":
                        full_answer += data.get("text", "")
                except Exception:
                    pass

        # ── Step 4: Log to Postgres
        latency_ms = int((time.time() - start_time) * 1000)
        if session_id and full_answer:
            try:
                await db.execute(
                    text(
                        """INSERT INTO queries
                           (id, session_id, question, answer, sources_json,
                            intent_type, engine_used, latency_ms, created_at)
                           VALUES (:id, :sid, :q, :a, :src::json, :it, :eu, :lat, NOW())"""
                    ),
                    {
                        "id":  str(uuid.uuid4()),
                        "sid": session_id,
                        "q":   question,
                        "a":   full_answer,
                        "src": json.dumps(sources),
                        "it":  intent["intent_type"],
                        "eu":  intent["intent_type"],
                        "lat": latency_ms,
                    },
                )
                await db.commit()
            except Exception as e:
                logger.warning("Failed to log query to Postgres: %s", e)

        logger.info("[QUERY] done in %dms, %d tokens", latency_ms, len(full_answer))

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no",
            "Connection":       "keep-alive",
        },
    )
