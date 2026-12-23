"""
Forensic Audit Routes — Handles deep investigations into corporate integrity.
"""

from fastapi import APIRouter, Depends, Query, HTTPException
from typing import Dict, Any, Optional
from openai import AsyncOpenAI

from engine.forensic_engine import ForensicEngine
from store.qdrant_store import QdrantStore

router = APIRouter()

@router.get("/{company_id}")
async def get_forensic_audit(
    company_id: str,
    mode: str = Query(..., description="forensic mode: integrity, anomaly, divergence"),
    lens: str = Query("Finance", description="Lens for the audit: Finance, Environment, Strategy"),
) -> Dict[str, Any]:
    """
    Triggers a forensic audit for a company.
    """
    import os
    from openai import AsyncOpenAI
    from store.qdrant_store import QdrantStore

    # 1. Setup Client & Store
    openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    qdrant = QdrantStore(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        openai_client=openai_client
    )

    engine = ForensicEngine(qdrant, openai_client)
    try:
        result = await engine.run_audit(company_id, mode, lens)
        return {
            "company_id": company_id,
            "mode": mode,
            "lens": lens,
            "audit_results": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
