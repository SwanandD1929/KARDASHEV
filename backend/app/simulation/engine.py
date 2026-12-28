"""Deterministic core simulation engine (independent of AI, DB, and HTTP)."""

from __future__ import annotations

import hashlib
import random

from app.models.civilization import AgentAction, AgentDecision
from app.models.geography import WorldMap
from app.models.world import CivilizationEvent, TickSnapshot, WorldState, utc_now
from app.simulation.civilization_manager import CivilizationManager
from app.simulation.environment import EnvironmentEngine, compute_season
from app.simulation.world_generator import WorldGenerator


def derive_rng(seed: int, tick: int, civilization_id: str) -> random.Random:
    """Create a reproducible per-(seed, tick, civilization) PRNG stream."""
    material = f"{seed}:{tick}:{civilization_id}".encode("utf-8")
    digest = hashlib.sha256(material).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class SimulationEngine:
    """Advances a WorldState by validated decisions in a reproducible manner."""

    def __init__(
        self,
        civilization_manager: CivilizationManager | None = None,
        world_generator: WorldGenerator | None = None,
        environment_engine: EnvironmentEngine | None = None,
    ) -> None:
        self._civ_manager = civilization_manager or CivilizationManager()
        self._world_generator = world_generator or WorldGenerator()
        self._env_engine = environment_engine or EnvironmentEngine()

    @property
    def civilization_manager(self) -> CivilizationManager:
        return self._civ_manager

    @property
    def world_generator(self) -> WorldGenerator:
        return self._world_generator

    @property
    def environment_engine(self) -> EnvironmentEngine:
        return self._env_engine

    def step(
        self,
        world: WorldState,
        decisions: dict[str, AgentDecision] | None = None,
        world_map: WorldMap | None = None,
    ) -> tuple[WorldState, TickSnapshot]:
        """Advance the world by exactly one tick without mutating the input WorldState.

        Tick lifecycle:
          1. Update simulation clock (tick, year, season).
          2. Update environment, regenerate renewable resources, emit disasters.
          3. Validate and execute each civilization's proposed decision against shared map.
          4. Consume food/water, update population and stability.
          5. Record structured civilization events and tick snapshot.
        """
        next_world = world.model_copy(deep=True)
        next_world.tick += 1
        next_world.year += next_world.years_per_tick
        next_season = compute_season(next_world.tick, next_world.clock.ticks_per_season)

        next_world.clock.tick = next_world.tick
        next_world.clock.year = next_world.year
        next_world.clock.season = next_season
        next_world.clock.years_per_tick = next_world.years_per_tick
        next_world.updated_at = utc_now()

        # Advance planetary environment, seasonal modifiers, regen, and validated disasters.
        next_env, disasters = self._env_engine.advance_environment(
            seed=next_world.seed,
            tick=next_world.tick,
            year=next_world.year,
            season=next_season,
            previous=next_world.environment,
            world_map=world_map,
            civilizations=next_world.civilizations,
        )
        next_world.environment = next_env

        exposed_civ_names = {
            name for d in disasters for name in d.affected_civilizations
        }

        provided = decisions or {}
        logs = []
        civ_events: list[CivilizationEvent] = []

        # Process civilizations in deterministic order against the shared world_map
        # so overlapping settlements cannot double-exploit depleted tiles.
        for civ in next_world.civilizations:
            decision = provided.get(
                civ.id,
                AgentDecision(
                    action=AgentAction.CONSERVE,
                    intensity=0.5,
                    rationale="Default engine fallback when no agent decision supplied.",
                ),
            )
            rng = derive_rng(next_world.seed, next_world.tick, civ.id)
            log_entry, emitted = self._civ_manager.apply_tick(
                civ,
                decision,
                rng,
                tick=next_world.tick,
                year=next_world.year,
                season=next_season,
                rainfall_multiplier=next_env.seasonal_rainfall_multiplier,
                world_map=world_map,
                disaster_exposed=civ.name in exposed_civ_names,
            )
            logs.append(log_entry)
            civ_events.extend(emitted)

        snapshot = TickSnapshot(
            world_id=next_world.id,
            tick=next_world.tick,
            year=next_world.year,
            season=next_season,
            events=logs,
            civilization_events=civ_events,
            disasters=disasters,
        )
        return next_world, snapshot
