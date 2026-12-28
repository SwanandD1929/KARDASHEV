"""Versioned REST API routes for observing and stepping KARDASHEV worlds."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, status

from app.agents import AgentProvider, RuleBasedAgentProvider
from app.db import Database
from app.models.civilization import Civilization, CivilizationCreateRequest
from app.models.environment import ClockUpdateRequest, Season, SimulationClock
from app.models.geography import Tile, WorldMap
from app.models.world import (
    DEFAULT_CIVILIZATION_NAMES,
    CivilizationEvent,
    TickSnapshot,
    WorldCreateRequest,
    WorldState,
    WorldStepRequest,
    WorldSummary,
    utc_now,
)
from app.simulation import (
    SimulationEngine,
    find_suitable_spawn_locations,
    summarize_nearby_resources,
)

router = APIRouter(prefix="/api/v1", tags=["kardashev"])


def _get_db(request: Request) -> Database:
    return request.app.state.db


def _get_engine(request: Request) -> SimulationEngine:
    return request.app.state.engine


def _get_agent_provider(request: Request, provider_name: str) -> AgentProvider:
    providers: dict[str, AgentProvider] = request.app.state.agent_providers
    return providers.get(provider_name, providers["rule_based"])


def _resolve_civilization_names(payload: WorldCreateRequest) -> list[str]:
    if payload.initial_civilizations is not None:
        return [name.strip() for name in payload.initial_civilizations if name.strip()]
    count = 4 if payload.civilization_count is None else payload.civilization_count
    names: list[str] = []
    for idx in range(count):
        if idx < len(DEFAULT_CIVILIZATION_NAMES):
            names.append(DEFAULT_CIVILIZATION_NAMES[idx])
        else:
            names.append(f"Civ-{idx + 1}")
    return names


def _build_generated_world(
    payload: WorldCreateRequest,
    engine: SimulationEngine,
    *,
    world_id: str | None = None,
) -> tuple[WorldState, WorldMap]:
    world_map = engine.world_generator.generate(
        seed=payload.seed,
        width=payload.width,
        height=payload.height,
    )
    environment = engine.environment_engine.build_initial_environment(world_map, Season.SPRING)
    clock = SimulationClock(
        tick=0,
        year=0,
        season=Season.SPRING,
        years_per_tick=payload.years_per_tick,
        ticks_per_season=payload.ticks_per_season,
        paused=True,
        speed_ticks_per_sec=1.0,
    )
    world_kwargs: dict[str, object] = {
        "name": payload.name.strip(),
        "seed": payload.seed,
        "width": world_map.width,
        "height": world_map.height,
        "tick": 0,
        "year": 0,
        "years_per_tick": payload.years_per_tick,
        "clock": clock,
        "environment": environment,
    }
    if world_id is not None:
        world_kwargs["id"] = world_id

    world = WorldState(**world_kwargs)
    civ_names = _resolve_civilization_names(payload)
    spawn_coords = find_suitable_spawn_locations(world_map, len(civ_names), seed=payload.seed)

    for idx, civ_name in enumerate(civ_names):
        sx, sy = spawn_coords[idx] if idx < len(spawn_coords) else (None, None)
        nearby = (
            summarize_nearby_resources(world_map, sx, sy, radius=2)
            if sx is not None and sy is not None
            else {}
        )
        civ = engine.civilization_manager.create_civilization(
            world.id,
            CivilizationCreateRequest(
                name=civ_name,
                settlement_name=f"{civ_name} Prime",
                initial_population=payload.initial_population,
                initial_food=120.0,
                initial_water=120.0,
                initial_materials=80.0,
                spawn_x=sx,
                spawn_y=sy,
            ),
            nearby_resources=nearby,
        )
        world.civilizations.append(civ)

    return world, world_map


@router.get("/health")
def health_check() -> dict[str, str]:
    """Liveness and version check."""
    return {
        "status": "ok",
        "project": "KARDASHEV",
        "milestone": "survival-economy-v0.3.0",
    }


@router.get("/worlds", response_model=list[WorldSummary])
def list_worlds(request: Request) -> list[WorldSummary]:
    """List all persisted worlds ordered by most recently updated."""
    return _get_db(request).list_worlds()


@router.post("/worlds", response_model=WorldState, status_code=status.HTTP_201_CREATED)
def create_world(payload: WorldCreateRequest, request: Request) -> WorldState:
    """Create and procedurally generate a deterministic world with starting civilizations."""
    db = _get_db(request)
    engine = _get_engine(request)
    world, world_map = _build_generated_world(payload, engine)
    db.save_world(world, world_map=world_map, replace_civilizations=True)
    return world


@router.post("/worlds/generate", response_model=WorldState, status_code=status.HTTP_201_CREATED)
def generate_world(payload: WorldCreateRequest, request: Request) -> WorldState:
    """Explicit endpoint for procedural world generation (same contract as POST /worlds)."""
    return create_world(payload, request)


@router.get("/worlds/{world_id}", response_model=WorldState)
def get_world(world_id: str, request: Request) -> WorldState:
    """Fetch the full state of a world including clock, environment, and civilizations."""
    world = _get_db(request).get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")
    return world


@router.get("/worlds/{world_id}/map", response_model=WorldMap)
def get_world_map(world_id: str, request: Request) -> WorldMap:
    """Return full procedural map metadata and all terrain tiles."""
    world_map = _get_db(request).get_world_map(world_id)
    if world_map is None:
        raise HTTPException(status_code=404, detail=f"World map for '{world_id}' not found.")
    return world_map


@router.get("/worlds/{world_id}/tiles", response_model=list[Tile])
def get_world_tiles(
    world_id: str,
    request: Request,
    terrain: str | None = Query(default=None),
    climate_zone: str | None = Query(default=None),
    x_min: int | None = Query(default=None, ge=0),
    x_max: int | None = Query(default=None, ge=0),
    y_min: int | None = Query(default=None, ge=0),
    y_max: int | None = Query(default=None, ge=0),
) -> list[Tile]:
    """Query terrain tiles with optional terrain, climate, and bounding-box filters."""
    db = _get_db(request)
    if db.get_world(world_id) is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")
    return db.get_world_tiles(
        world_id,
        terrain=terrain,
        climate_zone=climate_zone,
        x_min=x_min,
        x_max=x_max,
        y_min=y_min,
        y_max=y_max,
    )


@router.get("/worlds/{world_id}/environment", response_model=dict[str, object])
def get_world_environment(world_id: str, request: Request) -> dict[str, object]:
    """Return current clock, planetary environmental summary, and recent disasters."""
    db = _get_db(request)
    world = db.get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")
    disasters = db.get_disasters(world_id, limit=25)
    return {
        "world_id": world.id,
        "clock": world.clock,
        "environment": world.environment,
        "disasters": disasters,
    }


@router.post("/worlds/{world_id}/clock", response_model=SimulationClock)
def update_world_clock(
    world_id: str,
    payload: ClockUpdateRequest,
    request: Request,
) -> SimulationClock:
    """Pause/resume the simulation clock or update simulation playback speed."""
    db = _get_db(request)
    world = db.get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")

    if payload.paused is not None:
        world.clock.paused = payload.paused
    if payload.speed_ticks_per_sec is not None:
        world.clock.speed_ticks_per_sec = payload.speed_ticks_per_sec
    world.updated_at = utc_now()
    db.save_world(world)
    return world.clock


@router.post("/worlds/{world_id}/reset", response_model=WorldState)
def reset_world(world_id: str, request: Request) -> WorldState:
    """Deterministically reset a world back to tick 0 using its original seed and dimensions."""
    db = _get_db(request)
    engine = _get_engine(request)
    existing = db.get_world(world_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")

    civ_names = [civ.name for civ in existing.civilizations]
    payload = WorldCreateRequest(
        name=existing.name,
        seed=existing.seed,
        width=existing.width,
        height=existing.height,
        years_per_tick=existing.years_per_tick,
        ticks_per_season=existing.clock.ticks_per_season,
        initial_population=100,
        initial_civilizations=civ_names,
    )
    reset_state, world_map = _build_generated_world(payload, engine, world_id=world_id)
    reset_state.created_at = existing.created_at
    db.clear_world_history(world_id)
    db.save_world(reset_state, world_map=world_map, replace_civilizations=True)
    return reset_state


@router.delete("/worlds/{world_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_world(world_id: str, request: Request) -> None:
    """Delete a world and all associated tiles, civilizations, disasters, and history."""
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
    """Spawn a new civilization inside an existing world at a suitable location."""
    db = _get_db(request)
    engine = _get_engine(request)
    world = db.get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")

    world_map = db.get_world_map(world_id)
    spawn_x, spawn_y = payload.spawn_x, payload.spawn_y
    nearby: dict[str, float] = {}

    if world_map is not None:
        if spawn_x is None or spawn_y is None:
            existing_coords = [
                (c.spawn_x, c.spawn_y)
                for c in world.civilizations
                if c.spawn_x is not None and c.spawn_y is not None
            ]
            picks = find_suitable_spawn_locations(
                world_map,
                count=1,
                seed=world.seed + len(existing_coords) + 1,
                existing_coords=existing_coords,
            )
            if picks:
                spawn_x, spawn_y = picks[0]
        if spawn_x is not None and spawn_y is not None:
            if not (0 <= spawn_x < world_map.width and 0 <= spawn_y < world_map.height):
                raise HTTPException(status_code=400, detail="Spawn coordinates out of world bounds.")
            nearby = summarize_nearby_resources(world_map, spawn_x, spawn_y, radius=2)

    civ_req = payload.model_copy(update={"spawn_x": spawn_x, "spawn_y": spawn_y})
    civ = engine.civilization_manager.create_civilization(
        world_id,
        civ_req,
        nearby_resources=nearby,
    )
    world.civilizations.append(civ)
    db.save_world(world)
    return civ


@router.post("/worlds/{world_id}/step", response_model=dict[str, object])
def step_world(
    world_id: str,
    payload: WorldStepRequest,
    request: Request,
) -> dict[str, object]:
    """Advance a world by N ticks using configured agent providers and environmental engine."""
    db = _get_db(request)
    engine = _get_engine(request)
    world = db.get_world(world_id)
    if world is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")

    world_map = db.get_world_map(world_id)
    snapshots: list[TickSnapshot] = []
    for _ in range(payload.ticks):
        decisions = {
            civ.id: _get_agent_provider(request, civ.ai_provider).decide(world, civ)
            for civ in world.civilizations
        }
        world, snapshot = engine.step(world, decisions, world_map=world_map)
        if world_map is not None:
            totals: dict[str, float] = {}
            for tile in world_map.tiles:
                for res_type, deposit in tile.resources.items():
                    totals[res_type.value] = totals.get(res_type.value, 0.0) + deposit.quantity
            world_map.resource_totals = {k: round(v, 1) for k, v in sorted(totals.items())}
        db.save_world(world, snapshot=snapshot, world_map=world_map)
        snapshots.append(snapshot)

    return {
        "world": world,
        "snapshots": snapshots,
    }


@router.get("/worlds/{world_id}/events", response_model=list[CivilizationEvent])
def get_world_events(
    world_id: str,
    request: Request,
    limit: int = Query(default=40, ge=1, le=500),
    civilization_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
) -> list[CivilizationEvent]:
    """Return recent civilization economy and survival events (newest first)."""
    db = _get_db(request)
    if db.get_world(world_id) is None:
        raise HTTPException(status_code=404, detail=f"World '{world_id}' not found.")
    return db.get_civilization_events(
        world_id,
        limit=limit,
        civilization_id=civilization_id,
        event_type=event_type,
    )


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
