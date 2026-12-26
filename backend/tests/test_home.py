from pathlib import Path

from bmo.home import discover_home, ensure_layout, read_json


def test_env_home_wins_over_volumes(tmp_path: Path) -> None:
    marked = tmp_path / "VOL" / "BMO"
    marked.mkdir(parents=True)
    (marked / "bmo.home").write_text("version=1\n", encoding="utf-8")
    chosen = tmp_path / "explicit"
    home = discover_home(
        environ={"BMO_HOME": str(chosen)},
        mounts=[tmp_path],
        fallback=tmp_path / "fallback",
    )
    assert home.root == chosen.resolve()
    assert home.source == "env"


def test_marked_volume_is_discovered(tmp_path: Path) -> None:
    volume = tmp_path / "USB20FD"
    home_dir = volume / "BMO"
    home_dir.mkdir(parents=True)
    (home_dir / "bmo.home").write_text("version=1\n", encoding="utf-8")
    home = discover_home(environ={}, mounts=[tmp_path], fallback=tmp_path / "fallback")
    assert home.root == home_dir.resolve()
    assert home.source == "volume"
    assert home.volume_label == "USB20FD"


def test_fallback_when_nothing_is_marked(tmp_path: Path) -> None:
    (tmp_path / "EMPTY").mkdir()
    fallback = tmp_path / "local-bmo"
    home = discover_home(environ={}, mounts=[tmp_path], fallback=fallback)
    assert home.root == fallback.resolve()
    assert home.source == "fallback"


def test_boot_volume_is_ignored(tmp_path: Path, monkeypatch) -> None:
    boot = tmp_path / "boot"
    boot.mkdir()
    marked = boot / "BMO"
    marked.mkdir()
    (marked / "bmo.home").write_text("version=1\n", encoding="utf-8")
    monkeypatch.setattr("bmo.home._is_boot_volume", lambda path: path == boot)
    fallback = tmp_path / "fallback"
    home = discover_home(environ={}, mounts=[tmp_path], fallback=fallback)
    assert home.source == "fallback"


def test_layout_writes_defaults_once(tmp_path: Path) -> None:
    from bmo.home import BmoHome

    home = BmoHome(root=tmp_path / "BMO", source="init")
    ensure_layout(home)
    settings = home.config_dir / "settings.json"
    settings.write_text('{"assistant_name": "Kept"}\n', encoding="utf-8")
    ensure_layout(home)
    assert read_json(settings)["assistant_name"] == "Kept"
    providers = read_json(home.config_dir / "providers.json")
    assert "api_key" not in str(providers)
    assert (home.root / "bmo.home").is_file()
    assert (home.models_dir / "llm").is_dir()
