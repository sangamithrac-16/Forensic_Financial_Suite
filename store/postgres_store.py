"""
PostgreSQL schema + async session management.

Tables:
  - documents : one row per ingested PDF (unique on doc_hash for dedup)
  - sessions  : user query sessions
  - queries   : full audit log of every question + answer + sources
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Integer, JSON,
    String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://fis:fis@localhost:5432/fis_db")
engine = create_async_engine(DATABASE_URL, echo=False, pool_pre_ping=True)


class Base(DeclarativeBase):
    pass


class Document(Base):
    """
    One row = one PDF file.
    doc_hash (SHA-256 of raw bytes) has a UNIQUE constraint — this is the
    deduplication gate: if the same file is uploaded twice we reject early.
    """
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("doc_hash", name="uq_documents_doc_hash"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[str] = mapped_column(String(100))
    company_name: Mapped[str] = mapped_column(String(200))
    fiscal_year: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(500))
    doc_hash: Mapped[str] = mapped_column(String(64), unique=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    parse_status: Mapped[str] = mapped_column(String(20), default="pending")
    ocr_engine: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    chunk_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    indexed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(100), default="default")
    title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    started_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    last_active: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class Query(Base):
    __tablename__ = "queries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sources_json: Mapped[list] = mapped_column(JSON, default=list)
    intent_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    engine_used: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    token_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


async def init_db() -> None:
    """Create all tables (idempotent — uses CREATE TABLE IF NOT EXISTS)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncSession:  # type: ignore[misc]
    """FastAPI dependency: yields an async DB session."""
    async with AsyncSession(engine) as session:
        yield session
