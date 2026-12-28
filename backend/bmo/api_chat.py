"""Conversation routes. Tool results go through the model so BMO keeps its voice."""

from __future__ import annotations

import json
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from bmo.api_memory import record_tool
from bmo.chat_store import add_message, messages_for, open_latest, start_conversation, user_name
from bmo.db import Conversation
from bmo.events import companion_event
from bmo.memory_store import add_memory, list_memories, memory_enabled, memory_note
from bmo.prompt import conversation_messages, reply_emotion
from bmo.voice import spoken_text
from bmo.music_assistant import plan_music, run_music
from bmo.tools import (
    asked_for_local_weather,
    fetch_joke,
    fetch_news,
    fetch_research,
    fetch_weather,
    fetch_weather_at,
    news_categories,
    plan_turn,
    request_coordinates,
    resolve_weather_place,
    select_categories,
)


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    created_at: str


class ConversationOut(BaseModel):
    id: str
    title: str
    messages: list[MessageOut]


class ModelOut(BaseModel):
    status: str
    model: str
    detail: str


class SendIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


def mount_chat(app: FastAPI) -> None:
    @app.get("/api/model", response_model=ModelOut)
    def model_state(request: Request) -> ModelOut:
        snapshot = request.app.state.runtime.snapshot()
        return ModelOut(status=snapshot.status, model=snapshot.model, detail=snapshot.detail)

    @app.post("/api/conversations/open", response_model=ConversationOut)
    def open_conversation(request: Request) -> ConversationOut:
        with request.app.state.sessions() as session:
            conversation = open_latest(session, request.app.state.home)
            return _present(session, conversation)

    @app.post("/api/conversations", response_model=ConversationOut)
    def new_conversation(request: Request) -> ConversationOut:
        with request.app.state.sessions() as session:
            conversation = start_conversation(session, request.app.state.home)
            return _present(session, conversation)

    @app.post("/api/conversations/{conversation_id}/messages")
    def send_message(conversation_id: str, body: SendIn, request: Request) -> StreamingResponse:
        content = body.content.strip()
        if not content:
            raise HTTPException(status_code=422, detail="Message is empty.")
        with request.app.state.sessions() as session:
            conversation = session.get(Conversation, conversation_id)
            if conversation is None:
                raise HTTPException(status_code=404, detail="That conversation is not on this computer.")
            add_message(session, conversation, "user", content)
            history = [
                {"role": item.role, "content": item.content}
                for item in messages_for(session, conversation_id)
            ]
        return StreamingResponse(
            _events(request, conversation_id, history, content),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )


def _events(
    request: Request,
    conversation_id: str,
    history: list[dict],
    user_text: str,
) -> Iterator[str]:
    notes = []
    spoken = []
    plan = plan_turn(user_text)
    previous_assistant = ""
    for item in reversed(history):
        if item.get("role") == "assistant":
            previous_assistant = str(item.get("content") or "")
            break
    music = plan_music(user_text, previous_assistant)
    home = request.app.state.home
    yield _sse("companion", companion_event("voice.processing"))
    if music:
        yield _sse("status", {"state": "searching", "detail": "Working on the music."})
        result = run_music(home, music)
        listen = getattr(request.app.state, "music_listen", None)
        if isinstance(listen, dict):
            if music.action in {"pause", "stop"}:
                listen["allow_resume"] = False
                listen["held"] = False
            elif music.action in {"play", "resume", "next", "previous"}:
                listen["allow_resume"] = True
        with request.app.state.sessions() as session:
            record_tool(session, "music", result.ok, result.spoken)
        yield from _finish_reply(request, conversation_id, result.spoken)
        return
    if plan.remember:
        if memory_enabled(home):
            with request.app.state.sessions() as session:
                saved = add_memory(session, "fact", plan.remember)
            yield _sse("memory", {"id": saved.id, "content": saved.content})
            notes.append(
                'You just saved a memory: "{}". Confirm that briefly and do not claim you saved anything else.'.format(
                    saved.content
                )
            )
        else:
            notes.append("Memory is turned off, so you did not save this. Say that plainly.")
    if plan.asks_weather:
        coordinates = request_coordinates(request) if asked_for_local_weather(plan.weather_place) else None
        if coordinates is not None:
            place = "your location"
            yield _sse(
                "status",
                {"state": "searching", "detail": "Checking the weather for your location."},
            )
            result = fetch_weather_at(coordinates[0], coordinates[1], home)
        else:
            place = resolve_weather_place(user_text, plan.weather_place, home)
            yield _sse(
                "status",
                {"state": "searching", "detail": "Checking the weather for {}.".format(place or "here")},
            )
            result = fetch_weather(place, home)
        with request.app.state.sessions() as session:
            record_tool(session, result.name, result.ok, result.summary)
        notes.append(result.instruction())
        if result.ok:
            spoken.append(_spoken_tool(result.summary))
    if plan.asks_news:
        yield _sse("status", {"state": "searching", "detail": "Checking the news."})
        result = fetch_news(select_categories(user_text, news_categories(home)), home)
        with request.app.state.sessions() as session:
            record_tool(session, result.name, result.ok, result.summary)
        notes.append(result.instruction())
        if result.ok:
            spoken.append(_spoken_tool(result.summary))
    if plan.asks_joke:
        yield _sse("status", {"state": "searching", "detail": "Finding a joke."})
        result = fetch_joke()
        with request.app.state.sessions() as session:
            record_tool(session, result.name, result.ok, result.summary)
        if result.ok:
            yield from _finish_reply(request, conversation_id, _spoken_tool(result.summary))
            return
        notes.append(result.instruction())
    if plan.research_topic:
        yield _sse(
            "status",
            {"state": "searching", "detail": "Looking up {}.".format(plan.research_topic)},
        )
        result = fetch_research(plan.research_topic)
        with request.app.state.sessions() as session:
            record_tool(session, result.name, result.ok, result.summary)
        notes.append(result.instruction())
        if result.ok:
            spoken.append(_spoken_tool(result.summary))
    enabled = memory_enabled(home)
    remembered = ""
    if enabled:
        with request.app.state.sessions() as session:
            remembered = memory_note(list_memories(session))
    prompt = conversation_messages(
        history,
        user_name(request.app.state.home),
        remembered,
        "\n\n".join(note for note in notes if note),
        cloud=bool(getattr(request.app.state.runtime, "uses_cloud", False)),
    )
    yield from _generate(request, conversation_id, prompt, " ".join(spoken).strip(), user_text)


