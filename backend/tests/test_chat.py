from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from bmo.chat_store import open_latest, start_conversation
from bmo.db import init_db
from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.prompt import conversation_messages, greeting, local_prompt, recent_history, system_prompt
from bmo.sse_parse import iter_content_deltas
from sqlalchemy.orm import Session


class FakeRuntime:
    def __init__(self, tokens, fail=None):
        self.tokens = tokens
        self.fail = fail
        self.started = False
        self.seen = []

    def snapshot(self):
        class Snap:
            status = "ready" if self.started else "stopped"
            model = "fake.gguf"
            detail = "Local model ready." if self.started else "Waiting."

        snap = Snap()
        snap.status = "ready" if self.started else "stopped"
        return snap

    def ensure_started(self):
        if self.fail:
            raise RuntimeError(self.fail)
        self.started = True

    def stream(self, messages):
        self.seen = messages
        for token in self.tokens:
            yield token

    def stop(self):
        self.started = False


def test_greeting_follows_the_time_of_day() -> None:
    assert greeting("Daniel", datetime(2026, 11, 25, 8, 0)).startswith("Good morning, Daniel!")
    assert greeting("Daniel", datetime(2026, 11, 25, 14, 0)).startswith("Good afternoon, Daniel!")
    assert greeting("Daniel", datetime(2026, 11, 25, 20, 0)).startswith("Good evening, Daniel!")
    assert "briefing" not in greeting("Daniel", datetime(2026, 11, 25, 8, 0))


def test_system_prompt_forbids_invented_actions() -> None:
    text = system_prompt("Daniel")
    assert "Never claim" in text
    assert "Daniel" in text


def test_openai_stream_parser_reads_tokens_and_stops() -> None:
    lines = [
        'data: {"choices":[{"delta":{"content":"Hello"}}]}',
        'data: {"choices":[{"delta":{"content":" Daniel"}}]}',
        "data: [DONE]",
        'data: {"choices":[{"delta":{"content":"ignored"}}]}',
    ]
    assert "".join(iter_content_deltas(lines)) == "Hello Daniel"


def test_openai_stream_parser_raises_on_model_error() -> None:
    lines = ['data: {"error":{"message":"context full"}}']
    try:
        list(iter_content_deltas(lines))
    except RuntimeError as exc:
        assert "context full" in str(exc)
    else:
        raise AssertionError("expected the model error to surface")


def test_conversation_roundtrip_and_stream(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime(["BMO ", "is here."])
    with TestClient(create_app(home, runtime=runtime)) as client:
        opened = client.post("/api/conversations/open")
        assert opened.status_code == 200
        body = opened.json()
        assert body["messages"][0]["content"].endswith("Ready to see what the day has in store?")
        conversation_id = body["id"]

        again = client.post("/api/conversations/open")
        assert again.json()["id"] == conversation_id

        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "What can you do?"},
        ) as response:
            raw = "".join(chunk for chunk in response.iter_text())
        assert "event: token" in raw
        assert "BMO " in raw
        assert "is here." in raw
        assert runtime.seen[0]["role"] == "system"
        assert runtime.seen[-1]["content"] == "What can you do?"

        stored = client.post("/api/conversations/open").json()
        assert stored["title"] == "What can you do?"
        assert stored["messages"][-1]["content"] == "BMO is here."


def test_model_failure_is_reported_and_user_text_is_kept(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    runtime = FakeRuntime([], fail="No GGUF model is stored on the portable home.")
    with TestClient(create_app(home, runtime=runtime)) as client:
        conversation_id = client.post("/api/conversations/open").json()["id"]
        with client.stream(
            "POST",
            "/api/conversations/{}/messages".format(conversation_id),
            json={"content": "Hello"},
        ) as response:
            raw = "".join(response.iter_text())
        assert "event: error" in raw
        assert "No GGUF model" in raw
        stored = client.post("/api/conversations/open").json()
        assert stored["messages"][-1]["role"] == "user"
        assert stored["messages"][-1]["content"] == "Hello"


def test_prompt_omits_empty_history() -> None:
    messages = conversation_messages([], "Daniel")
    assert messages == [{"role": "system", "content": system_prompt("Daniel")}]


def test_long_history_keeps_only_the_recent_turns() -> None:
    history = [{"role": "user", "content": "old turn {}".format(index)} for index in range(20)]
    history.append({"role": "user", "content": "tell me a joke"})
    trimmed = recent_history(history)
    assert trimmed[-1]["content"] == "tell me a joke"
    assert len(trimmed) <= 8
    assert all(item["content"] != "old turn 0" for item in trimmed)
    prompt = conversation_messages(history, "Daniel")
    assert prompt[-1]["content"] == "tell me a joke"


def test_cloud_history_keeps_more_of_the_current_talk() -> None:
    history = [{"role": "user", "content": "old turn {}".format(index)} for index in range(20)]
    history.append({"role": "user", "content": "what did I ask first?"})
    prompt = conversation_messages(history, "Daniel", cloud=True)
    spoken = [item["content"] for item in prompt if item["role"] == "user"]
    assert "old turn 0" in spoken
    assert spoken[-1] == "what did I ask first?"
    local = local_prompt(prompt)
    local_spoken = [item["content"] for item in local if item["role"] == "user"]
    assert "old turn 0" not in local_spoken
    assert local_spoken[-1] == "what did I ask first?"
    assert len(local_spoken) <= 8


def test_database_keeps_a_started_thread(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    engine = init_db(home.database_path)
    with Session(engine) as session:
        first = start_conversation(session, home)
        second = open_latest(session, home)
        assert first.id == second.id
    engine.dispose()
