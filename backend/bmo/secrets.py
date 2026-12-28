"""API keys stay in the local home or the environment. They are never logged."""

from __future__ import annotations

import os
from typing import Mapping, Optional

from bmo.home import BmoHome, read_json

SECRET_FIELDS = {
    "newsapi_key": ("NEWSAPI_KEY", "NEWS_API_KEY"),
    "openweather_key": ("OPENWEATHER_API_KEY", "WEATHER_API_KEY"),
    "groq_api_key": ("GROQ_API_KEY",),
    "openai_api_key": ("OPENAI_API_KEY",),
    "music_assistant_token": ("MUSIC_ASSISTANT_TOKEN",),
    "music_assistant_url": ("MUSIC_ASSISTANT_URL",),
}

EMPTY_SECRETS = {name: "" for name in SECRET_FIELDS}


def read_secrets(home: Optional[BmoHome] = None, environ: Optional[Mapping[str, str]] = None) -> dict:
    env = os.environ if environ is None else environ
    stored = dict(EMPTY_SECRETS)
    if home is not None:
        path = home.config_dir / "secrets.json"
        if path.is_file():
            try:
                data = read_json(path)
            except (OSError, ValueError):
                data = {}
            for name in SECRET_FIELDS:
                stored[name] = str(data.get(name) or "").strip()
    resolved = {}
    for name, env_names in SECRET_FIELDS.items():
        value = ""
        for env_name in env_names:
            candidate = str(env.get(env_name) or "").strip()
            if candidate:
                value = candidate
                break
        resolved[name] = value or stored[name]
    return resolved


def secret(home: Optional[BmoHome], name: str, environ: Optional[Mapping[str, str]] = None) -> str:
    return read_secrets(home, environ).get(name, "")


def key_status(home: Optional[BmoHome] = None, environ: Optional[Mapping[str, str]] = None) -> dict:
    values = read_secrets(home, environ)
    return {name: bool(values.get(name)) for name in SECRET_FIELDS}
