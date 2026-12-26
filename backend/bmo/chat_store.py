"""Conversation history stored on the portable home."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from bmo.db import Conversation, Message, new_id, utcnow
from bmo.home import BmoHome, read_json
from bmo.prompt import greeting


def user_name(home: BmoHome) -> str:
    try:
        value = read_json(home.config_dir / "settings.json").get("user_name")
    except (OSError, ValueError):
        return "Daniel"
    text = str(value).strip() if value else ""
    return text or "Daniel"


def open_latest(session: Session, home: BmoHome) -> Conversation:
    existing = session.scalars(
        select(Conversation).order_by(Conversation.updated_at.desc())
    ).first()
    if existing is not None:
        return existing
    return start_conversation(session, home)


def start_conversation(session: Session, home: BmoHome) -> Conversation:
    now = utcnow()
    conversation = Conversation(
        id=new_id(),
        title="Today",
        created_at=now,
        updated_at=now,
    )
    session.add(conversation)
    session.add(
        Message(
            id=new_id(),
            conversation_id=conversation.id,
            role="assistant",
            content=greeting(user_name(home), datetime.now().astimezone()),
            created_at=now,
        )
    )
    session.commit()
    return conversation


def messages_for(session: Session, conversation_id: str) -> list[Message]:
    return list(
        session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
    )


def add_message(session: Session, conversation: Conversation, role: str, content: str) -> Message:
    now = utcnow()
    message = Message(
        id=new_id(),
        conversation_id=conversation.id,
        role=role,
        content=content,
        created_at=now,
    )
    session.add(message)
    if role == "user" and conversation.title == "Today":
        conversation.title = content.strip().splitlines()[0][:48]
    conversation.updated_at = now
    session.commit()
    return message
