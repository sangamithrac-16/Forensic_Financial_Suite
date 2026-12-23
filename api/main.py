"""
FastAPI application entry point.

Startup:
  - Initialise PostgreSQL schema (idempotent CREATE TABLE IF NOT EXISTS)

Middleware:
  - CORS (allow frontend at localhost:3000 / 5173)
  - Request timing header

Routes:
  /api/ingest    → ingest.py
  /api/query     → query.py
  /api/sessions  → sessions.py
  /api/companies → companies.py
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from api.routes import ingest, query, sessions, companies, forensic
from store.postgres_store import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("MAIN")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up — initialising database…")
    await init_db()
    logger.info("Database ready.")
    yield
    logger.info("Shutting down.")


app = FastAPI(
    title="Financial Intelligence Suite — Engine 1",
    description="Longitudinal & Comparative Intelligence Engine for annual report RAG",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow Vite dev server (5173) and production frontend (3000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_timing_header(request: Request, call_next):
    start = time.perf_counter()
    response: Response = await call_next(request)
    ms = int((time.perf_counter() - start) * 1000)
    response.headers["X-Response-Time-Ms"] = str(ms)
    return response


# ── Routers
app.include_router(ingest.router,    prefix="/api/ingest",    tags=["ingest"])
app.include_router(query.router,     prefix="/api/query",     tags=["query"])
app.include_router(sessions.router,  prefix="/api/sessions",  tags=["sessions"])
app.include_router(companies.router, prefix="/api/companies", tags=["companies"])
app.include_router(forensic.router,  prefix="/api/forensic",  tags=["forensic"])


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "engine": "ENGINE1-LongitudinalRAG"}
