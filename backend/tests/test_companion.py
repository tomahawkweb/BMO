from pathlib import Path

from fastapi.testclient import TestClient

from bmo.events import EVENT_TO_STATE, companion_event
from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.prompt import split_emotion, system_prompt


class FakeRuntime:
    def snapshot(self):
        class Snap:
            status = "ready"
            model = "fake.gguf"
            detail = "Ready."

        return Snap()

    def ensure_started(self):
        return None

    def stream(self, messages):
        yield "Glad to see you. [happy]"

    def stop(self):
        return None


def test_companion_events_map_to_character_states() -> None:
    started = companion_event("conversation.started")
    assert started["state"] == "waking"
    assert EVENT_TO_STATE["voice.interrupted"] == "listening"
    assert EVENT_TO_STATE["system.sleep"] == "sleeping"


def test_emotion_tags_are_removed_from_spoken_text() -> None:
    text, emotion = split_emotion("That sounds fun. [happy]")
    assert text == "That sounds fun."
    assert emotion == "happy"


def test_prompt_is_a_companion_not_a_help_desk() -> None:
    text = system_prompt("Daniel")
    assert "BMO" in text
    assert "friendly" in text
    assert "Never claim" in text


def test_settings_voice_and_memory_manager(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        companion = client.get("/api/companion").json()
        assert "voice.listening" in companion["events"]
        settings = client.put(
            "/api/settings",
            json={"speaking_speed": 1.2, "volume": 0.8, "user_name": "Daniel"},
        ).json()
        assert settings["speaking_speed"] == 1.2
        assert settings["volume"] == 0.8
        created = client.post(
            "/api/memories",
            json={"category": "preference", "content": "Daniel likes quiet mornings."},
        )
        assert created.status_code == 200
        listed = client.get("/api/memories").json()
        assert listed["memories"][0]["content"].startswith("Daniel likes")
        music = client.get("/api/music").json()
        assert music["tracks"] == []


def test_chat_strips_emotion_and_emits_companion_events(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "Hello BMO"},
        ) as response:
            raw = "".join(response.iter_text())
        stored = client.post("/api/conversations/open").json()
    assert "event: companion" in raw
    assert "emotion.happy" in raw
    assert stored["messages"][-1]["content"] == "Glad to see you."
