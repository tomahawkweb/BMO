"""Optional cloud chat models. Used only when cloud is on and a key is present."""

from __future__ import annotations

from typing import Iterator

import httpx

from bmo.home import BmoHome, read_json
from bmo.runtime import ModelSnapshot
from bmo.secrets import secret
from bmo.sse_parse import iter_content_deltas
from bmo.settings_store import read_settings

CLOUD_PROVIDERS = {
    "groq": {
        "secret": "groq_api_key",
        "endpoint": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
    },
    "openai": {
        "secret": "openai_api_key",
        "endpoint": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
}


class CloudRuntime:
    def __init__(self, home: BmoHome, provider: str) -> None:
        spec = CLOUD_PROVIDERS[provider]
        configured = _provider_config(home, provider)
        self.home = home
        self.provider = provider
        self.endpoint = str(configured.get("endpoint") or spec["endpoint"]).rstrip("/")
        self.model = str(configured.get("model") or spec["model"])
        self._secret_name = spec["secret"]

    def snapshot(self) -> ModelSnapshot:
        if not secret(self.home, self._secret_name):
            return ModelSnapshot(
                status="missing",
                model=self.model,
                detail="The {} key is not stored on this computer yet.".format(self.provider),
            )
        return ModelSnapshot(
            status="ready",
            model=self.model,
            detail="Cloud model ready.",
        )

    def ensure_started(self) -> None:
        if not secret(self.home, self._secret_name):
            raise RuntimeError("The {} key is not stored on this computer yet.".format(self.provider))

    def stream(self, messages: list[dict]) -> Iterator[str]:
        key = secret(self.home, self._secret_name)
        if not key:
            raise RuntimeError("The {} key is not stored on this computer yet.".format(self.provider))
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "temperature": 0.7,
            "max_tokens": 400,
        }
        headers = {"Authorization": "Bearer {}".format(key)}
        url = "{}/chat/completions".format(self.endpoint)
        with httpx.Client(timeout=httpx.Timeout(120.0, connect=8.0)) as client:
            with client.stream("POST", url, json=body, headers=headers) as response:
                response.raise_for_status()
                yield from iter_content_deltas(response.iter_lines())

    def stop(self) -> None:
        return None


def choose_runtime(home: BmoHome):
    from bmo.runtime import LlamaCppRuntime

    settings = read_settings(home)
    if not settings.get("cloud_enabled"):
        return LlamaCppRuntime(home)
    for name in ("groq", "openai"):
        spec = CLOUD_PROVIDERS[name]
        if secret(home, spec["secret"]):
            return CloudRuntime(home, name)
    return LlamaCppRuntime(home)


def _provider_config(home: BmoHome, name: str) -> dict:
    try:
        data = read_json(home.config_dir / "providers.json")
    except (OSError, ValueError):
        return {}
    for provider in data.get("providers", []):
        if provider.get("name") == name:
            return provider if isinstance(provider, dict) else {}
    return {}
