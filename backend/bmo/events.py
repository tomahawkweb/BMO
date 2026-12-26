"""Companion events shared by the local service and every BMO client."""

from __future__ import annotations

EVENTS = (
    "conversation.started",
    "voice.listening",
    "voice.processing",
    "voice.speaking",
    "voice.interrupted",
    "conversation.finished",
    "emotion.happy",
    "emotion.confused",
    "emotion.sad",
    "emotion.surprised",
    "emotion.love",
    "emotion.playful",
    "emotion.angry",
    "emotion.smug",
    "emotion.dizzy",
    "system.error",
    "system.sleep",
    "system.wake",
)

STATES = (
    "idle",
    "listening",
    "thinking",
    "speaking",
    "happy",
    "confused",
    "sad",
    "sleeping",
    "waking",
    "error",
    "surprised",
    "love",
    "playful",
    "angry",
    "smug",
    "dizzy",
)

EVENT_TO_STATE = {
    "conversation.started": "waking",
    "voice.listening": "listening",
    "voice.processing": "thinking",
    "voice.speaking": "speaking",
    "voice.interrupted": "listening",
    "conversation.finished": "idle",
    "emotion.happy": "happy",
    "emotion.confused": "confused",
    "emotion.sad": "sad",
    "emotion.surprised": "surprised",
    "emotion.love": "love",
    "emotion.playful": "playful",
    "emotion.angry": "angry",
    "emotion.smug": "smug",
    "emotion.dizzy": "dizzy",
    "system.error": "error",
    "system.sleep": "sleeping",
    "system.wake": "waking",
}


def companion_event(name: str, **payload: object) -> dict:
    if name not in EVENTS:
        raise ValueError("Unknown companion event: {}".format(name))
    body = {"event": name, "state": EVENT_TO_STATE[name]}
    body.update(payload)
    return body
