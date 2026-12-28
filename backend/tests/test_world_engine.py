"""Tests for procedural world generation, resources, spawning, environment, and clock."""

from app.models.civilization import CivilizationCreateRequest
from app.models.environment import Season
from app.models.geography import ResourceType, TerrainType
from app.models.world import WorldState
from app.simulation import (
    EnvironmentEngine,
    SimulationEngine,
    WorldGenerator,
    compute_season,
    find_suitable_spawn_locations,
    summarize_nearby_resources,
)
from app.simulation.world_generator import WATER_TERRAINS


def test_world_generation_is_deterministic_for_fixed_seed() -> None:
    gen = WorldGenerator()
    map_a = gen.generate(seed=2026, width=36, height=22)
    map_b = gen.generate(seed=2026, width=36, height=22)

    assert map_a.model_dump() == map_b.model_dump()

    map_c = gen.generate(seed=9999, width=36, height=22)
    assert map_a.terrain_counts != map_c.terrain_counts or [
        t.elevation for t in map_a.tiles
    ] != [t.elevation for t in map_c.tiles]


def test_terrain_distribution_and_hydrology() -> None:
    gen = WorldGenerator()
    world_map = gen.generate(seed=42, width=40, height=24)

    assert len(world_map.tiles) == 40 * 24
    assert 0.30 <= world_map.ocean_ratio <= 0.70
    assert world_map.continent_count >= 1
    assert len(world_map.terrain_counts) >= 6

    present_terrains = set(world_map.terrain_counts.keys())
    assert "ocean" in present_terrains or "deep_ocean" in present_terrains
    assert "plains" in present_terrains or "forest" in present_terrains
    assert world_map.river_count >= 1
    assert world_map.lake_count >= 1


def test_geographically_correlated_resources() -> None:
    gen = WorldGenerator()
    world_map = gen.generate(seed=101, width=42, height=26)

    for res in ResourceType:
        assert world_map.resource_totals.get(res.value, 0.0) > 0.0

    forest_tiles = [t for t in world_map.tiles if t.terrain == TerrainType.FOREST]
    ocean_tiles = [t for t in world_map.tiles if t.terrain == TerrainType.OCEAN]
    river_tiles = [t for t in world_map.tiles if t.terrain == TerrainType.RIVER]
    mountain_tiles = [t for t in world_map.tiles if t.terrain == TerrainType.MOUNTAIN]
    desert_tiles = [t for t in world_map.tiles if t.terrain == TerrainType.DESERT]

    if forest_tiles:
        avg_forest_wood = sum(t.resources[ResourceType.WOOD].quantity for t in forest_tiles) / len(forest_tiles)
        assert avg_forest_wood > 80.0
    if ocean_tiles:
        assert all(t.resources[ResourceType.WOOD].quantity == 0.0 for t in ocean_tiles)
    if river_tiles:
        assert all(t.resources[ResourceType.FRESHWATER].quantity >= 100.0 for t in river_tiles)
        assert all(t.resources[ResourceType.FRESHWATER].regeneration_rate > 0.0 for t in river_tiles)
    if mountain_tiles:
        avg_mtn_stone = sum(t.resources[ResourceType.STONE].quantity for t in mountain_tiles) / len(mountain_tiles)
        assert avg_mtn_stone > 150.0
    if desert_tiles:
        avg_desert_fw = sum(t.resources[ResourceType.FRESHWATER].quantity for t in desert_tiles) / len(desert_tiles)
        assert avg_desert_fw < 25.0


def test_civilization_spawning_selects_habitable_distinct_locations() -> None:
    gen = WorldGenerator()
    world_map = gen.generate(seed=42, width=40, height=24)
    coords = find_suitable_spawn_locations(world_map, count=4, seed=42)

    assert len(coords) == 4
    assert len(set(coords)) == 4

    tile_lookup = {(t.x, t.y): t for t in world_map.tiles}
    for x, y in coords:
        tile = tile_lookup[(x, y)]
        assert tile.terrain not in WATER_TERRAINS
        assert tile.terrain not in {TerrainType.SNOW, TerrainType.MOUNTAIN}
        assert tile.habitability_score >= 0.35

        nearby = summarize_nearby_resources(world_map, x, y, radius=2)
        assert nearby[ResourceType.FRESHWATER.value] > 0.0
        assert nearby[ResourceType.FERTILE_LAND.value] > 0.0
        assert nearby[ResourceType.WOOD.value] + nearby[ResourceType.STONE.value] > 0.0


def test_environment_seasons_and_clock_progression() -> None:
    assert compute_season(0) == Season.SPRING
    assert compute_season(1) == Season.SUMMER
    assert compute_season(2) == Season.AUTUMN
    assert compute_season(3) == Season.WINTER
    assert compute_season(4) == Season.SPRING

    engine = SimulationEngine()
    env_engine = EnvironmentEngine()
    world_map = engine.world_generator.generate(seed=55, width=32, height=20)
    coords = find_suitable_spawn_locations(world_map, count=4, seed=55)

    world = WorldState(
        name="Clock Test",
        seed=55,
        width=32,
        height=20,
        years_per_tick=1,
        environment=env_engine.build_initial_environment(world_map, Season.SPRING),
    )
    for idx, (sx, sy) in enumerate(coords):
        world.civilizations.append(
            engine.civilization_manager.create_civilization(
                world.id,
                CivilizationCreateRequest(
                    name=f"Civ{idx + 1}",
                    initial_population=100,
                    spawn_x=sx,
                    spawn_y=sy,
                ),
                nearby_resources=summarize_nearby_resources(world_map, sx, sy, radius=2),
            )
        )

    observed_seasons = []
    disasters_seen = []
    for _ in range(12):
        world, snap = engine.step(world, world_map=world_map)
        observed_seasons.append(snap.season)
        disasters_seen.extend(snap.disasters)

    assert world.tick == 12
    assert world.year == 12
    assert world.clock.tick == 12
    assert world.clock.year == 12
    assert observed_seasons[:4] == [Season.SUMMER, Season.AUTUMN, Season.WINTER, Season.SPRING]
    assert world.environment.climate_distribution
    for disaster in disasters_seen:
        assert disaster.validated is True
        assert 0.1 <= disaster.severity <= 1.0
        assert disaster.affected_tiles >= 1
