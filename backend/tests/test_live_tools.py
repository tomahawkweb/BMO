import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from bmo.cloud_runtime import FallbackRuntime, _request_body, choose_runtime, cloud_requested
from bmo.home import BmoHome, ensure_layout, read_json
from bmo.main import create_app
from bmo.runtime import LlamaCppRuntime
from bmo.secrets import key_status, secret
from bmo.settings_store import update_settings
from bmo.tools import (
    ToolResult,
    asked_for_local_weather,
    fetch_joke,
    plan_turn,
    resolve_weather_place,
    select_categories,
)


class FakeRuntime:
    def __init__(self):
        self.seen = []

    def snapshot(self):
        class Snap:
            status = "stopped"
            model = "fake.gguf"
            detail = "Waiting."

        return Snap()

    def ensure_started(self):
        return None

    def stream(self, messages):
        self.seen = messages
        note = messages[-1]["content"] if messages else ""
        yield note or "Invented reply."

    def stop(self):
        return None


def test_joke_and_world_news_are_planned() -> None:
    joke = plan_turn("Tell me a joke.")
    assert joke.asks_joke is True
    assert joke.research_topic is None
    news = plan_turn("What is the world news?")
    assert news.asks_news is True
    assert select_categories("What is the world news?", ["World", "Top Headlines"]) == ["World"]
    quiet = plan_turn("This is no joke.")
    assert quiet.asks_joke is False


