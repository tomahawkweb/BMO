"""Find and prepare BMO's local home.

The home directory holds configuration, the database, models, and logs.
Application code stays on the computer's internal disk.
"""

from __future__ import annotations

import json
import os
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional, Sequence

from bmo.defaults import PREFERENCES, PROVIDERS, SETTINGS

MARKER = "bmo.home"
DIR_NAME = "BMO"


@dataclass(frozen=True)
class BmoHome:
    root: Path
    source: str

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "database" / "bmo.db"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def models_dir(self) -> Path:
        return self.root / "models"

    @property
    def music_dir(self) -> Path:
        return self.data_dir / "music"

    @property
    def volume_label(self) -> Optional[str]:
        parent = self.root.parent
        if parent == self.root:
            return None
        return parent.name


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_fallback() -> Path:
    return repo_root() / DIR_NAME


def mount_roots() -> list[Path]:
    system = platform.system()
    if system == "Darwin":
        return [Path("/Volumes")]
    if system == "Windows":
        return [
            Path("{}:/".format(letter))
            for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            if Path("{}:/".format(letter)).exists()
        ]
    return [Path("/media"), Path("/run/media"), Path("/mnt")]


def discover_home(
    environ: Optional[Mapping[str, str]] = None,
    mounts: Optional[Sequence[Path]] = None,
    fallback: Optional[Path] = None,
) -> BmoHome:
    env = os.environ if environ is None else environ
    explicit = env.get("BMO_HOME", "").strip()
    if explicit:
        return BmoHome(root=Path(explicit).expanduser().resolve(), source="env")

    found = find_marked_homes(mount_roots() if mounts is None else list(mounts))
    if len(found) == 1:
        return BmoHome(root=found[0], source="volume")
    return BmoHome(
        root=(default_fallback() if fallback is None else fallback).resolve(),
        source="fallback",
    )


def find_marked_homes(mounts: Sequence[Path]) -> list[Path]:
    found: list[Path] = []
    for mount_root in mounts:
        if not mount_root.exists():
            continue
        try:
            entries = list(mount_root.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if _is_boot_volume(entry):
                continue
            marker = entry / DIR_NAME / MARKER
            if marker.is_file():
                found.append(marker.parent.resolve())
    return sorted(found)


def ensure_layout(home: BmoHome) -> None:
    for path in (
        home.config_dir,
        home.data_dir / "database",
        home.data_dir / "memory",
        home.data_dir / "conversations",
        home.data_dir / "documents",
        home.data_dir / "music",
        home.data_dir / "quotes",
        home.data_dir / "vector-store",
        home.models_dir / "llm",
        home.models_dir / "speech-to-text",
        home.models_dir / "text-to-speech",
        home.logs_dir,
        home.root / "launchers",
    ):
        path.mkdir(parents=True, exist_ok=True)

    marker = home.root / MARKER
    if not marker.exists():
        marker.write_text("version=1\n", encoding="utf-8")

    _write_json_if_missing(home.config_dir / "settings.json", SETTINGS)
    _write_json_if_missing(home.config_dir / "providers.json", PROVIDERS)
    _write_json_if_missing(home.config_dir / "preferences.json", PREFERENCES)
    _write_json_if_missing(home.config_dir / "secrets.json", {name: "" for name in (
        "newsapi_key",
        "openweather_key",
        "groq_api_key",
        "openai_api_key",
        "music_assistant_token",
        "music_assistant_url",
    )})
    _merge_missing_settings(home.config_dir / "settings.json")
    _merge_missing_preferences(home.config_dir / "preferences.json")
    _merge_missing_providers(home.config_dir / "providers.json")
    from bmo.quotes import ensure_quote_catalog

    ensure_quote_catalog(home)


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Expected an object in {}".format(path))
    return data


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def borrowed_model_roots(environ: Optional[Mapping[str, str]] = None) -> list[Path]:
    """Reuse Shelby model folders when BMO's own home has none yet."""
    env = os.environ if environ is None else environ
    roots: list[Path] = []
    explicit = env.get("SHELBY_HOME", "").strip()
    if explicit:
        roots.append(Path(explicit).expanduser())
    roots.append(Path("/Users/vision/Documents/usbfun/SHELBY"))
    volumes = Path("/Volumes")
    if volumes.exists():
        try:
            for entry in volumes.iterdir():
                roots.append(entry / "SHELBY")
        except OSError:
            pass
    return roots


def _write_json_if_missing(path: Path, payload: dict) -> None:
    if path.exists():
        return
    write_json(path, payload)


def _merge_missing_settings(path: Path) -> None:
    try:
        data = read_json(path)
    except (OSError, ValueError):
        write_json(path, dict(SETTINGS))
        return
    changed = False
    for key, value in SETTINGS.items():
        if key not in data:
            data[key] = value
            changed = True
    if changed:
        write_json(path, data)


def _merge_missing_preferences(path: Path) -> None:
    try:
        data = read_json(path)
    except (OSError, ValueError):
        write_json(path, dict(PREFERENCES))
        return
    changed = False
    for key, value in PREFERENCES.items():
        if key not in data:
            data[key] = value
            changed = True
    categories = data.get("news_categories")
    if isinstance(categories, list) and "World" not in [str(item) for item in categories]:
        data["news_categories"] = ["World"] + [str(item) for item in categories]
        changed = True
    if changed:
        write_json(path, data)


def _merge_missing_providers(path: Path) -> None:
    try:
        data = read_json(path)
    except (OSError, ValueError):
        write_json(path, dict(PROVIDERS))
        return
    existing = data.get("providers")
    if not isinstance(existing, list):
        existing = []
    names = {str(item.get("name")) for item in existing if isinstance(item, dict)}
    changed = False
    for provider in PROVIDERS["providers"]:
        if provider["name"] not in names:
            existing.append(dict(provider))
            changed = True
    if changed:
        data["providers"] = existing
        write_json(path, data)


def _is_boot_volume(path: Path) -> bool:
    try:
        return os.path.samefile(path, "/")
    except OSError:
        return False