def _generate(
    request: Request,
    conversation_id: str,
    prompt: list[dict],
    fallback: str = "",
    user_text: str = "",
) -> Iterator[str]:
    runtime = request.app.state.runtime
    if runtime.snapshot().status != "ready":
        yield _sse(
            "status",
            {"state": "loading", "detail": "Waking the local model."},
        )
    try:
        runtime.ensure_started()
    except Exception as exc:  # noqa: BLE001
        if fallback:
            yield from _finish_reply(request, conversation_id, fallback)
            return
        yield _sse("companion", companion_event("system.error", detail=str(exc)))
        yield _sse("error", {"detail": str(exc)})
        return
    yield _sse("status", {"state": "thinking", "detail": "BMO is thinking."})
    yield _sse("companion", companion_event("voice.processing"))
    parts: list[str] = []
    try:
        for token in runtime.stream(prompt):
            parts.append(token)
            yield _sse("token", {"text": token})
    except Exception as exc:  # noqa: BLE001
        if fallback:
            yield from _finish_reply(request, conversation_id, fallback)
            return
        yield _sse("companion", companion_event("system.error", detail=str(exc)))
        yield _sse("error", {"detail": str(exc)})
        return
    text, emotion = reply_emotion("".join(parts).strip(), user_text)
    if not text and fallback:
        text = fallback
    text = spoken_text(text) if text else text
    message_id = ""
    if text:
        with request.app.state.sessions() as session:
            conversation = session.get(Conversation, conversation_id)
            if conversation is not None:
                message = add_message(session, conversation, "assistant", text)
                message_id = message.id
    if emotion:
        yield _sse("companion", companion_event("emotion.{}".format(emotion)))
    yield _sse("companion", companion_event("conversation.finished"))
    yield _sse("done", {"message_id": message_id, "emotion": emotion, "text": text})


def _present(session: Session, conversation: Conversation) -> ConversationOut:
    return ConversationOut(
        id=conversation.id,
        title=conversation.title,
        messages=[
            MessageOut(
                id=item.id,
                role=item.role,
                content=item.content,
                created_at=item.created_at.isoformat(),
            )
            for item in messages_for(session, conversation.id)
        ],
    )


def _finish_reply(request: Request, conversation_id: str, text: str) -> Iterator[str]:
    message_id = ""
    cleaned = spoken_text(text)
    if cleaned:
        with request.app.state.sessions() as session:
            conversation = session.get(Conversation, conversation_id)
            if conversation is not None:
                message = add_message(session, conversation, "assistant", cleaned)
                message_id = message.id
        yield _sse("token", {"text": cleaned})
    yield _sse("companion", companion_event("conversation.finished"))
    yield _sse("done", {"message_id": message_id, "emotion": "", "text": cleaned})


def _spoken_tool(summary: str) -> str:
    lines = []
    for line in summary.splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("Source:") or cleaned.startswith("http"):
            continue
        if cleaned in {"News briefing", "World", "Top Headlines", "Technology", "Artificial Intelligence"}:
            continue
        lines.append(cleaned.lstrip("- ").strip())
    return spoken_text(" ".join(lines))


def _sse(event: str, payload: dict) -> str:
    return "event: {}\ndata: {}\n\n".format(event, json.dumps(payload))
