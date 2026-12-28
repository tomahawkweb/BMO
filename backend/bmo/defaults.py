"""Default local configuration. Secrets never belong in these files."""

from __future__ import annotations

SETTINGS = {
    "assistant_name": "BMO",
    "user_name": "Daniel",
    "theme": "companion",
    "memory_enabled": True,
    "cloud_enabled": False,
    "voice_name": "bmo",
    "speaking_speed": 1.0,
    "volume": 1.0,
}

PROVIDERS = {
    "active": "llama.cpp",
    "providers": [
        {
            "name": "llama.cpp",
            "kind": "local",
            "enabled": True,
            "endpoint": "http://127.0.0.1:8081",
            "model": "",
        },
        {
            "name": "ollama",
            "kind": "local",
            "enabled": False,
            "endpoint": "http://127.0.0.1:11434",
            "model": "",
        },
        {
            "name": "groq",
            "kind": "cloud",
            "enabled": False,
            "endpoint": "https://api.groq.com/openai/v1",
            "model": "llama-3.3-70b-versatile",
        },
        {
            "name": "openai",
            "kind": "cloud",
            "enabled": False,
            "endpoint": "https://api.openai.com/v1",
            "model": "gpt-6-luna",
        },
    ],
}

PREFERENCES = {
    "briefing_enabled": False,
    "briefing_time": "07:30",
    "home_place": "",
    "last_weather_place": "",
    "news_categories": [
        "World",
        "Top Headlines",
        "Technology",
        "Artificial Intelligence",
    ],
    "music_assistant_url": "http://127.0.0.1:8095",
    "music_player_name": "Surface Duo",
}
