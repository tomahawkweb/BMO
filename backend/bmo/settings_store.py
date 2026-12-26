"""Voice and companion settings stored with the local home."""

from __future__ import annotations

from bmo.defaults import SETTINGS
from bmo.home import BmoHome, read_json, write_json


def read_settings(home: BmoHome) -> dict:
    try:
        data = read_json(home.config_dir / "settings.json")
    except (OSError, ValueError):
        data = {}
    merged = dict(SETTINGS)
    merged.update(data)
    merged["speaking_speed"] = _clamp_float(merged.get("speaking_speed"), 0.6, 1.6, 1.0)
    merged["volume"] = _clamp_float(merged.get("volume"), 0.0, 1.0, 1.0)
    merged["voice_name"] = "bmo"
    merged["user_name"] = str(merged.get("user_name") or SETTINGS["user_name"])
    merged["assistant_name"] = "BMO"
    merged["memory_enabled"] = bool(merged.get("memory_enabled", True))
    merged["cloud_enabled"] = bool(merged.get("cloud_enabled", False))
    return merged


def update_settings(home: BmoHome, changes: dict) -> dict:
    current = read_settings(home)
    if "user_name" in changes and str(changes["user_name"]).strip():
        current["user_name"] = str(changes["user_name"]).strip()[:80]
    if "memory_enabled" in changes:
        current["memory_enabled"] = bool(changes["memory_enabled"])
    if "cloud_enabled" in changes:
        current["cloud_enabled"] = bool(changes["cloud_enabled"])
    if "voice_name" in changes:
        current["voice_name"] = "bmo"
    if "speaking_speed" in changes:
        current["speaking_speed"] = _clamp_float(changes["speaking_speed"], 0.6, 1.6, 1.0)
    if "volume" in changes:
        current["volume"] = _clamp_float(changes["volume"], 0.0, 1.0, 1.0)
    write_json(home.config_dir / "settings.json", current)
    return current


def _clamp_float(value: object, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))
