"""FastAPI application entrypoint for KARDASHEV."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import default_agent_providers, router
from app.config import Settings, get_settings
from app.db import Database
from app.simulation import SimulationEngine


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db = Database(cfg.db_path)
        app.state.engine = SimulationEngine()
        app.state.agent_providers = default_agent_providers()
        yield

    app = FastAPI(
        title="KARDASHEV API",
        description="Artificial Civilization Evolution Simulator — Milestone 1 Foundation API.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    return app


app = create_app()
