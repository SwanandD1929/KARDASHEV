"""Tests for deterministic simulation engine, Kardashev math, and decision validation."""

from app.agents import RuleBasedAgentProvider
from app.models.civilization import (
    AgentAction,
    AgentDecision,
    CivilizationCreateRequest,
    Era,
    KardashevType,
)
from app.models.world import WorldState
from app.simulation import (
    CivilizationManager,
    SimulationEngine,
    classify_kardashev_type,
    compute_kardashev_score,
    determine_era,
)


def _build_world(seed: int = 123) -> WorldState:
    manager = CivilizationManager()
    world = WorldState(id="world-test", name="Kepler Prime", seed=seed)
    civ_a = manager.create_civilization(world.id, CivilizationCreateRequest(name="Aurelia"))
    civ_a.id = "civ-a"
    civ_b = manager.create_civilization(world.id, CivilizationCreateRequest(name="Solari"))
    civ_b.id = "civ-b"
    world.civilizations = [civ_a, civ_b]
    return world


def test_kardashev_scale_sagan_formula() -> None:
    assert compute_kardashev_score(1.0e16) == 1.0
    assert compute_kardashev_score(1.0e26) == 2.0
    assert compute_kardashev_score(1.0e36) == 3.0
    assert classify_kardashev_type(0.73) == KardashevType.PRE_TYPE_I
    assert classify_kardashev_type(1.0) == KardashevType.TYPE_I
    assert classify_kardashev_type(2.05) == KardashevType.TYPE_II
    assert classify_kardashev_type(3.1) == KardashevType.TYPE_III


def test_era_progression_thresholds() -> None:
    assert determine_era(1, 1.0e8) == Era.STONE_AGE
    assert determine_era(2, 1.0e9) == Era.AGRICULTURAL_AGE
    assert determine_era(5, 1.0e12) == Era.INDUSTRIAL_AGE
    assert determine_era(12, 1.0e16) == Era.PLANETARY_TYPE_I
    assert determine_era(18, 1.0e26) == Era.STELLAR_TYPE_II
    assert determine_era(25, 1.0e36) == Era.GALACTIC_TYPE_III


def test_simulation_is_deterministic_for_fixed_seed() -> None:
    engine = SimulationEngine()
    agent = RuleBasedAgentProvider()

    w1 = _build_world(seed=777)
    w2 = _build_world(seed=777)

    for _ in range(15):
        d1 = {civ.id: agent.decide(w1, civ) for civ in w1.civilizations}
        d2 = {civ.id: agent.decide(w2, civ) for civ in w2.civilizations}
        w1, s1 = engine.step(w1, d1)
        w2, s2 = engine.step(w2, d2)

        assert [e.model_dump(exclude={"timestamp"}) for e in s1.events] == [
            e.model_dump(exclude={"timestamp"}) for e in s2.events
        ]

    for c1, c2 in zip(w1.civilizations, w2.civilizations):
        assert c1.population == c2.population
        assert c1.resources == c2.resources
        assert c1.kardashev_score == c2.kardashev_score
        assert c1.era == c2.era


def test_engine_rejects_unaffordable_expansion_safely() -> None:
    engine = SimulationEngine()
    world = _build_world(seed=9)
    civ = world.civilizations[0]
    civ.resources.materials = 2.0

    decision = AgentDecision(
        action=AgentAction.EXPAND,
        intensity=0.9,
        rationale="Attempt expansion without enough materials.",
    )
    next_world, snapshot = engine.step(world, {civ.id: decision})

    event = next(e for e in snapshot.events if e.civilization_id == civ.id)
    assert event.accepted is False
    assert event.executed_action == AgentAction.GATHER_FOOD.value
    assert "redirected" in event.note.lower()
    # Original input world must remain unmutated.
    assert world.tick == 0
    assert next_world.tick == 1
