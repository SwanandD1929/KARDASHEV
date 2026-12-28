"""Tile-based resource gathering with depletion, accessibility checks, and fairness."""

from __future__ import annotations

import math

from app.models.geography import ResourceType, TerrainType, Tile, WorldMap
from app.simulation.world_generator import WATER_TERRAINS

# Deep marine and barren ice peaks are inaccessible for early land gathering.
INACCESSIBLE_FOR_LAND = {
    TerrainType.DEEP_OCEAN,
    TerrainType.OCEAN,
    TerrainType.COAST,
}

# Freshwater can be drawn from lakes, rivers, and habitable land tiles.
WATER_ACCESSIBLE_TERRAINS = {
    TerrainType.LAKE,
    TerrainType.RIVER,
    TerrainType.PLAINS,
    TerrainType.FOREST,
    TerrainType.HILLS,
    TerrainType.DESERT,
    TerrainType.TUNDRA,
    TerrainType.MOUNTAIN,
}


def get_accessible_tiles(
    world_map: WorldMap,
    cx: int,
    cy: int,
    radius: int,
    *,
    allow_freshwater_bodies: bool = False,
) -> list[Tile]:
    """Return tiles within radius of (cx, cy) that a settlement can legally exploit."""
    accessible: list[Tile] = []
    for tile in world_map.tiles:
        if math.hypot(tile.x - cx, tile.y - cy) > radius + 0.01:
            continue
        if allow_freshwater_bodies:
            if tile.terrain in WATER_ACCESSIBLE_TERRAINS or tile.has_river:
                accessible.append(tile)
        else:
            if tile.terrain not in INACCESSIBLE_FOR_LAND and tile.terrain != TerrainType.LAKE:
                accessible.append(tile)
    return accessible


def gather_from_map(
    world_map: WorldMap,
    cx: int,
    cy: int,
    resource_type: ResourceType,
    target_amount: float,
    radius: int = 2,
) -> tuple[float, int]:
    """Extract up to `target_amount` of `resource_type` from accessible tiles around (cx, cy).

    Mutates tile deposit quantities in place so subsequent civilizations on the same
    tick cannot over-exploit a shared tile beyond its remaining quantity.

    Returns (actual_gathered, tiles_tapped).
    """
    if target_amount <= 0.0:
        return 0.0, 0

    allow_water = resource_type == ResourceType.FRESHWATER
    candidates = get_accessible_tiles(
        world_map,
        cx,
        cy,
        radius,
        allow_freshwater_bodies=allow_water,
    )

    # Prefer tiles with highest available yield first (distance breaks ties).
    def rank(tile: Tile) -> tuple[float, float]:
        dep = tile.resources.get(resource_type)
        if dep is None or dep.quantity <= 0.0:
            return (0.0, -999.0)
        effective = dep.quantity * max(0.1, dep.availability)
        dist = math.hypot(tile.x - cx, tile.y - cy)
        return (effective, -dist)

    candidates.sort(key=rank, reverse=True)

    remaining = target_amount
    total_gathered = 0.0
    tiles_tapped = 0

    for tile in candidates:
        if remaining <= 0.01:
            break
        deposit = tile.resources.get(resource_type)
        if deposit is None or deposit.quantity <= 0.0 or deposit.availability <= 0.0:
            continue

        # Respect both remaining quantity and tile accessibility/availability.
        max_extractable = deposit.quantity * max(0.1, deposit.availability)
        take = min(remaining, max_extractable, deposit.quantity)
        if take <= 0.01:
            continue

        deposit.quantity = round(max(0.0, deposit.quantity - take), 2)
        total_gathered += take
        remaining -= take
        tiles_tapped += 1

    return round(total_gathered, 2), tiles_tapped


def is_valid_gather_origin(world_map: WorldMap, x: int | None, y: int | None) -> bool:
    """Validate that a civilization's coordinates are in-bounds and habitable land."""
    if x is None or y is None:
        return False
    if not (0 <= x < world_map.width and 0 <= y < world_map.height):
        return False
    for tile in world_map.tiles:
        if tile.x == x and tile.y == y:
            return tile.terrain not in WATER_TERRAINS
    return False
