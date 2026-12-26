from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.tools import ToolResult, fetch_research, plan_turn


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
        yield note or "Invented biography."

    def stop(self):
        return None


def test_lookup_questions_are_research_and_chat_is_not() -> None:
    looked = plan_turn("Look up Versailles, Kentucky")
    assert looked.research_topic == "Versailles, Kentucky"
    assert looked.asks_weather is False
    assert looked.asks_news is False

    person = plan_turn("Who is Abraham Lincoln?")
    assert person.research_topic == "Abraham Lincoln"

    assert plan_turn("What is 2 plus 2?").research_topic is None
    assert plan_turn("Who are you?").research_topic is None
    weather = plan_turn("What is the weather like in Versailles KY?")
    assert weather.asks_weather is True
    assert weather.research_topic is None
    assert plan_turn("Give me the news briefing.").research_topic is None


def test_unreachable_research_does_not_invent_a_page(monkeypatch) -> None:
    def offline(query: str) -> str:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("bmo.tools._wiki_search", offline)
    result = fetch_research("Versailles, Kentucky")
    assert result.ok is False
    assert "could not be reached" in result.summary
    assert "Source: Wikipedia" not in result.summary
    assert "Woodford" not in result.summary


def test_a_miss_names_the_topic_and_stops(monkeypatch) -> None:
    monkeypatch.setattr("bmo.tools._wiki_search", lambda query: "")
    result = fetch_research("zzzz-not-a-page")
    assert result.ok is False
    assert result.summary == "No Wikipedia page matched zzzz-not-a-page."


def test_a_summary_keeps_the_wikipedia_wording(monkeypatch) -> None:
    monkeypatch.setattr("bmo.tools._wiki_search", lambda query: "Versailles, Kentucky")
    monkeypatch.setattr(
        "bmo.tools._wiki_summary",
        lambda title: {
            "type": "standard",
            "title": title,
            "description": "City in Kentucky, United States",
            "extract": "Versailles is a home rule-class city in Woodford County, Kentucky.",
            "timestamp": "2026-11-22T09:14:06Z",
            "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Versailles,_Kentucky"}},
        },
    )
    result = fetch_research("Versailles, Kentucky")
    assert result.ok is True
    assert "Woodford County, Kentucky" in result.summary
    assert "Source: Wikipedia" in result.summary
    assert "https://en.wikipedia.org/wiki/Versailles,_Kentucky" in result.summary


def test_lookup_is_answered_from_wikipedia(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_research(topic: str) -> ToolResult:
        assert topic == "Versailles, Kentucky"
        return ToolResult(
            name="research",
            ok=True,
            summary="Versailles, Kentucky (City in Kentucky, United States): Versailles is in Woodford County.\n\nSource: Wikipedia. Updated Sat, Nov 22, 4:14 AM.",
        )

    monkeypatch.setattr("bmo.api_chat.fetch_research", fake_research)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "Look up Versailles, Kentucky"},
        ) as response:
            raw = "".join(response.iter_text())
    assert "Looking up Versailles, Kentucky" in raw
    assert "Woodford County" in raw
    assert "Source: Wikipedia" in raw
    assert runtime.seen
    assert "Source: Wikipedia" in runtime.seen[-1]["content"]
