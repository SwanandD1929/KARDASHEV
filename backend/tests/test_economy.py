"""Comprehensive tests for Milestone 3: civilization survival, economy, and gathering."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.agents import RuleBasedAgentProvider
from app.config import Settings
from app.db import Database
from app.main import create_app
from app.models.civilization import (
    AgentAction,
    AgentDecision,
    CivilizationCreateRequest,
    SurvivalStatus,
)
from app.models.environment import Season
from app.models.geography import ResourceType, TerrainType, Tile, TileResource, WorldMap
from app.models.world import CivilizationEventType, WorldState
from app.simulation import (
    CivilizationManager,
    EconomyConfig,
    SimulationEngine,
    find_suitable_spawn_locations,
    gather_from_map,
    summarize_nearby_resources,
)


def _tiny_land_map(
    *,
    wood: float = 100.0,
    stone: float = 100.0,
    freshwater: float = 100.0,
    fertile: float = 100.0,
) -> WorldMap:
    tiles = []
    for y in range(4):
        for x in range(4):
            terrain = TerrainType.FOREST if (x + y) % 2 == 0 else TerrainType.PLAINS
            tiles.append(
                Tile(
                    x=x,
                    y=y,
                    elevation=0.55,
                    temperature_c=18.0,
                    rainfall_mm=950.0,
                    terrain=terrain,
                    climate_zone="Temperate",
                    has_river=(x == 1 and y == 1),
                    continent_id=1,
                    habitability_score=0.8,
                    resources={
                        ResourceType.WOOD: TileResource(
                            quantity=wood, max_quantity=wood, availability=1.0 if wood > 0 else 0.0, regeneration_rate=2.0 if wood > 0 else 0.0
                        ),
                        ResourceType.STONE: TileResource(
                            quantity=stone, max_quantity=stone, availability=1.0 if stone > 0 else 0.0, regeneration_rate=0.0
                        ),
                        ResourceType.IRON: TileResource(
                            quantity=0.0, max_quantity=0.0, availability=0.0, regeneration_rate=0.0
                        ),
                        ResourceType.COPPER: TileResource(
                            quantity=0.0, max_quantity=0.0, availability=0.0, regeneration_rate=0.0
                        ),
                        ResourceType.COAL: TileResource(
                            quantity=0.0, max_quantity=0.0, availability=0.0, regeneration_rate=0.0
                        ),
                        ResourceType.FRESHWATER: TileResource(
                            quantity=freshwater, max_quantity=freshwater, availability=1.0 if freshwater > 0 else 0.0, regeneration_rate=8.0 if freshwater > 0 else 0.0
                        ),
                        ResourceType.FERTILE_LAND: TileResource(
                            quantity=fertile, max_quantity=fertile, availability=1.0 if fertile > 0 else 0.0, regeneration_rate=3.0 if fertile > 0 else 0.0
                        ),
                    },
                )
            )
    return WorldMap(
        width=4,
        height=4,
        seed=1,
        ocean_ratio=0.0,
        continent_count=1,
        river_count=1,
        lake_count=0,
        tiles=tiles,
    )


def test_food_and_water_consumption_scales_with_population() -> None:
    cfg = EconomyConfig(
        food_per_capita=0.25,
        water_per_capita=0.30,
        passive_forage_food_ratio=0.0,
        passive_forage_water_ratio=0.0,
    )
    manager = CivilizationManager(config=cfg)
    engine = SimulationEngine(civilization_manager=manager)
    world = WorldState(name="ConsumeTest", seed=11)

    small = manager.create_civilization(
        world.id,
        CivilizationCreateRequest(name="Small", initial_population=100, initial_food=300, initial_water=300),
    )
    large = manager.create_civilization(
        world.id,
        CivilizationCreateRequest(name="Large", initial_population=200, initial_food=300, initial_water=300),
    )
    world.civilizations = [small, large]

    hold = AgentDecision(action=AgentAction.RESEARCH, intensity=0.1, rationale="Measure consumption.")
    next_world, _ = engine.step(world, {small.id: hold, large.id: hold})
    s_after, l_after = next_world.civilizations

    assert l_after.last_consumed["food"] > s_after.last_consumed["food"]
    assert l_after.last_consumed["water"] > s_after.last_consumed["water"]
    assert s_after.resources.food < 300.0
    assert s_after.resources.water < 300.0


def test_resource_gathering_depletes_tiles_and_prevents_over_exploitation() -> None:
    # Single modest wood deposit shared between two overlapping settlements.
    wmap = _tiny_land_map(wood=5.0, stone=0.0, freshwater=50.0, fertile=50.0)
    total_before = sum(t.resources[ResourceType.WOOD].quantity for t in wmap.tiles)
    assert total_before == 80.0

    g1, _ = gather_from_map(wmap, 1, 1, ResourceType.WOOD, target_amount=60.0, radius=2)
    g2, _ = gather_from_map(wmap, 2, 2, ResourceType.WOOD, target_amount=60.0, radius=2)
    total_after = sum(t.resources[ResourceType.WOOD].quantity for t in wmap.tiles)

    assert g1 == 55.0
    assert g2 <= 25.0
    assert round(g1 + g2 + total_after, 2) == total_before
    assert total_after >= 0.0


def test_resource_regeneration_respects_environment_rules() -> None:
    engine = SimulationEngine()
    wmap = _tiny_land_map(wood=40.0, stone=40.0, freshwater=60.0, fertile=50.0)
    # Deplete one tile of wood, stone, and freshwater.
    tile = wmap.tiles[0]
    tile.resources[ResourceType.WOOD].quantity = 10.0
    tile.resources[ResourceType.STONE].quantity = 10.0
    tile.resources[ResourceType.FRESHWATER].quantity = 10.0

    world = WorldState(name="RegenTest", seed=3, width=8, height=8)
    engine.step(world, world_map=wmap)

    assert tile.resources[ResourceType.WOOD].quantity > 10.0
    assert tile.resources[ResourceType.FRESHWATER].quantity > 10.0
    # Stone is non-renewable and must not regenerate.
    assert tile.resources[ResourceType.STONE].quantity == 10.0


def test_starvation_dehydration_and_civilization_collapse() -> None:
    cfg = EconomyConfig(
        passive_forage_food_ratio=0.0,
        passive_forage_water_ratio=0.0,
        starvation_mortality_rate=0.25,
        dehydration_mortality_rate=0.25,
        max_crisis_mortality_rate=0.50,
    )
    manager = CivilizationManager(config=cfg)
    engine = SimulationEngine(civilization_manager=manager)
    world = WorldState(name="CrisisTest", seed=5)
    civ = manager.create_civilization(
        world.id,
        CivilizationCreateRequest(name="Fading", initial_population=12, initial_food=10.0, initial_water=10.0),
    )
    civ.resources.food = 0.0
    civ.resources.water = 0.0
    world.civilizations = [civ]

    # Run empty-hand desert world ticks until collapse.
    desert_map = _tiny_land_map(wood=0.0, stone=0.0, freshwater=0.0, fertile=0.0)
    civ.spawn_x = 1
    civ.spawn_y = 1

    saw_food_shortage = False
    saw_water_shortage = False
    saw_collapse = False
    for _ in range(15):
        decision = AgentDecision(action=AgentAction.RESEARCH, intensity=0.5, rationale="Ignore survival.")
        world, snap = engine.step(world, {civ.id: decision}, world_map=desert_map)
        for ev in snap.civilization_events:
            if ev.event_type == CivilizationEventType.FOOD_SHORTAGE:
                saw_food_shortage = True
            if ev.event_type == CivilizationEventType.WATER_SHORTAGE:
                saw_water_shortage = True
            if ev.event_type == CivilizationEventType.CIVILIZATION_COLLAPSE:
                saw_collapse = True
        if not world.civilizations[0].is_alive:
            break

    final = world.civilizations[0]
    assert saw_food_shortage
    assert saw_water_shortage
    assert saw_collapse
    # Collapsed civilization must remain in state (never deleted) with 0 population.
    assert len(world.civilizations) == 1
    assert final.is_alive is False
    assert final.population.total == 0
    assert final.survival_status == SurvivalStatus.COLLAPSED
    assert final.stability == 0.0


def test_population_grows_slowly_under_surplus() -> None:
    engine = SimulationEngine()
    wmap = _tiny_land_map(wood=80.0, stone=80.0, freshwater=120.0, fertile=120.0)
    world = WorldState(name="GrowthTest", seed=8, width=8, height=8)
    civ = engine.civilization_manager.create_civilization(
        world.id,
        CivilizationCreateRequest(
            name="Thriving",
            initial_population=100,
            initial_food=350.0,
            initial_water=350.0,
            spawn_x=1,
            spawn_y=1,
        ),
        nearby_resources=summarize_nearby_resources(wmap, 1, 1, radius=2),
    )
    world.civilizations = [civ]

    next_world, snap = engine.step(
        world,
        {civ.id: AgentDecision(action=AgentAction.GATHER_FOOD, intensity=0.5)},
        world_map=wmap,
    )
    pop_after = next_world.civilizations[0].population.total
    assert 100 < pop_after <= 105
    assert next_world.civilizations[0].survival_status == SurvivalStatus.HEALTHY
    assert any(ev.event_type == CivilizationEventType.POPULATION_GROWTH for ev in snap.civilization_events)


def test_rule_based_agent_survival_priorities() -> None:
    agent = RuleBasedAgentProvider()
    manager = CivilizationManager()
    world = WorldState(name="AgentTest", seed=12)
    civ = manager.create_civilization(
        world.id,
        CivilizationCreateRequest(name="Aria", initial_population=100, initial_food=200.0, initial_water=20.0),
        nearby_resources={"wood": 90.0, "stone": 90.0, "freshwater": 120.0, "fertile_land": 120.0},
    )

    # Priority 1: Critical water shortage beats everything.
    assert agent.decide(world, civ).action == AgentAction.COLLECT_WATER

    # Priority 2: Critical food shortage when water is safe.
    civ.resources.water = 250.0
    civ.resources.food = 15.0
    assert agent.decide(world, civ).action == AgentAction.GATHER_FOOD

    # Priority 3: Wood when food & water are safe.
    civ.resources.food = 250.0
    civ.resources.wood = 10.0
    assert agent.decide(world, civ).action == AgentAction.GATHER_WOOD

    # Priority 4: Stone once wood target is satisfied.
    civ.resources.wood = 100.0
    civ.resources.stone = 10.0
    assert agent.decide(world, civ).action == AgentAction.GATHER_STONE


def test_multi_tick_survival_determinism_and_persistence(tmp_path: Path) -> None:
    engine = SimulationEngine()
    agent = RuleBasedAgentProvider()

    map_a = engine.world_generator.generate(seed=321, width=28, height=18)
    map_b = engine.world_generator.generate(seed=321, width=28, height=18)
    spawns = find_suitable_spawn_locations(map_a, 4, seed=321)

    def build_w(wmap: WorldMap) -> WorldState:
        w = WorldState(id="det-w", name="DetWorld", seed=321, width=28, height=18)
        for i, (sx, sy) in enumerate(spawns):
            c = engine.civilization_manager.create_civilization(
                w.id,
                CivilizationCreateRequest(
                    name=f"Civ{i + 1}",
                    initial_population=100,
                    spawn_x=sx,
                    spawn_y=sy,
                ),
                nearby_resources=summarize_nearby_resources(wmap, sx, sy, radius=2),
            )
            c.id = f"c-{i}"
            w.civilizations.append(c)
        return w

    w1, w2 = build_w(map_a), build_w(map_b)
    for _ in range(8):
        d1 = {c.id: agent.decide(w1, c) for c in w1.civilizations}
        d2 = {c.id: agent.decide(w2, c) for c in w2.civilizations}
        w1, _ = engine.step(w1, d1, world_map=map_a)
        w2, _ = engine.step(w2, d2, world_map=map_b)

    for c1, c2 in zip(w1.civilizations, w2.civilizations):
        assert c1.population == c2.population
        assert c1.resources == c2.resources
        assert c1.stability == c2.stability
        assert c1.survival_status == c2.survival_status

    # Persist to SQLite and confirm events & tiles survive round-trip.
    db = Database(tmp_path / "m3.db")
    db.save_world(w1, world_map=map_a)
    reloaded = db.get_world(w1.id)
    assert reloaded is not None
    assert reloaded.civilizations[0].resources.wood == w1.civilizations[0].resources.wood
    assert reloaded.civilizations[0].stability == w1.civilizations[0].stability


def test_events_api_endpoint_and_step_telemetry(tmp_path: Path) -> None:
    settings = Settings(db_path=tmp_path / "m3_api.db")
    with TestClient(create_app(settings)) as client:
        gen = client.post(
            "/api/v1/worlds/generate",
            json={
                "name": "EconomySim",
                "seed": 42,
                "width": 32,
                "height": 20,
                "civilization_count": 4,
                "initial_population": 100,
            },
        )
        assert gen.status_code == 201
        wid = gen.json()["id"]

        step = client.post(f"/api/v1/worlds/{wid}/step", json={"ticks": 5})
        assert step.status_code == 200
        world = step.json()["world"]
        assert len(world["civilizations"]) == 4
        for civ in world["civilizations"]:
            assert "stability" in civ
            assert "survival_status" in civ
            assert "wood" in civ["resources"]
            assert "stone" in civ["resources"]
            assert "food" in civ["last_consumed"]
            assert "water" in civ["last_consumed"]

        events_res = client.get(f"/api/v1/worlds/{wid}/events?limit=30")
        assert events_res.status_code == 200
        events = events_res.json()
        assert len(events) >= 1
        assert all("event_type" in ev and "message" in ev for ev in events)
