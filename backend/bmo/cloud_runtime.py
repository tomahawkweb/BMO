"""Optional cloud chat models. Used only when cloud is on and a key is present."""

from __future__ import annotations

import os
from typing import Iterator

import httpx

from bmo.home import BmoHome, read_json
from bmo.prompt import local_prompt
from bmo.runtime import LlamaCppRuntime, ModelSnapshot, llama_available
from bmo.secrets import secret
from bmo.sse_parse import iter_content_deltas
from bmo.settings_store import read_settings

CLOUD_PROVIDERS = {
    "openai": {
        "secret": "openai_api_key",
        "endpoint": "https://api.openai.com/v1",
        "model": "gpt-6-luna",
    },
    "groq": {
        "secret": "groq_api_key",
        "endpoint": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
    },
}


class CloudRuntime:
    uses_cloud = True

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
        body = _request_body(self.provider, self.model, messages)
        headers = {"Authorization": "Bearer {}".format(key)}
        url = "{}/chat/completions".format(self.endpoint)
        with httpx.Client(timeout=httpx.Timeout(120.0, connect=8.0)) as client:
            with client.stream("POST", url, json=body, headers=headers) as response:
                if response.status_code >= 400:
                    detail = response.read().decode("utf-8", errors="replace")
                    raise RuntimeError(_error_detail(detail) or "The cloud model returned an error.")
                yield from iter_content_deltas(response.iter_lines())

    def stop(self) -> None:
        return None


class FallbackRuntime:
    """Cloud chat first, then the local llama.cpp model if the cloud call fails."""

    uses_cloud = True

    def __init__(self, primary: CloudRuntime, local: LlamaCppRuntime) -> None:
        self.primary = primary
        self.local = local
        self._using_local = False

    def snapshot(self) -> ModelSnapshot:
        cloud = self.primary.snapshot()
        if cloud.status == "ready" and not self._using_local:
            return ModelSnapshot(
                status="ready",
                model=cloud.model,
                detail="Cloud model ready. Local llama.cpp stays available as fallback.",
            )
        local = self.local.snapshot()
        if local.status == "ready":
            return local
        return cloud if cloud.status != "ready" else local

    def ensure_started(self) -> None:
        try:
            self.primary.ensure_started()
            self._using_local = False
        except Exception:
            self.local.ensure_started()
            self._using_local = True

    def stream(self, messages: list[dict]) -> Iterator[str]:
        if self._using_local:
            yield from self.local.stream(local_prompt(messages))
            return
        yielded = False
        try:
            for token in self.primary.stream(messages):
                yielded = True
                yield token
            if not yielded:
                raise RuntimeError("The cloud model returned an empty reply.")
        except Exception:
            if yielded:
                raise
            self.local.ensure_started()
            self._using_local = True
            yield from self.local.stream(local_prompt(messages))

    def stop(self) -> None:
        self.primary.stop()
        self.local.stop()


def cloud_requested(home: BmoHome) -> bool:
    flag = str(os.environ.get("BMO_CLOUD_ENABLED") or "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    if flag in ("0", "false", "no", "off"):
        return False
    if read_settings(home).get("cloud_enabled"):
        return True
    has_key = bool(secret(home, "openai_api_key") or secret(home, "groq_api_key"))
    return has_key and not llama_available(home)


def choose_runtime(home: BmoHome):
    local = LlamaCppRuntime(home)
    if not cloud_requested(home):
        return local
    for name in ("openai", "groq"):
        spec = CLOUD_PROVIDERS[name]
        if secret(home, spec["secret"]):
            return FallbackRuntime(CloudRuntime(home, name), local)
    return local


def _request_body(provider: str, model: str, messages: list[dict]) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "stream": True,
        "temperature": 0.7,
    }
    if provider == "openai":
        body["max_completion_tokens"] = 400
        body["reasoning_effort"] = "none"
    else:
        body["max_tokens"] = 400
    return body


def _error_detail(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    try:
        import json

        payload = json.loads(text)
    except ValueError:
        return text[:300]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or text)[:300]
    return text[:300]


def _provider_config(home: BmoHome, name: str) -> dict:
    try:
        data = read_json(home.config_dir / "providers.json")
    except (OSError, ValueError):
        return {}
    for provider in data.get("providers", []):
        if provider.get("name") == name:
            return provider if isinstance(provider, dict) else {}
    return {}