def test_weather_without_a_place_uses_the_home_place(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    prefs = read_json(home.config_dir / "preferences.json")
    prefs["home_place"] = "Versailles, Kentucky"
    (home.config_dir / "preferences.json").write_text(
        json.dumps(prefs, indent=2) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("bmo.tools._here_place", lambda: "")
    assert resolve_weather_place("What is the weather?", None, home) == "Versailles, Kentucky"


def test_current_weather_asks_use_location_not_the_last_city(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    prefs = read_json(home.config_dir / "preferences.json")
    prefs["last_weather_place"] = "Paris, France"
    (home.config_dir / "preferences.json").write_text(
        json.dumps(prefs, indent=2) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("bmo.tools._here_place", lambda: "Versailles, Kentucky")
    for text in ("What is the current weather?", "Weather today", "What's the weather near me?"):
        plan = plan_turn(text)
        assert plan.asks_weather is True
        assert asked_for_local_weather(plan.weather_place) is True
        assert resolve_weather_place(text, plan.weather_place, home) == "Versailles, Kentucky"


def test_phone_coordinates_are_used_for_local_weather(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()
    seen = {}

    def fake_here(latitude: float, longitude: float, home=None) -> ToolResult:
        seen["coords"] = (latitude, longitude)
        return ToolResult(
            name="weather",
            ok=True,
            summary="Versailles, Kentucky: 41°F and clear, wind 4 mph. Source: Open-Meteo.",
        )

    monkeypatch.setattr("bmo.api_chat.fetch_weather_at", fake_here)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "What is the current weather?"},
            headers={"X-BMO-Latitude": "38.05", "X-BMO-Longitude": "-84.73"},
        ) as response:
            raw = "".join(response.iter_text())
    assert seen["coords"] == (38.05, -84.73)
    assert "Checking the weather for your location" in raw
    assert "Versailles, Kentucky" in raw
    assert "Open-Meteo" in raw


def test_secrets_stay_out_of_status_and_providers(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    secrets = home.config_dir / "secrets.json"
    secrets.write_text('{"groq_api_key": "secret-groq", "newsapi_key": "secret-news"}\n', encoding="utf-8")
    assert secret(home, "groq_api_key") == "secret-groq"
    status = key_status(home)
    assert status["groq_api_key"] is True
    assert status["openai_api_key"] is False
    assert "secret-groq" not in str(status)
    providers = read_json(home.config_dir / "providers.json")
    assert "secret-groq" not in str(providers)
    assert any(item["name"] == "groq" for item in providers["providers"])
    assert isinstance(choose_runtime(home), LlamaCppRuntime)


def test_openai_luna_is_used_when_cloud_is_on(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    (home.config_dir / "secrets.json").write_text(
        '{"openai_api_key": "secret-openai"}\n',
        encoding="utf-8",
    )
    update_settings(home, {"cloud_enabled": True})
    runtime = choose_runtime(home)
    assert isinstance(runtime, FallbackRuntime)
    assert runtime.primary.model == "gpt-6-luna"
    assert runtime.snapshot().model == "gpt-6-luna"
    assert "secret-openai" not in str(runtime.snapshot())
    assert cloud_requested(home) is True
    body = _request_body("openai", "gpt-6-luna", [{"role": "user", "content": "Hello"}])
    assert body["model"] == "gpt-6-luna"
    assert body["max_completion_tokens"] == 400
    assert body["reasoning_effort"] == "none"
    assert "max_tokens" not in body


def test_hosted_openai_key_turns_cloud_on_when_llama_is_missing(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    monkeypatch.setenv("OPENAI_API_KEY", "secret-openai")
    monkeypatch.setattr("bmo.cloud_runtime.llama_available", lambda _home: False)
    assert cloud_requested(home) is True
    runtime = choose_runtime(home)
    assert isinstance(runtime, FallbackRuntime)
    assert runtime.primary.model == "gpt-6-luna"
    assert "secret-openai" not in str(runtime.snapshot())


def test_cloud_failure_falls_back_to_the_local_model(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)

    class BrokenCloud:
        uses_cloud = True

        def snapshot(self):
            class Snap:
                status = "ready"
                model = "gpt-6-luna"
                detail = "Cloud model ready."

            return Snap()

        def ensure_started(self):
            return None

        def stream(self, messages):
            raise RuntimeError("cloud unavailable")
            yield "unused"

        def stop(self):
            return None

    class LocalReady:
        def __init__(self):
            self.seen = []

        def snapshot(self):
            class Snap:
                status = "ready"
                model = "local.gguf"
                detail = "Local model ready."

            return Snap()

        def ensure_started(self):
            return None

        def stream(self, messages):
            self.seen = messages
            yield "Local fallback reply."

        def stop(self):
            return None

    local = LocalReady()
    runtime = FallbackRuntime(BrokenCloud(), local)
    text = "".join(runtime.stream([
        {"role": "system", "content": "You are BMO."},
        {"role": "user", "content": "Hello"},
    ]))
    assert text == "Local fallback reply."
    assert local.seen[-1]["content"] == "Hello"


def test_live_joke_is_told_from_the_tool(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_joke() -> ToolResult:
        return ToolResult(
            name="joke",
            ok=True,
            summary="Why did the scarecrow win an award?\nHe was outstanding in his field.\nSource: JokeAPI.",
        )

    monkeypatch.setattr("bmo.api_chat.fetch_joke", fake_joke)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "Tell me a joke."},
        ) as response:
            raw = "".join(response.iter_text())
        settings = client.get("/api/settings").json()
    assert "Finding a joke" in raw
    assert "outstanding in his field" in raw
    assert runtime.seen == []
    assert settings["live"]["jokes"] == "JokeAPI"
    assert settings["keys"]["openai_api_key"] is False
    assert "secret" not in str(settings["keys"])


def test_a_joke_is_still_told_when_the_model_is_full(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)

    class FullRuntime(FakeRuntime):
        def stream(self, messages):
            raise RuntimeError("request exceeds the available context size")

    runtime = FullRuntime()

    def fake_joke() -> ToolResult:
        return ToolResult(
            name="joke",
            ok=True,
            summary="Why did the scarecrow win an award?\nHe was outstanding in his field.\nSource: JokeAPI.",
        )

    monkeypatch.setattr("bmo.api_chat.fetch_joke", fake_joke)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "Tell me a joke."},
        ) as response:
            raw = "".join(response.iter_text())
        stored = client.post("/api/conversations/open").json()
    assert "outstanding in his field" in raw
    assert stored["messages"][-1]["role"] == "assistant"
    assert "outstanding in his field" in stored["messages"][-1]["content"]


def test_unreachable_joke_does_not_invent_one(monkeypatch) -> None:
    def offline() -> str:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("bmo.tools._jokeapi", offline)
    monkeypatch.setattr("bmo.tools._official_joke", offline)
    result = fetch_joke()
    assert result.ok is False
    assert "could not be reached" in result.summary
    assert "Source:" not in result.summary
