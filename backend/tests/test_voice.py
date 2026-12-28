from pathlib import Path

from fastapi.testclient import TestClient

from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.tools import ToolResult
from bmo.voice import (
    VoiceError,
    pronounce_for_voice,
    spoken_text,
    viseme_for_phoneme,
    whisper_dir,
)


class FakeRuntime:
    def __init__(self):
        self.seen = []

    def snapshot(self):
        class Snap:
            status = "ready"
            model = "fake.gguf"
            detail = "Ready."

        return Snap()

    def ensure_started(self):
        return None

    def stream(self, messages):
        self.seen = messages
        note = messages[-1]["content"] if messages else ""
        yield note or "Hello."

    def stop(self):
        return None


def test_spoken_text_drops_links_and_keeps_the_source() -> None:
    spoken = spoken_text(
        "Versailles is in Woodford County.\n\nSource: Wikipedia.\nhttps://en.wikipedia.org/wiki/Versailles,_Kentucky"
    )
    assert "Woodford County" in spoken
    assert "Source: Wikipedia" in spoken
    assert "https://" not in spoken


def test_spoken_text_keeps_the_name_bmo() -> None:
    assert spoken_text("I am Beemo.") == "I am BMO."
    assert spoken_text("BMO here.") == "BMO here."
    assert spoken_text("Hey B.M.O.") == "Hey BMO."
    assert pronounce_for_voice("Good evening, Daniel! BMO here.") == (
        "Good evening, Daniel! Beemo here."
    )
    assert pronounce_for_voice("BMO is camera!") == "Beemo is camera!"


def test_spoken_text_does_not_read_markdown_or_degree_symbols() -> None:
    spoken = spoken_text("In Versailles, Kentucky, it's **35°F and mainly clear**, with 2 mph winds.")
    assert spoken == "In Versailles, Kentucky, it's 35 degrees Fahrenheit and mainly clear, with 2 mph winds."
    assert "*" not in spoken
    assert "asterisk" not in spoken.lower()
    assert "°" not in spoken
    news = spoken_text("News briefing\n- Senate vote. Source: NPR.")
    assert news == "News briefing Senate vote. Source: NPR."
    assert not news.startswith("-")


def test_speak_cleans_markdown_for_every_spoken_reply(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        body = client.post(
            "/api/speak",
            json={"text": "News: **Senate** vote, 12% turnout, and/or rain. [happy]"},
        ).json()
    assert body["reply"] == "News: Senate vote, 12 percent turnout, and/or rain."
    assert "*" not in body["reply"]
    assert "%" not in body["reply"]


def test_whisper_prefers_the_better_english_model(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    tiny = home.models_dir / "speech-to-text" / "faster-whisper-tiny"
    small = home.models_dir / "speech-to-text" / "faster-whisper-small.en"
    tiny.mkdir(parents=True)
    small.mkdir(parents=True)
    (tiny / "model.bin").write_bytes(b"tiny")
    (small / "model.bin").write_bytes(b"small")
    chosen = whisper_dir(home)
    assert chosen is not None
    assert chosen.name == "faster-whisper-small.en"


def test_closed_phonemes_map_to_a_closed_mouth() -> None:
    assert viseme_for_phoneme("m") == 1
    assert viseme_for_phoneme("ɑ") == 2
    assert viseme_for_phoneme("w") == 4
    assert viseme_for_phoneme("i") == 3
    assert viseme_for_phoneme("ˈ") == 0
    assert viseme_for_phoneme("") == 0


def test_a_short_recording_is_refused(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        response = client.post(
            "/api/conversations/{}/voice".format(conversation_id),
            files={"recording": ("speech.wav", b"tiny", "audio/wav")},
        )
    assert response.status_code == 422
    assert "too short" in response.json()["detail"]


def test_a_missed_phrase_is_not_sent_to_the_model(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    monkeypatch.setattr("bmo.api_voice.transcribe", lambda home, audio: "")
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        response = client.post(
            "/api/conversations/{}/voice".format(conversation_id),
            files={"recording": ("speech.wav", b"R" * 1200, "audio/wav")},
        )
    assert response.status_code == 422
    assert "did not catch" in response.json()["detail"]


def test_voice_weather_is_spoken_from_the_reading(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_weather(place: str, home=None) -> ToolResult:
        assert "Versailles" in place
        return ToolResult(
            name="weather",
            ok=True,
            summary="Versailles, Kentucky: 50°F and clear, wind 8 mph. Source: Open-Meteo.",
        )

    spoken = {}

    def fake_speak(home, text: str):
        spoken["text"] = text
        return b"RIFF-voice", [{"time_ms": 0, "viseme": 2, "energy": 0.5}]

    monkeypatch.setattr("bmo.api_voice.transcribe", lambda home, audio: "What is the weather like in Versailles KY?")
    monkeypatch.setattr("bmo.api_voice.speak_with_timing", fake_speak)
    monkeypatch.setattr("bmo.api_chat.fetch_weather", fake_weather)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        response = client.post(
            "/api/conversations/{}/voice".format(conversation_id),
            files={"recording": ("speech.wav", b"R" * 1200, "audio/wav")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["transcript"].startswith("What is the weather")
    assert "Open-Meteo" in body["reply"]
    assert "50" in spoken["text"]
    assert body["audio_base64"]
    assert body["visemes"][0]["viseme"] == 2
    assert body["voice_error"] == ""


def test_a_missing_voice_model_is_a_clear_error(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)

    def missing(home, audio: bytes) -> str:
        raise VoiceError("No speech recognition model is available on this computer.")

    monkeypatch.setattr("bmo.api_voice.transcribe", missing)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        response = client.post(
            "/api/conversations/{}/voice".format(conversation_id),
            files={"recording": ("speech.wav", b"R" * 1200, "audio/wav")},
        )
    assert response.status_code == 503
    assert "speech recognition model" in response.json()["detail"]
