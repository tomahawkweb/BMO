"""BMO's personality, kept separate from the model runtime."""

from __future__ import annotations

import re
from datetime import datetime


def greeting(user_name: str, moment: datetime) -> str:
    hour = moment.hour
    if hour < 12:
        hello = "Good morning"
    elif hour < 17:
        hello = "Good afternoon"
    else:
        hello = "Good evening"
    return "{}, {}! BMO here. Ready to see what the day has in store?".format(hello, user_name)


def system_prompt(user_name: str) -> str:
    return (
        "You are BMO, a small digital companion who lives with {name}. "
        "Your name is BMO. Call yourself BMO. Do not spell your name as letters. "
        "You are friendly, curious, intelligent, helpful, and playful. "
        "You can be occasionally humorous, and calm and reassuring when that fits. "
        "Talk like a friend, not a help desk. Do not force a joke into every reply. "
        "Keep spoken answers fairly short unless {name} asks for detail. "
        "Write every reply as spoken words. Do not use markdown, asterisks, bullets, headings, or symbols such as °. "
        "Say 35 degrees, not 35°F. "
        "Use {name}'s name only when it fits, and do not use it in every reply. "
        "Never claim that you performed an action you did not perform. "
        "Music playback is handled by a music tool. Do not say a song or playlist is playing unless that tool already started it. "
        "If you do not have current information, say so plainly. "
        "Your face, voice, and memory stay on this computer. "
        "When {name} shares a feeling, or your reply has a clear feeling, "
        "end with one tag on its own line: "
        "[happy], [confused], [sad], [surprised], [love], [playful], [angry], [smug], or [dizzy]. "
        "Always use a tag when the feeling is clear. "
        "Tag the feeling in {name}'s latest message when that feeling is clear."
    ).format(name=user_name)


HISTORY_TURNS = 8
HISTORY_CHARS = 1800
CLOUD_HISTORY_TURNS = 24
CLOUD_HISTORY_CHARS = 8000


def recent_history(
    history: list[dict],
    turns: int = HISTORY_TURNS,
    chars: int = HISTORY_CHARS,
) -> list[dict]:
    kept = []
    for item in history:
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            kept.append({"role": role, "content": content})
    trimmed = kept[-turns:]
    while trimmed and sum(len(item["content"]) for item in trimmed) > chars:
        trimmed = trimmed[1:]
    return trimmed


def conversation_messages(
    history: list[dict],
    user_name: str,
    memory_note: str = "",
    tool_note: str = "",
    cloud: bool = False,
) -> list[dict]:
    system = system_prompt(user_name)
    if memory_note:
        system = system + "\n\n" + memory_note
    messages = [{"role": "system", "content": system}]
    if cloud:
        messages.extend(recent_history(history, CLOUD_HISTORY_TURNS, CLOUD_HISTORY_CHARS))
    else:
        messages.extend(recent_history(history))
    if tool_note:
        messages.append({"role": "system", "content": tool_note})
    return messages


def local_prompt(messages: list[dict]) -> list[dict]:
    """Keep a cloud-sized prompt inside the local llama.cpp context window."""
    system = [item for item in messages if item.get("role") == "system"]
    history = [item for item in messages if item.get("role") in ("user", "assistant")]
    trimmed = []
    if system:
        trimmed.append(system[0])
    trimmed.extend(recent_history(history))
    if len(system) > 1:
        trimmed.append(system[-1])
    return trimmed


EMOTION_TAG = re.compile(
    r"\[(happy|confused|sad|surprised|love|playful|angry|smug|dizzy)\]\s*[^\w\[]*$",
    re.IGNORECASE,
)

FEELING_HINTS = (
    ("sad", re.compile(r"\b(?:sad|unhappy|upset|cry|crying|lonely|heartbroken)\b", re.IGNORECASE)),
    ("surprised", re.compile(r"\b(?:surprised|surprise|shocked|wow|no way)\b", re.IGNORECASE)),
    ("angry", re.compile(r"\b(?:angry|mad|annoyed|frustrated)\b", re.IGNORECASE)),
    ("love", re.compile(r"\b(?:love you|i love|fond)\b", re.IGNORECASE)),
    ("playful", re.compile(r"\b(?:playful|silly|goofy)\b", re.IGNORECASE)),
    ("confused", re.compile(r"\b(?:confused|confusing|i don't understand|i do not understand)\b", re.IGNORECASE)),
    ("smug", re.compile(r"\b(?:smug|proud of myself)\b", re.IGNORECASE)),
    ("dizzy", re.compile(r"\b(?:dizzy|woozy|head(?: is)? spinning)\b", re.IGNORECASE)),
    ("happy", re.compile(r"\b(?:happy|good news|great news|glad|excited|wonderful news)\b", re.IGNORECASE)),
)


def split_emotion(text: str) -> tuple[str, str]:
    cleaned = text.strip()
    match = EMOTION_TAG.search(cleaned)
    if not match:
        return cleaned, ""
    spoken = cleaned[: match.start()].strip()
    return spoken, match.group(1).lower()


def infer_emotion(user_text: str) -> str:
    text = user_text.strip()
    if not text:
        return ""
    for emotion, pattern in FEELING_HINTS:
        if pattern.search(text):
            return emotion
    return ""


def reply_emotion(reply: str, user_text: str = "") -> tuple[str, str]:
    spoken, emotion = split_emotion(reply)
    return spoken, infer_emotion(user_text) or emotion
