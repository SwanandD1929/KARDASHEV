"""Environmental simulation: seasons, climate summaries, resource regen, and disasters."""

from __future__ import annotations

import hashlib
import math
import random
from collections import Counter

from app.models.civilization import Civilization
from app.models.environment import (
    DisasterEvent,
    DisasterType,
    EnvironmentState,
    Season,
)
from app.models.geography import ResourceType, TerrainType, Tile, WorldMap
from app.simulation.world_generator import WATER_TERRAINS

SEASONS_ORDER: list[Season] = [
    Season.SPRING,
    Season.SUMMER,
    Season.AUTUMN,
    Season.WINTER,
]

SEASON_MODIFIERS: dict[Season, tuple[float, float]] = {
    Season.SPRING: (0.0, 1.15),
    Season.SUMMER: (6.0, 0.92),
    Season.AUTUMN: (-1.0, 1.08),
    Season.WINTER: (-7.0, 0.78),
}


def compute_season(tick: int, ticks_per_season: int = 1) -> Season:
    """Deterministically compute the active season from tick count."""
    safe_tps = max(1, ticks_per_season)
    idx = (tick // safe_tps) % 4
    return SEASONS_ORDER[idx]


def _env_rng(seed: int, tick: int) -> random.Random:
    digest = hashlib.sha256(f"{seed}:env:{tick}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class EnvironmentEngine:
    """Computes climate summaries, seasonal shifts, and validated natural disasters."""

    def build_initial_environment(
        self,
        world_map: WorldMap,
        season: Season = Season.SPRING,
    ) -> EnvironmentState:
        temp_offset, rain_mult = SEASON_MODIFIERS[season]
        land_tiles = [t for t in world_map.tiles if t.terrain not in WATER_TERRAINS]
        sample = land_tiles if land_tiles else world_map.tiles

        mean_temp = sum(t.temperature_c for t in sample) / max(len(sample), 1)
        mean_rain = sum(t.rainfall_mm for t in sample) / max(len(sample), 1)
        climate_counts = Counter(t.climate_zone.value for t in sample)

        return EnvironmentState(
            global_mean_temp_c=round(mean_temp + temp_offset, 2),
            global_mean_rainfall_mm=round(mean_rain * rain_mult, 1),
            season=season,
            seasonal_temp_offset_c=temp_offset,
            seasonal_rainfall_multiplier=rain_mult,
            climate_distribution=dict(sorted(climate_counts.items())),
            active_disasters=[],
            recent_disasters=[],
        )

    def advance_environment(
        self,
        *,
        seed: int,
        tick: int,
        year: int,
        season: Season,
        previous: EnvironmentState,
        world_map: WorldMap | None,
        civilizations: list[Civilization],
    ) -> tuple[EnvironmentState, list[DisasterEvent]]:
        """Update seasonal climate state and optionally emit a validated disaster event."""
        temp_offset, rain_mult = SEASON_MODIFIERS[season]
        env = previous.model_copy(deep=True)
        env.season = season
        env.seasonal_temp_offset_c = temp_offset
        env.seasonal_rainfall_multiplier = rain_mult

        if world_map is not None and world_map.tiles:
            land_tiles = [t for t in world_map.tiles if t.terrain not in WATER_TERRAINS]
            sample = land_tiles if land_tiles else world_map.tiles
            base_temp = sum(t.temperature_c for t in sample) / max(len(sample), 1)
            base_rain = sum(t.rainfall_mm for t in sample) / max(len(sample), 1)
            env.global_mean_temp_c = round(base_temp + temp_offset, 2)
            env.global_mean_rainfall_mm = round(base_rain * rain_mult, 1)
            env.climate_distribution = dict(sorted(Counter(t.climate_zone.value for t in sample).items()))

            # Slowly regenerate renewable resources each tick.
            self._regenerate_resources(world_map.tiles, rain_mult)

        disasters: list[DisasterEvent] = []
        rng = _env_rng(seed, tick)
        # Keep natural disasters occasional (~28% chance per tick) so they feel meaningful.
        if world_map is not None and world_map.tiles and rng.random() < 0.28:
            event = self._generate_disaster(world_map, civilizations, tick, year, season, rng)
            if event is not None:
                disasters.append(event)

        env.active_disasters = disasters
        combined_recent = disasters + env.recent_disasters
        env.recent_disasters = combined_recent[:12]
        return env, disasters

    def _regenerate_resources(self, tiles: list[Tile], rain_mult: float) -> None:
        for tile in tiles:
            for res_type, deposit in tile.resources.items():
                if deposit.regeneration_rate <= 0.0 or deposit.quantity >= deposit.max_quantity:
                    continue
                mult = rain_mult if res_type in {ResourceType.FRESHWATER, ResourceType.FERTILE_LAND} else 1.0
                deposit.quantity = round(
                    min(deposit.max_quantity, deposit.quantity + deposit.regeneration_rate * 0.25 * mult),
                    2,
                )

    def _generate_disaster(
        self,
        world_map: WorldMap,
        civilizations: list[Civilization],
        tick: int,
        year: int,
        season: Season,
        rng: random.Random,
    ) -> DisasterEvent | None:
        land_tiles = [t for t in world_map.tiles if t.terrain not in WATER_TERRAINS]
        if not land_tiles:
            return None

        epicenter = rng.choice(land_tiles)
        severity = round(rng.uniform(0.25, 0.85), 2)
        radius = 2 if severity < 0.65 else 3

        # Choose a geographically plausible disaster type for the epicenter & season.
        if season == Season.WINTER and epicenter.temperature_c <= 8.0:
            dtype = DisasterType.COLD_SNAP
        elif epicenter.terrain == TerrainType.FOREST and season == Season.SUMMER and epicenter.rainfall_mm < 1300:
            dtype = DisasterType.WILDFIRE
        elif epicenter.has_river or epicenter.terrain == TerrainType.RIVER:
            dtype = DisasterType.FLOOD
        elif epicenter.terrain in {TerrainType.MOUNTAIN, TerrainType.HILLS}:
            dtype = DisasterType.EARTHQUAKE
        elif epicenter.rainfall_mm < 620.0:
            dtype = DisasterType.DROUGHT
        else:
            dtype = DisasterType.STORM

        affected_tiles = [
            t
            for t in world_map.tiles
            if math.hypot(t.x - epicenter.x, t.y - epicenter.y) <= radius
        ]

        # Apply bounded, validated environmental impact to affected tiles.
        for tile in affected_tiles:
            if dtype == DisasterType.DROUGHT:
                if ResourceType.FRESHWATER in tile.resources:
                    tile.resources[ResourceType.FRESHWATER].quantity = round(
                        max(0.0, tile.resources[ResourceType.FRESHWATER].quantity * (1.0 - 0.18 * severity)), 2
                    )
            elif dtype == DisasterType.WILDFIRE:
                if ResourceType.WOOD in tile.resources:
                    tile.resources[ResourceType.WOOD].quantity = round(
                        max(0.0, tile.resources[ResourceType.WOOD].quantity * (1.0 - 0.25 * severity)), 2
                    )
            elif dtype == DisasterType.FLOOD:
                if ResourceType.FERTILE_LAND in tile.resources:
                    # Floods briefly damage then enrich alluvial soil.
                    deposit = tile.resources[ResourceType.FERTILE_LAND]
                    deposit.quantity = round(min(deposit.max_quantity, deposit.quantity * 1.04), 2)

        affected_civs: list[str] = []
        for civ in civilizations:
            if not civ.is_alive or civ.spawn_x is None or civ.spawn_y is None:
                continue
            if math.hypot(civ.spawn_x - epicenter.x, civ.spawn_y - epicenter.y) <= radius + 0.5:
                affected_civs.append(civ.name)
                if dtype in {DisasterType.DROUGHT, DisasterType.COLD_SNAP}:
                    civ.resources.food = round(max(0.0, civ.resources.food * (1.0 - 0.08 * severity)), 2)
                    civ.resources.water = round(max(0.0, civ.resources.water * (1.0 - 0.12 * severity)), 2)
                else:
                    civ.resources.materials = round(max(0.0, civ.resources.materials * (1.0 - 0.06 * severity)), 2)
                civ.population.health = round(max(0.1, civ.population.health - 0.05 * severity), 4)

        summary = (
            f"{dtype.value} (severity {severity:.2f}) struck ({epicenter.x}, {epicenter.y}) "
            f"affecting {len(affected_tiles)} tiles"
            + (f" and civilizations: {', '.join(affected_civs)}." if affected_civs else ".")
        )

        return DisasterEvent(
            tick=tick,
            year=year,
            season=season,
            disaster_type=dtype,
            severity=severity,
            epicenter_x=epicenter.x,
            epicenter_y=epicenter.y,
            radius=radius,
            affected_tiles=len(affected_tiles),
            affected_civilizations=affected_civs,
            effects_summary=summary,
            validated=True,
        )
