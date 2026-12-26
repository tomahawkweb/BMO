"""BMO Memory Manager HTTP API. Review, edit, and delete long-term memory."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from bmo.db import ToolEvent, new_id, utcnow
from bmo.memory_store import (
    CATEGORIES,
    add_memory,
    delete_memory,
    list_memories,
    memory_enabled,
    set_memory_enabled,
    update_memory,
)


class MemoryIn(BaseModel):
    category: str = "fact"
    content: str = Field(min_length=1, max_length=2000)


class MemoryOut(BaseModel):
    id: str
    category: str
    content: str
    updated_at: str


class MemorySettings(BaseModel):
    enabled: bool


def mount_memory(app: FastAPI) -> None:
    @app.get("/api/memories")
    def memories(request: Request) -> dict:
        with request.app.state.sessions() as session:
            rows = list_memories(session)
        return {
            "enabled": memory_enabled(request.app.state.home),
            "categories": list(CATEGORIES),
            "memories": [_out(row) for row in rows],
        }

    @app.put("/api/memories/enabled")
    def set_enabled(body: MemorySettings, request: Request) -> dict:
        set_memory_enabled(request.app.state.home, body.enabled)
        return {"enabled": body.enabled}

    @app.post("/api/memories", response_model=MemoryOut)
    def create_memory(body: MemoryIn, request: Request) -> MemoryOut:
        try:
            with request.app.state.sessions() as session:
                row = add_memory(session, body.category, body.content)
                return _out(row)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.put("/api/memories/{memory_id}", response_model=MemoryOut)
    def edit_memory(memory_id: str, body: MemoryIn, request: Request) -> MemoryOut:
        try:
            with request.app.state.sessions() as session:
                row = update_memory(session, memory_id, body.category, body.content)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if row is None:
            raise HTTPException(status_code=404, detail="That memory is not saved.")
        return _out(row)

    @app.delete("/api/memories/{memory_id}")
    def remove_memory(memory_id: str, request: Request) -> dict:
        with request.app.state.sessions() as session:
            removed = delete_memory(session, memory_id)
        if not removed:
            raise HTTPException(status_code=404, detail="That memory is not saved.")
        return {"deleted": memory_id}


def record_tool(session, name: str, ok: bool, detail: str) -> None:
    session.add(
        ToolEvent(
            id=new_id(),
            name=name,
            ok=ok,
            detail=detail[:1000],
            created_at=utcnow(),
        )
    )
    session.commit()


def _out(row) -> MemoryOut:
    return MemoryOut(
        id=row.id,
        category=row.category,
        content=row.content,
        updated_at=row.updated_at.isoformat(),
    )
