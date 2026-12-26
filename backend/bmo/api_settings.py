"""Read and update companion settings, including voice, speed, and volume."""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Request
from pydantic import BaseModel, Field

from bmo.cloud_runtime import choose_runtime
from bmo.secrets import key_status
from bmo.settings_store import read_settings, update_settings
from bmo.tools import live_sources
from bmo.voice import piper_voices


class SettingsIn(BaseModel):
    user_name: Optional[str] = Field(default=None, max_length=80)
    memory_enabled: Optional[bool] = None
    cloud_enabled: Optional[bool] = None
    voice_name: Optional[str] = Field(default=None, max_length=200)
    speaking_speed: Optional[float] = None
    volume: Optional[float] = None


def mount_settings(app: FastAPI) -> None:
    @app.get("/api/settings")
    def settings(request: Request) -> dict:
        home = request.app.state.home
        payload = read_settings(home)
        payload["voices"] = [path.stem for path in piper_voices(home)]
        payload["keys"] = key_status(home)
        payload["live"] = live_sources(home)
        return payload

    @app.put("/api/settings")
    def save_settings(body: SettingsIn, request: Request) -> dict:
        changes = {key: value for key, value in body.model_dump().items() if value is not None}
        home = request.app.state.home
        payload = update_settings(home, changes)
        if "cloud_enabled" in changes:
            previous = getattr(request.app.state, "runtime", None)
            request.app.state.runtime = choose_runtime(home)
            if previous is not None and previous is not request.app.state.runtime:
                previous.stop()
        payload["voices"] = [path.stem for path in piper_voices(home)]
        payload["keys"] = key_status(home)
        payload["live"] = live_sources(home)
        return payload
