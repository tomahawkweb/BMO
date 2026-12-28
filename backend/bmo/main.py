"""Local BMO service. Android clients reach it on the local network."""

from __future__ import annotations

from typing import Optional

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine

from bmo.api_chat import mount_chat
from bmo.api_memory import mount_memory
from bmo.api_music import mount_music
from bmo.api_quotes import mount_quotes
from bmo.api_settings import mount_settings
from bmo.api_voice import mount_voice
from bmo.db import init_db, ping, session_factory
from bmo.diagnostics import DiagnosticsReport, collect_diagnostics
from bmo.events import EVENTS, EVENT_TO_STATE, STATES
from bmo.home import BmoHome, discover_home, ensure_layout
from bmo.log import configure_logging
from bmo.cloud_runtime import choose_runtime

logger = logging.getLogger(__name__)


def create_app(home: Optional[BmoHome] = None, runtime: Optional[object] = None) -> FastAPI:
    resolved = home if home is not None else discover_home()
    ensure_layout(resolved)
    configure_logging(resolved.logs_dir / "bmo.log")
    engine = init_db(resolved.database_path)
    logger.info("BMO home %s (%s)", resolved.root, resolved.source)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.home = resolved
        app.state.engine = engine
        try:
            yield
        finally:
            active = getattr(app.state, "runtime", None)
            if active is not None:
                active.stop()
            engine.dispose()
            logger.info("BMO database closed")

    app = FastAPI(title="BMO", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    app.state.home = resolved
    app.state.engine = engine
    app.state.sessions = session_factory(engine)
    app.state.runtime = runtime if runtime is not None else choose_runtime(resolved)
    app.state.music_listen = {"held": False, "ducked": False, "duck_volume": None, "allow_resume": True}
    mount_chat(app)
    mount_memory(app)
    mount_voice(app)
    mount_settings(app)
    mount_music(app)
    mount_quotes(app)

    @app.get("/")
    def root() -> dict:
        return {
            "assistant": "BMO",
            "health": "/api/health",
            "status": "ok",
        }

    @app.get("/api/health")
    def health() -> dict:
        database = "ok"
        try:
            ping(app.state.engine)
        except Exception as exc:  # noqa: BLE001
            database = "error: {}".format(exc)
        return {
            "status": "ok" if database == "ok" else "degraded",
            "assistant": "BMO",
            "database": database,
            "home": str(app.state.home.root),
        }

    @app.get("/api/companion")
    def companion() -> dict:
        return {
            "assistant": "BMO",
            "events": list(EVENTS),
            "states": list(STATES),
            "event_to_state": dict(EVENT_TO_STATE),
        }

    @app.get("/api/diagnostics", response_model=DiagnosticsReport)
    def diagnostics(request: Request) -> DiagnosticsReport:
        return collect_diagnostics(request.app.state.home)

    return app


def active_engine(app: FastAPI) -> Engine:
    return app.state.engine
