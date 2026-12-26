"""Local music files BMO can play on the companion device."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


def mount_music(app: FastAPI) -> None:
    @app.get("/api/music")
    def list_music(request: Request) -> dict:
        tracks = [_present(path) for path in _tracks(request.app.state.home.music_dir)]
        return {"tracks": tracks}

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
