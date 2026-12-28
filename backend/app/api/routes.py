"""Versioned REST API routes for observing and stepping KARDASHEV worlds."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, status

from app.agents import AgentProvider, RuleBasedAgentProvider
from app.db import Database
from app.models.civilization import Civilization, CivilizationCreateRequest
from app.models.world import (
    TickSnapshot,
    WorldCreateRequest,
    WorldState,
    WorldStepRequest,
    WorldSummary,
)
from app.simulation import SimulationEngine

router = APIRouter(prefix="/api/v1", tags=["kardashev"])


def _get_db(request: Request) -> Database:
    return request.app.state.db


def _get_engine(request: Request) -> SimulationEngine:
    return request.app.state.engine


def _get_agent_provider(request: Request, provider_name: str) -> AgentProvider:
    providers: dict[str, AgentProvider] = request.app.state.agent_providers
    return providers.get(provider_name, providers["rule_based"])


@router.get("/health")
def health_check() -> dict[str, str]:
    """Liveness and version check."""
    return {
        "status": "ok",
        "project": "KARDASHEV",
        "milestone": "foundation-v0.1.0",
    }


@router.get("/worlds", response_model=list[WorldSummary])
def list_worlds(request: Request) -> list[WorldSummary]:
    """List all persisted worlds ordered by most recently updated."""
    return _get_db(request).list_worlds()


@router.post("/worlds", response_model=WorldState, status_code=status.HTTP_201_CREATED)
def create_world(payload: WorldCreateRequest, request: Request) -> WorldState:
    """Create a new deterministic world with optional starting civilizations."""
    db = _get_db(request)
    engine = _get_engine(request)

    world = WorldState(
        name=payload.name.strip(),
        seed=payload.seed,
        years_per_tick=payload.years_per_tick,
    )

    for civ_name in payload.initial_civilizations:
        cleaned = civ_name.strip()
        if not cleaned:
            continue
        civ = engine.civilization_manager.create_civilization(
            world.id,
            CivilizationCreateRequest(name=cleaned),
        )
        world.civilizations.append(civ)

    db.save_world(world)
    return world


@router.get("/worlds/{world_id}", response_model=WorldState)
def get_world(world_id: str, request: Request) -> WorldState:
    """Fetch the full state of a world including all civilizations."""
    world = _get_db(request).get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")
    return world


@router.delete("/worlds/{world_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_world(world_id: str, request: Request) -> None:
    """Delete a world and all of its civilization/history records."""
    deleted = _get_db(request).delete_world(world_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")


@router.post(
    "/worlds/{world_id}/civilizations",
    response_model=Civilization,
    status_code=status.HTTP_201_CREATED,
)
def add_civilization(
    world_id: str,
    payload: CivilizationCreateRequest,
    request: Request,
) -> Civilization:
    """Spawn a new civilization inside an existing world."""
    db = _get_db(request)
    engine = _get_engine(request)
    world = db.get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")

    civ = engine.civilization_manager.create_civilization(world_id, payload)
    world.civilizations.append(civ)
    db.save_world(world)
    return civ


@router.post("/worlds/{world_id}/step", response_model=dict[str, object])
def step_world(
    world_id: str,
    payload: WorldStepRequest,
    request: Request,
) -> dict[str, object]:
    """Advance a world by N ticks using configured agent providers."""
    db = _get_db(request)
    engine = _get_engine(request)
    world = db.get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")

    snapshots: list[TickSnapshot] = []
    for _ in range(payload.ticks):
        decisions = {
            civ.id: _get_agent_provider(request, civ.ai_provider).decide(world, civ)
            for civ in world.civilizations
        }
        world, snapshot = engine.step(world, decisions)
        db.save_world(world, snapshot)
        snapshots.append(snapshot)

    return {
        "world": world,
        "snapshots": snapshots,
    }


@router.get("/worlds/{world_id}/history", response_model=list[TickSnapshot])
def get_world_history(
    world_id: str,
    request: Request,
    limit: int = Query(default=25, ge=1, le=500),
) -> list[TickSnapshot]:
    """Return recent historical tick snapshots for a world (newest first)."""
    db = _get_db(request)
    if db.get_world(world_id) is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")
    return db.get_history(world_id, limit=limit)


def default_agent_providers() -> dict[str, AgentProvider]:
    """Registry of built-in AI providers."""
    rule_based = RuleBasedAgentProvider()
    return {
        rule_based.provider_name: rule_based,
    }
