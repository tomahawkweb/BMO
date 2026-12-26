"""Quote catalog for later companion programming."""

from __future__ import annotations

from fastapi import FastAPI, Request

from bmo.chat_store import user_name
from bmo.quotes import personalized_quotes


def mount_quotes(app: FastAPI) -> None:
    @app.get("/api/quotes")
    def quotes(request: Request) -> dict:
        home = request.app.state.home
        name = user_name(home)
        items = personalized_quotes(name)
        return {
            "user_name": name,
            "count": len(items),
            "quotes": items,
        }
