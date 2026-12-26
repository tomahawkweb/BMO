from pathlib import Path

from fastapi.testclient import TestClient

from bmo.diagnostics import _filesystem_from_mounts, recommend
from bmo.home import BmoHome, ensure_layout
from bmo.main import create_app


def test_mount_table_identifies_the_exfat_volume(tmp_path: Path) -> None:
    home = tmp_path / "USB20FD" / "BMO"
    table = "/dev/disk4s1 on {} (exfat, local, nodev, noowners)\n".format(tmp_path / "USB20FD")
    mount_path, filesystem = _filesystem_from_mounts(table, home)
    assert mount_path == tmp_path / "USB20FD"
    assert filesystem == "ExFAT"


def test_low_free_memory_prefers_a_smaller_model() -> None:
    text = recommend(
        memory_gb=8.0,
        model_count=1,
        removable=True,
        internet=True,
        llama_present=True,
        available_gb=1.3,
    )
    assert "1.5B" in text
    assert "1.3 GB is free" in text


def test_recommendation_for_this_class_of_laptop() -> None:
    text = recommend(
        memory_gb=8.0,
        model_count=0,
        removable=True,
        internet=False,
        llama_present=False,
    )
    assert "3B to 4B" in text
    assert "GGUF" in text
    assert "removable" in text
    assert "unreachable" in text


def test_diagnostics_endpoint_uses_the_given_home(tmp_path: Path, monkeypatch) -> None:
    home = BmoHome(root=tmp_path / "BMO", source="volume")
    home.root.parent.mkdir(parents=True, exist_ok=True)
    ensure_layout(home)
    model = home.models_dir / "llm" / "demo.gguf"
    model.write_bytes(b"gguf")

    monkeypatch.setattr(
        "bmo.diagnostics._internet",
        lambda: __import__("bmo.diagnostics", fromlist=["InternetReport"]).InternetReport(
            reachable=False, summary="Offline. Live news and research are unavailable."
        ),
    )
    monkeypatch.setattr(
        "bmo.diagnostics._volume_facts",
        lambda root: ("ExFAT", True),
    )

    with TestClient(create_app(home)) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["database"] == "ok"
        assert health.json()["home"] == str(home.root)

        report = client.get("/api/diagnostics")
        assert report.status_code == 200
        body = report.json()
        assert body["assistant"] == "BMO"
        assert body["user_name"] == "Daniel"
        assert body["storage"]["filesystem"] == "ExFAT"
        assert body["storage"]["removable"] is True
        assert body["models"][0]["name"] == "demo.gguf"
        assert body["internet"]["reachable"] is False
        assert "api_key" not in report.text
