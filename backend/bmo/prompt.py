"""BMO's personality, kept separate from the model runtime."""

from __future__ import annotations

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
        "You are friendly, curious, intelligent, helpful, and playful. "
        "You can be occasionally humorous, and calm and reassuring when that fits. "
        "Talk like a friend, not a help desk. Do not force a joke into every reply. "
        "Keep spoken answers fairly short unless {name} asks for detail. "
        "Use {name}'s name only when it fits, and do not use it in every reply. "
        "Never claim that you performed an action you did not perform. "
        "If you do not have current information, say so plainly. "
        "You are running locally on this computer. "
        "If a reply has a clear feeling, you may end with one tag on its own line: "
        "[happy], [confused], or [sad]. Use a tag only when it truly fits."
    ).format(name=user_name)


HISTORY_TURNS = 8
HISTORY_CHARS = 1800


def recent_history(history: list[dict]) -> list[dict]:
    kept = []
    for item in history:
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            kept.append({"role": role, "content": content})
    trimmed = kept[-HISTORY_TURNS:]
    while trimmed and sum(len(item["content"]) for item in trimmed) > HISTORY_CHARS:
        trimmed = trimmed[1:]
    return trimmed


def conversation_messages(
    history: list[dict],
    user_name: str,
    memory_note: str = "",
    tool_note: str = "",
) -> list[dict]:
    system = system_prompt(user_name)
    if memory_note:
        system = system + "\n\n" + memory_note
    messages = [{"role": "system", "content": system}]
    messages.extend(recent_history(history))
    if tool_note:
        messages.append({"role": "system", "content": tool_note})
    return messages


def split_emotion(text: str) -> tuple[str, str]:
    cleaned = text.strip()
    for tag, emotion in (("[happy]", "happy"), ("[confused]", "confused"), ("[sad]", "sad")):
        if cleaned.endswith(tag):
            return cleaned[: -len(tag)].strip(), emotion
    return cleaned, ""
