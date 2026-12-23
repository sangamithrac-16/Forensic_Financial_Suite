"""
GET /api/companies — list indexed companies with available fiscal years.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from store.postgres_store import get_session

router = APIRouter()


@router.get("")
async def list_companies(db: AsyncSession = Depends(get_session)):
    """Returns all companies with their indexed year ranges."""
    result = await db.execute(
        text(
            """
            SELECT company_id, company_name,
                   MIN(fiscal_year) AS year_min,
                   MAX(fiscal_year) AS year_max,
                   COUNT(*)         AS doc_count
            FROM documents
            WHERE parse_status = 'indexed'
            GROUP BY company_id, company_name
            ORDER BY company_name
            """
        )
    )
    rows = result.fetchall()
    return [
        {
            "company_id":   r[0],
            "company_name": r[1],
            "year_min":     r[2],
            "year_max":     r[3],
            "doc_count":    r[4],
        }
        for r in rows
    ]


@router.get("/{company_id}/years")
async def list_company_years(
    company_id: str,
    db: AsyncSession = Depends(get_session),
):
    """Returns available fiscal years for a specific company."""
    result = await db.execute(
        text(
            "SELECT fiscal_year, parse_status, chunk_count, filename "
            "FROM documents WHERE company_id = :cid ORDER BY fiscal_year"
        ),
        {"cid": company_id},
    )
    rows = result.fetchall()
    return {
        "company_id": company_id,
        "years": [
            {
                "fiscal_year":  r[0],
                "parse_status": r[1],
                "chunk_count":  r[2],
                "filename":     r[3],
            }
            for r in rows
        ],
    }


@router.get("/{company_id}/kpis")
async def get_company_kpis(
    company_id: str,
    refresh: bool = False,
    db: AsyncSession = Depends(get_session),
):
    """
    Extracts structured KPIs for a company over all its indexed years.
    Results are cached in Redis for 7 days to ensure consistency.
    Pass ?refresh=true to force a fresh extraction (bypasses cache).
    """
    import os, json
    from openai import AsyncOpenAI
    from store.qdrant_store import QdrantStore
    from store.redis_cache import EmbeddingCache
    from engine.analytic_engine import AnalyticEngine
    import redis.asyncio as aioredis

    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
    CACHE_KEY = f"kpis:{company_id}"
    CACHE_TTL = 60 * 60 * 24 * 7  # 7 days

    # 1. Check Redis cache first (skip if ?refresh=true)
    if not refresh:
        try:
            redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
            cached = await redis_client.get(CACHE_KEY)
            if cached:
                return json.loads(cached)
        except Exception:
            pass  # Redis miss or unavailable — fall through to compute

    # 2. Get available years from PostgreSQL
    y_res = await db.execute(
        text("SELECT DISTINCT fiscal_year FROM documents WHERE company_id = :cid AND parse_status = 'indexed'"),
        {"cid": company_id}
    )
    years = [r[0] for r in y_res.fetchall()]
    
    if not years:
        return {"company_id": company_id, "kpis": []}

    # 3. Setup Engine & Extract
    openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    qdrant = QdrantStore(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        openai_client=openai_client
    )
    engine = AnalyticEngine(qdrant, openai_client)
    kpis = await engine.get_kpis(company_id, years)

    result = {
        "company_id": company_id,
        "years_analyzed": years,
        "kpis": kpis
    }

    # 4. Store in Redis so next time is instant & consistent
    try:
        redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
        await redis_client.setex(CACHE_KEY, CACHE_TTL, json.dumps(result))
    except Exception:
        pass  # Cache write failure is non-fatal

    return result


@router.get("/{company_id}/audit/{year}")
async def audit_company_framework(
    company_id: str,
    year: int,
    db: AsyncSession = Depends(get_session),
):
    """
    Performs an ESG/SASB audit for a specific company and year.
    Returns a list of disclosures mapped to standards.
    """
    import os
    from openai import AsyncOpenAI
    from store.qdrant_store import QdrantStore
    from engine.framework_mapper import FrameworkMapper

    # 1. Setup Engine
    openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    qdrant = QdrantStore(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        openai_client=openai_client
    )
    mapper = FrameworkMapper(qdrant, openai_client)

    # 2. Map disclosures
    mappings = await mapper.map_to_sasb(company_id, year)
    
    return {
        "company_id": company_id,
        "fiscal_year": year,
        "framework": "SASB",
        "mappings": mappings
    }
