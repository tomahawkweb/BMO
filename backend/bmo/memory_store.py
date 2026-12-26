"""BMO Memory Manager. Long-term memory stays separate from conversation history.

This is the only memory authority. Character, voice, and UI code must use
these functions rather than writing a second store.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from bmo.db import Memory, new_id, utcnow
from bmo.home import BmoHome, read_json, write_json

CATEGORIES = ("fact", "preference", "person", "project", "task")


def memory_enabled(home: BmoHome) -> bool:
    try:
        return bool(read_json(home.config_dir / "settings.json").get("memory_enabled", True))
    except (OSError, ValueError):
        return True


def set_memory_enabled(home: BmoHome, enabled: bool) -> None:
    path = home.config_dir / "settings.json"
    data = read_json(path)
    data["memory_enabled"] = enabled
    write_json(path, data)


def list_memories(session: Session) -> list[Memory]:
    return list(session.scalars(select(Memory).order_by(Memory.updated_at.desc())))


def add_memory(session: Session, category: str, content: str) -> Memory:
    now = utcnow()
    memory = Memory(
        id=new_id(),
        category=_category(category),
        content=content.strip(),
        created_at=now,
        updated_at=now,
    )
    session.add(memory)
    session.commit()
    return memory


def update_memory(session: Session, memory_id: str, category: str, content: str) -> Memory | None:
    memory = session.get(Memory, memory_id)
    if memory is None:
        return None
    memory.category = _category(category)
    memory.content = content.strip()
    memory.updated_at = utcnow()
    session.commit()
    return memory


def delete_memory(session: Session, memory_id: str) -> bool:
    memory = session.get(Memory, memory_id)
    if memory is None:
        return False
    session.delete(memory)
    session.commit()
    return True


def memory_note(memories: list[Memory]) -> str:
    if not memories:
        return ""
    lines = [
        "Long-term memories the user chose to keep. Use them when they matter. Do not invent others."
    ]
    for item in memories[:20]:
        lines.append("- [{}] {}".format(item.category, item.content[:300]))
    return "\n".join(lines)


def _category(value: str) -> str:
    text = (value or "").strip().lower()
    if text not in CATEGORIES:
        raise ValueError("Category must be one of: {}.".format(", ".join(CATEGORIES)))
    return text
