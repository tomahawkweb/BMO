from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.tools import choose_location, fetch_weather, plan_turn, search_query
from bmo.tools import ToolResult


class FakeRuntime:
    def __init__(self):
        self.seen = []
        self.started = False

    def snapshot(self):
        class Snap:
            status = "stopped"
            model = "fake.gguf"
            detail = "Waiting."

        snap = Snap()
        snap.status = "ready" if self.started else "stopped"
        return snap

    def ensure_started(self):
        self.started = True

    def stream(self, messages):
        self.seen = messages
        note = messages[-1]["content"] if messages else ""
        yield note or "Noted."

    def stop(self):
        self.started = False


def test_the_versailles_phrasing_from_the_chat() -> None:
    plan = plan_turn("Can you tell me the what the weather is like here in Versailles Kentucky?")
    assert plan.weather_place == "Versailles Kentucky"
    assert search_query(plan.weather_place or "") == "Versailles, Kentucky"


def test_versailles_question_plans_a_kentucky_lookup() -> None:
    plan = plan_turn("What is the weather like in Versailles KY?")
    assert plan.asks_weather is True
    assert plan.weather_place == "Versailles KY"
    assert search_query(plan.weather_place) == "Versailles, Kentucky"


def test_versailles_does_not_resolve_to_france() -> None:
    results = [
        {
            "name": "Versailles",
            "admin1": "Île-de-France",
            "country_code": "FR",
            "latitude": 48.8,
            "longitude": 2.13,
        },
        {
            "name": "Versailles",
            "admin1": "Kentucky",
            "country_code": "US",
            "latitude": 38.05,
            "longitude": -84.73,
        },
    ]
    chosen = choose_location("Versailles KY", results)
    assert chosen is not None
    assert chosen["admin1"] == "Kentucky"


def test_remember_phrase_is_stored_and_weather_is_answered_from_the_reading(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_weather(place: str, home=None) -> ToolResult:
        assert place == "Versailles KY"
        return ToolResult(
            name="weather",
            ok=True,
            summary="Versailles, Kentucky: 48°F and overcast, wind 8 mph. Source: Open-Meteo. Observed now.",
        )

    monkeypatch.setattr("bmo.api_chat.fetch_weather", fake_weather)
    with TestClient(create_app(home, runtime=runtime)) as client:
        created = client.post(
            "/api/memories",
            json={"category": "preference", "content": "Daniel takes coffee black."},
        )
        assert created.status_code == 200
        memory_id = created.json()["id"]
        edited = client.put(
            "/api/memories/" + memory_id,
            json={"category": "preference", "content": "Daniel takes coffee black, no sugar."},
        )
        assert edited.status_code == 200
        listed = client.get("/api/memories").json()
        assert listed["memories"][0]["content"].endswith("no sugar.")

        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "What is the weather like in Versailles KY?"},
        ) as response:
            raw = "".join(response.iter_text())
        assert "Checking the weather" in raw
        assert "overcast" in raw
        assert "Open-Meteo" in raw
        assert runtime.seen
        assert "Open-Meteo" in runtime.seen[-1]["content"]
        assert "coffee black, no sugar" in runtime.seen[0]["content"]

        removed = client.delete("/api/memories/" + memory_id)
        assert removed.status_code == 200
        assert client.get("/api/memories").json()["memories"] == []


def test_unreachable_weather_does_not_invent_a_forecast(monkeypatch) -> None:
    def offline(name: str) -> list:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("bmo.tools._geocode", offline)
    result = fetch_weather("Versailles KY")
    assert result.ok is False
    assert "could not be reached" in result.summary
    assert "°F" not in result.summary
