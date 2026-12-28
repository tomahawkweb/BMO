"""Local music files BMO can play on the companion device."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

from bmo.music_assistant import music_duck, music_hold, music_release, music_status

AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


def mount_music(app: FastAPI) -> None:
    @app.get("/api/music")
    def list_music(request: Request) -> dict:
        tracks = [_present(path) for path in _tracks(request.app.state.home.music_dir)]
        return {"tracks": tracks}

    @app.get("/api/music/status")
    def music_now(request: Request) -> dict:
        return music_status(request.app.state.home)

    @app.post("/api/music/hold")
    def hold_music(request: Request) -> dict:
        return music_hold(request.app.state.home, _listen_state(request))

    @app.post("/api/music/duck")
    def duck_music(request: Request) -> dict:
        return music_duck(request.app.state.home, _listen_state(request))

    @app.post("/api/music/release")
    def release_music(request: Request) -> dict:
        return music_release(request.app.state.home, _listen_state(request))

    @app.get("/api/music/{track_id}")
    def play_music(track_id: str, request: Request) -> FileResponse:
        for path in _tracks(request.app.state.home.music_dir):
            if path.stem == track_id or path.name == track_id:
                return FileResponse(path, filename=path.name)
        raise HTTPException(status_code=404, detail="That track is not in BMO's music folder.")


def _tracks(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES and not path.name.startswith("._")
    )


def _present(path: Path) -> dict:
    return {"id": path.stem, "title": path.stem.replace("_", " "), "filename": path.name}


def _listen_state(request: Request) -> dict:
    state = getattr(request.app.state, "music_listen", None)
    if not isinstance(state, dict):
        state = {"held": False, "ducked": False, "duck_volume": None, "allow_resume": True}
        request.app.state.music_listen = state
    return state
