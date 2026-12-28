"""Tests for SQLite persistence and tick history storage."""

from pathlib import Path

from app.agents import RuleBasedAgentProvider
from app.db import Database
from app.models.civilization import CivilizationCreateRequest
from app.models.world import WorldState
from app.simulation import SimulationEngine


def test_database_round_trip_and_history(tmp_path: Path) -> None:
    db = Database(tmp_path / "test_kardashev.db")
    engine = SimulationEngine()
    agent = RuleBasedAgentProvider()

    world = WorldState(name="Persistence Test", seed=314)
    civ = engine.civilization_manager.create_civilization(
        world.id,
        CivilizationCreateRequest(name="Vega"),
    )
    world.civilizations.append(civ)
    db.save_world(world)

    loaded = db.get_world(world.id)
    assert loaded is not None
    assert loaded.name == "Persistence Test"
    assert len(loaded.civilizations) == 1
    assert loaded.civilizations[0].name == "Vega"

    for _ in range(3):
        decisions = {c.id: agent.decide(loaded, c) for c in loaded.civilizations}
        loaded, snapshot = engine.step(loaded, decisions)
        db.save_world(loaded, snapshot)

    history = db.get_history(world.id, limit=10)
    assert len(history) == 3
    assert [h.tick for h in history] == [3, 2, 1]

    summaries = db.list_worlds()
    assert len(summaries) == 1
    assert summaries[0].civilization_count == 1
    assert summaries[0].tick == 3

    assert db.delete_world(world.id) is True
    assert db.get_world(world.id) is None
    assert db.get_history(world.id) == []
