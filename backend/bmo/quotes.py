"""BMO quotes kept for later programming.

Templates use {user} wherever the show said Finn or Jake. The current user
name is filled in when quotes are read.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from bmo.home import BmoHome, repo_root, write_json
from bmo.voice import spoken_text

CATALOG_NAME = "bmo-quotes.json"
OMITTED = (
    "Yes, Finn. It goes in my butt.",
    "My alarm says it's time for Finn's bath. Finn, get naked.",
)


def catalog_path() -> Path:
    return repo_root() / "shared" / CATALOG_NAME


def home_catalog_path(home: BmoHome) -> Path:
    return home.data_dir / "quotes" / CATALOG_NAME


def load_catalog(path: Path | None = None) -> dict[str, Any]:
    source = catalog_path() if path is None else path
    with source.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("quotes"), list):
        raise ValueError("Expected a quotes catalog in {}".format(source))
    return data


def personalize_text(text: str, user_name: str) -> str:
    name = user_name.strip() or "Daniel"
    spoken = text.replace("{user}", name)
    spoken = re.sub(r"\bFinn\b", name, spoken)
    spoken = re.sub(r"\bJake\b", name, spoken)
    return spoken


def personalized_quotes(user_name: str, path: Path | None = None) -> list[dict[str, str]]:
    catalog = load_catalog(path)
    spoken: list[dict[str, str]] = []
    for item in catalog["quotes"]:
        if not isinstance(item, dict):
            continue
        text = spoken_text(personalize_text(str(item.get("text") or ""), user_name))
        spoken.append(
            {
                "id": str(item.get("id") or ""),
                "season": str(item.get("season") or ""),
                "origin": str(item.get("origin") or ""),
                "text": text,
            }
        )
    return spoken


def ensure_quote_catalog(home: BmoHome) -> Path:
    destination = home_catalog_path(home)
    destination.parent.mkdir(parents=True, exist_ok=True)
    write_json(destination, load_catalog())
    return destination
