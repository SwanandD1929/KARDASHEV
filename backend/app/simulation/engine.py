"""Deterministic core simulation engine (independent of AI, DB, and HTTP)."""

from __future__ import annotations

import hashlib
import random

from app.models.civilization import AgentAction, AgentDecision
from app.models.world import TickSnapshot, WorldState, utc_now
from app.simulation.civilization_manager import CivilizationManager


def derive_rng(seed: int, tick: int, civilization_id: str) -> random.Random:
    """Create a reproducible per-(seed, tick, civilization) PRNG stream."""
    material = f"{seed}:{tick}:{civilization_id}".encode("utf-8")
    digest = hashlib.sha256(material).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class SimulationEngine:
    """Advances a WorldState by validated decisions in a reproducible manner."""

    def __init__(self, civilization_manager: CivilizationManager | None = None) -> None:
        self._civ_manager = civilization_manager or CivilizationManager()

    @property
    def civilization_manager(self) -> CivilizationManager:
        return self._civ_manager

    def step(
        self,
        world: WorldState,
        decisions: dict[str, AgentDecision] | None = None,
    ) -> tuple[WorldState, TickSnapshot]:
        """Advance the world by exactly one tick without mutating the input model."""
        next_world = world.model_copy(deep=True)
        next_world.tick += 1
        next_world.year += next_world.years_per_tick
        next_world.updated_at = utc_now()

        provided = decisions or {}
        events = []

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
            log_entry = self._civ_manager.apply_tick(civ, decision, rng)
            events.append(log_entry)

        snapshot = TickSnapshot(
            world_id=next_world.id,
            tick=next_world.tick,
            year=next_world.year,
            events=events,
        )
        return next_world, snapshot
