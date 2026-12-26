from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.tools import ToolResult, fetch_news, parse_feed, plan_turn, select_categories


NPR = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>NPR Topics: News</title>
<item>
  <title>Senate Democrats add a freshman</title>
  <link>https://www.npr.org/example</link>
  <pubDate>Wed, 25 Nov 2026 12:30:47 -0500</pubDate>
</item>
</channel></rss>
"""

GOOGLE = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>artificial intelligence - Google News</title>
<item>
  <title>A new model arrives - Bloomberg.com</title>
  <link>https://news.google.com/rss/articles/example</link>
  <pubDate>Wed, 25 Nov 2026 17:49:05 GMT</pubDate>
  <source>Bloomberg.com</source>
</item>
</channel></rss>
"""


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
        yield note or "Invented headline."

    def stop(self):
        return None


def test_a_briefing_request_is_news_and_weather_is_not() -> None:
    plan = plan_turn("Give me the news briefing.")
    assert plan.asks_news is True
    assert plan.asks_weather is False
    quiet = plan_turn("What is 2 plus 2?")
    assert quiet.asks_news is False
    personal = plan_turn("I got good news today.")
    assert personal.asks_news is False


def test_a_named_category_narrows_the_briefing() -> None:
    available = ["Top Headlines", "Technology", "Artificial Intelligence"]
    assert select_categories("Give me the news briefing.", available) == available
    assert select_categories("What is the tech news?", available) == ["Technology"]
    assert select_categories("Any AI headlines?", available) == ["Artificial Intelligence"]


def test_feed_items_keep_the_publisher_and_drop_a_repeated_suffix() -> None:
    npr = parse_feed(NPR, "NPR")
    assert npr[0]["title"] == "Senate Democrats add a freshman"
    assert npr[0]["source"] == "NPR"
    assert "Nov 25" in npr[0]["when"]
    assert npr[0]["link"] == "https://www.npr.org/example"

    google = parse_feed(GOOGLE, "")
    assert google[0]["title"] == "A new model arrives"
    assert google[0]["source"] == "Bloomberg.com"


def test_unreachable_news_does_not_invent_headlines(monkeypatch) -> None:
    def offline(url: str) -> str:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("bmo.tools._get_feed", offline)
    result = fetch_news(["Top Headlines", "Technology"])
    assert result.ok is False
    assert "could not be reached" in result.summary
    assert "Source:" not in result.summary


def test_a_failed_category_stays_out_of_the_headlines(monkeypatch) -> None:
    def partial(url: str) -> str:
        if "npr.org" in url:
            return NPR
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("bmo.tools._get_feed", partial)
    result = fetch_news(["Top Headlines", "Technology"])
    assert result.ok is True
    assert "Senate Democrats add a freshman" in result.summary
    assert "Source: NPR" in result.summary
    assert "Technology\nThis category could not be reached." in result.summary


def test_briefing_is_answered_from_the_feeds(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime()

    def fake_news(categories: list[str], home=None) -> ToolResult:
        assert "Top Headlines" in categories
        return ToolResult(
            name="news",
            ok=True,
            summary="News briefing\n\nTop Headlines\n- Senate Democrats add a freshman. Source: NPR. Wed, Nov 25, 12:30 PM.",
        )

    monkeypatch.setattr("bmo.api_chat.fetch_news", fake_news)
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "Give me the news briefing."},
        ) as response:
            raw = "".join(response.iter_text())
    assert "Checking the news" in raw
    assert "Source: NPR" in raw
    assert runtime.seen
    assert "Source: NPR" in runtime.seen[-1]["content"]
