from pathlib import Path

from fastapi.testclient import TestClient

from bmo.events import EVENT_TO_STATE, companion_event
from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.prompt import infer_emotion, reply_emotion, split_emotion, system_prompt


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
    assert EVENT_TO_STATE["emotion.surprised"] == "surprised"
    assert EVENT_TO_STATE["emotion.love"] == "love"
    assert EVENT_TO_STATE["emotion.playful"] == "playful"
    assert EVENT_TO_STATE["emotion.angry"] == "angry"
    assert EVENT_TO_STATE["emotion.smug"] == "smug"
    assert EVENT_TO_STATE["emotion.dizzy"] == "dizzy"


def test_emotion_tags_are_removed_from_spoken_text() -> None:
    text, emotion = split_emotion("That sounds fun. [happy]")
    assert text == "That sounds fun."
    assert emotion == "happy"
    surprised, surprised_emotion = split_emotion("Whoa. [surprised]")
    assert surprised == "Whoa."
    assert surprised_emotion == "surprised"
    love, love_emotion = split_emotion("I like that. [love]")
    assert love == "I like that."
    assert love_emotion == "love"
    tagged, tagged_emotion = split_emotion("That's wonderful! [happy] 😊")
    assert tagged == "That's wonderful!"
    assert tagged_emotion == "happy"
    smug, smug_emotion = split_emotion("I knew that. [smug]")
    assert smug == "I knew that."
    assert smug_emotion == "smug"
    dizzy, dizzy_emotion = split_emotion("Whoa. [dizzy]")
    assert dizzy == "Whoa."
    assert dizzy_emotion == "dizzy"


def test_feeling_prompts_infer_a_face_when_the_model_omits_a_tag() -> None:
    assert infer_emotion("I got good news today.") == "happy"
    assert infer_emotion("I am a little sad.") == "sad"
    assert infer_emotion("That surprised me.") == "surprised"
    assert infer_emotion("Tell me something playful.") == "playful"
    assert infer_emotion("I'm feeling smug.") == "smug"
    assert infer_emotion("That made me dizzy.") == "dizzy"
    spoken, emotion = reply_emotion("That's wonderful! What's the good news?", "I got good news today.")
    assert spoken == "That's wonderful! What's the good news?"
    assert emotion == "happy"
    tagged, tagged_emotion = reply_emotion("I'm sorry. [sad]", "I am a little sad.")
    assert tagged == "I'm sorry."
    assert tagged_emotion == "sad"
    mixed, mixed_emotion = reply_emotion(
        "I'm glad, and I'm sorry you're still sad. [sad]",
        "I got good news today.",
    )
    assert mixed == "I'm glad, and I'm sorry you're still sad."
    assert mixed_emotion == "happy"
    neutral, neutral_emotion = reply_emotion("The sky looks blue. [happy]", "Why is the sky blue?")
    assert neutral == "The sky looks blue."
    assert neutral_emotion == "happy"


def test_prompt_is_a_companion_not_a_help_desk() -> None:
    text = system_prompt("Daniel")
    assert "BMO" in text
    assert "friendly" in text
    assert "Never claim" in text
    assert "asterisks" in text
    assert "spoken words" in text
    assert "Call yourself BMO" in text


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


def test_chat_infers_happy_when_the_model_forgets_the_tag(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)

    class UntaggedRuntime(FakeRuntime):
        def stream(self, messages):
            yield "That's wonderful! What's the good news?"

    with TestClient(create_app(home, runtime=UntaggedRuntime())) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "I got good news today."},
        ) as response:
            raw = "".join(response.iter_text())
    assert "emotion.happy" in raw


def test_chat_strips_emotion_and_emits_companion_events(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "I got good news today."},
        ) as response:
            raw = "".join(response.iter_text())
        stored = client.post("/api/conversations/open").json()
    assert "event: companion" in raw
    assert "emotion.happy" in raw
    assert stored["messages"][-1]["content"] == "Glad to see you."
