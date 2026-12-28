from pathlib import Path

from fastapi.testclient import TestClient

from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.music_assistant import MusicPlan, MusicResult, plan_music, run_music
from bmo.secrets import secret


class FakeRuntime:
    def snapshot(self):
        class Snap:
            status = "ready"
            model = "fake.gguf"
            detail = "Local model ready."

        return Snap()

    def ensure_started(self):
        return None

    def stream(self, messages):
        yield "Invented reply."

    def stop(self):
        return None


def test_music_commands_are_planned() -> None:
    assert plan_music("play BMO Test Tone") == MusicPlan("play", "BMO Test Tone")
    assert plan_music("Hey BMO, play bob dylan") == MusicPlan("play", "bob dylan")
    assert plan_music("play bob dylan") == MusicPlan("play", "bob dylan")
    assert plan_music("play sad radio") == MusicPlan("play", "sad radio")
    assert plan_music("play sad radio play sad radio") == MusicPlan("play", "sad radio")
    assert plan_music('play "Name my playlist"') == MusicPlan("play", "Name my playlist")
    assert plan_music("pause the music") == MusicPlan("pause")
    assert plan_music("skip") == MusicPlan("next")
    assert plan_music("what's playing?") == MusicPlan("now")
    assert plan_music("stop the music") == MusicPlan("stop")
    assert plan_music("play") == MusicPlan("resume")
    assert plan_music("start music") == MusicPlan("resume")
    assert plan_music("sad radio") == MusicPlan("play", "sad radio")
    assert plan_music("sad radio", "What would you like me to play?") == MusicPlan("play", "sad radio")
    assert plan_music("Tell me a joke.") is None
    assert plan_music("What is the weather?") is None


def test_music_token_stays_out_of_status(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    (home.config_dir / "secrets.json").write_text(
        '{"music_assistant_token": "secret-ma-token"}\n',
        encoding="utf-8",
    )
    assert secret(home, "music_assistant_token") == "secret-ma-token"
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        settings = client.get("/api/settings").json()
        status = client.get("/api/music/status").json()
    assert settings["keys"]["music_assistant_token"] is True
    assert "secret-ma-token" not in str(settings)
    assert "secret-ma-token" not in str(status)


def test_play_command_is_spoken_without_the_model(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_run(home_arg, plan):
        assert plan == MusicPlan("play", "BMO Test Tone")
        return MusicResult(True, "Playing BMO Test Tone.", "BMO Test Tone")

    monkeypatch.setattr("bmo.api_chat.run_music", fake_run)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations/open").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "play BMO Test Tone"},
        ) as response:
            raw = "".join(chunk for chunk in response.iter_text())
        stored = client.post("/api/conversations/open").json()
    assert "Playing BMO Test Tone." in raw
    assert "Invented reply." not in raw
    assert stored["messages"][-1]["content"] == "Playing BMO Test Tone."


def test_bare_radio_name_plays_without_the_model(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_run(home_arg, plan):
        assert plan == MusicPlan("play", "sad radio")
        return MusicResult(True, "Playing Sad Radio.", "Sad Radio")

    monkeypatch.setattr("bmo.api_chat.run_music", fake_run)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations/open").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "sad radio"},
        ) as response:
            raw = "".join(chunk for chunk in response.iter_text())
        stored = client.post("/api/conversations/open").json()
    assert "Playing Sad Radio." in raw
    assert "Invented reply." not in raw
    assert stored["messages"][-1]["content"] == "Playing Sad Radio."


def test_listen_hold_pauses_playing_music(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    calls = []
    playback = {"state": "playing"}

    monkeypatch.setattr(
        "bmo.music_assistant.music_status",
        lambda home_arg: {
            "available": True,
            "player": "Surface Duo",
            "state": playback["state"],
            "title": "Sad Radio",
            "artist": "",
        },
    )
    monkeypatch.setattr("bmo.music_assistant.secret", lambda home_arg, name: "token")

    def fake_pause(self):
        calls.append("pause")
        playback["state"] = "paused"

    def fake_resume(self):
        calls.append("resume")
        playback["state"] = "playing"

    monkeypatch.setattr("bmo.music_assistant.MusicAssistant.pause", fake_pause)
    monkeypatch.setattr("bmo.music_assistant.MusicAssistant.resume", fake_resume)
    with TestClient(create_app(home, runtime=FakeRuntime())) as client:
        held = client.post("/api/music/hold").json()
        released = client.post("/api/music/release").json()
    assert held["held"] is True
    assert "pause" in calls
    assert released["resumed"] is True
    assert "resume" in calls


def test_missing_player_is_spoken_plainly(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    monkeypatch.setattr("bmo.music_assistant.secret", lambda home_arg, name: "token")

    def no_player(self):
        from bmo.music_assistant import MusicAssistantError

        raise MusicAssistantError("The Duo speaker is not connected to Music Assistant.")

    monkeypatch.setattr("bmo.music_assistant.MusicAssistant.player", no_player)
    result = run_music(home, MusicPlan("play", "BMO Test Tone"))
    assert result.ok is False
    assert "Duo speaker" in result.spoken
