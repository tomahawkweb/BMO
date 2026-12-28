"""Spoken turns: transcribe, answer, then speak with mouth timing."""

from __future__ import annotations

import base64
import json

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from bmo.api_chat import _events
from bmo.chat_store import add_message, messages_for
from bmo.db import Conversation
from bmo.prompt import split_emotion
from bmo.voice import VoiceError, speak_with_timing, spoken_text, transcribe


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def mount_voice(app: FastAPI) -> None:
    @app.post("/api/conversations/{conversation_id}/voice")
    async def voice_turn(
        conversation_id: str,
        request: Request,
        recording: UploadFile = File(...),
    ) -> dict:
        audio = await recording.read()
        if len(audio) < 1000:
            raise HTTPException(status_code=422, detail="That recording was too short to understand.")
        try:
            transcript = transcribe(request.app.state.home, audio)
        except VoiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if not transcript:
            raise HTTPException(status_code=422, detail="BMO did not catch any words.")
        reply = spoken_text(_reply(request, conversation_id, transcript))
        return _spoken_payload(request.app.state.home, transcript, reply)

    @app.post("/api/speak")
    def speak_text(body: SpeakIn, request: Request) -> dict:
        text, emotion = split_emotion(body.text)
        payload = _spoken_payload(request.app.state.home, "", spoken_text(text))
        payload["emotion"] = emotion
        return payload

    @app.post("/api/transcribe")
    async def transcribe_only(request: Request, recording: UploadFile = File(...)) -> dict:
        audio = await recording.read()
        if len(audio) < 1000:
            raise HTTPException(status_code=422, detail="That recording was too short to understand.")
        try:
            transcript = transcribe(request.app.state.home, audio)
        except VoiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if not transcript:
            raise HTTPException(status_code=422, detail="BMO did not catch any words.")
        return {"transcript": transcript}


def _spoken_payload(home, transcript: str, reply: str) -> dict:
    audio_b64 = ""
    voice_error = ""
    visemes: list[dict] = []
    spoken = spoken_text(reply)
    try:
        wav, visemes = speak_with_timing(home, spoken)
        if wav:
            audio_b64 = base64.b64encode(wav).decode("ascii")
    except VoiceError as exc:
        voice_error = str(exc)
    return {
        "transcript": transcript,
        "reply": spoken,
        "audio_base64": audio_b64,
        "visemes": visemes,
        "voice_error": voice_error,
    }


def _reply(request: Request, conversation_id: str, content: str) -> str:
    with request.app.state.sessions() as session:
        conversation = session.get(Conversation, conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="That conversation is not on this computer.")
        add_message(session, conversation, "user", content)
        history = [
            {"role": item.role, "content": item.content}
            for item in messages_for(session, conversation_id)
        ]
    parts: list[str] = []
    error = ""
    for chunk in _events(request, conversation_id, history, content):
        event, payload = _parse_sse(chunk)
        if event == "token":
            parts.append(str(payload.get("text") or ""))
        elif event == "done" and payload.get("text"):
            parts = [str(payload.get("text"))]
        elif event == "error":
            error = str(payload.get("detail") or "The reply failed.")
    text = "".join(parts).strip()
    if error and not text:
        raise HTTPException(status_code=502, detail=error)
    return text


def _parse_sse(chunk: str) -> tuple[str, dict]:
    event = "message"
    data = ""
    for line in chunk.splitlines():
        if line.startswith("event:"):
            event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data = line.split(":", 1)[1].strip()
    if not data:
        return event, {}
    payload = json.loads(data)
    return event, payload if isinstance(payload, dict) else {}
