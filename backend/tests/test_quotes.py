from pathlib import Path

from fastapi.testclient import TestClient

from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app
from bmo.quotes import OMITTED, home_catalog_path, load_catalog, personalized_quotes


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
        yield "Ready."

    def stop(self):
        return None


def test_omitted_quotes_are_not_stored() -> None:
    texts = [item["text"] for item in load_catalog()["quotes"]]
    for omitted in OMITTED:
        assert omitted not in texts
        assert omitted.replace("Finn", "Daniel") not in texts
    joined = " ".join(texts)
    assert "goes in my butt" not in joined
    assert "get naked" not in joined
    assert "Finn's bath" not in joined


def test_finn_and_jake_are_replaced_with_the_user_name() -> None:
    quotes = personalized_quotes("Daniel")
    texts = [item["text"] for item in quotes]
    assert all("Finn" not in text for text in texts)
    assert all("Jake" not in text for text in texts)
    assert all("{user}" not in text for text in texts)
    assert "Use the combo move, Daniel! The combo move!" in texts
    assert "No, I do not play such games... with Daniel." in texts
    assert "My face! Daniel! Daniel! Kiss my face!" in texts
    assert "If anyone tries to hurt Daniel, I will kill them." in texts
    assert "Daniel, you dumb- you dumb- you dumb- you du- man!" in texts
    assert "My alarm says it's time for bed." in texts


def test_home_layout_writes_the_quote_catalog(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="test")
    ensure_layout(home)
    stored = home_catalog_path(home)
    assert stored.is_file()
    assert load_catalog(stored)["quotes"]


def test_quotes_api_uses_the_saved_user_name(tmp_path: Path) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="test")
    ensure_layout(home)
    client = TestClient(create_app(home=home, runtime=FakeRuntime()))
    client.put("/api/settings", json={"user_name": "Daniel"})
    body = client.get("/api/quotes").json()
    assert body["user_name"] == "Daniel"
    assert body["count"] == len(body["quotes"])
    texts = [item["text"] for item in body["quotes"]]
    assert "Use the combo move, Daniel! The combo move!" in texts
    assert "No, I do not play such games... with Daniel." in texts
    assert "My face! Daniel! Daniel! Kiss my face!" in texts
    assert "My alarm says it's time for bed." in texts
    assert all("Finn" not in text for text in texts)
    assert all("Jake" not in text for text in texts)
