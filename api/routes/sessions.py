"""
Session CRUD routes.
GET  /api/sessions          → list sessions
POST /api/sessions          → create session
GET  /api/sessions/{id}     → get session + query history
"""
from __future__ import annotations

import uuid
from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from store.postgres_store import get_session

router = APIRouter()


class CreateSessionRequest(BaseModel):
    user_id: str = "default"
    title:   Optional[str] = None


@router.post("")
async def create_session(
    body: CreateSessionRequest,
    db: AsyncSession = Depends(get_session),
):
    sid = str(uuid.uuid4())
    await db.execute(
        text(
            "INSERT INTO sessions (id, user_id, title, started_at, last_active, metadata_json) "
            "VALUES (:id, :uid, :title, NOW(), NOW(), '{}'::json)"
        ),
        {"id": sid, "uid": body.user_id, "title": body.title},
    )
    await db.commit()
    return {"session_id": sid, "user_id": body.user_id, "title": body.title}


@router.get("")
async def list_sessions(
    user_id: str = "default",
    db: AsyncSession = Depends(get_session),
):
    result = await db.execute(
        text(
            "SELECT id, user_id, title, started_at, last_active "
            "FROM sessions WHERE user_id = :uid ORDER BY last_active DESC LIMIT 50"
        ),
        {"uid": user_id},
    )
    rows = result.fetchall()
    return [
        {
            "session_id":  str(r[0]),
            "user_id":     r[1],
            "title":       r[2],
            "started_at":  str(r[3]),
            "last_active": str(r[4]),
        }
        for r in rows
    ]


@router.get("/{session_id}")
async def get_session_history(
    session_id: str,
    db: AsyncSession = Depends(get_session),
):
    result = await db.execute(
        text(
            "SELECT id, question, answer, intent_type, latency_ms, created_at "
            "FROM queries WHERE session_id = :sid ORDER BY created_at ASC"
        ),
        {"sid": session_id},
    )
    rows = result.fetchall()
    if not rows:
        return {"session_id": session_id, "queries": []}
    return {
        "session_id": session_id,
        "queries": [
            {
                "query_id":    str(r[0]),
                "question":    r[1],
                "answer":      r[2],
                "intent_type": r[3],
                "latency_ms":  r[4],
                "created_at":  str(r[5]),
            }
            for r in rows
        ],
    }


@router.delete("/{session_id}")
async def delete_session(
    session_id: str,
    db: AsyncSession = Depends(get_session),
):
    await db.execute(text("DELETE FROM queries  WHERE session_id = :sid"), {"sid": session_id})
    await db.execute(text("DELETE FROM sessions WHERE id = :sid"),          {"sid": session_id})
    await db.commit()
    return {"deleted": session_id}
