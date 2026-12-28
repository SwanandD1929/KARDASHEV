"""Geographically fair spawn-site selector for starting civilizations."""

from __future__ import annotations

import hashlib
import math
import random

from app.models.geography import ResourceType, Tile, WorldMap
from app.simulation.world_generator import HABITABLE_TERRAINS, WATER_TERRAINS


def summarize_nearby_resources(world_map: WorldMap, cx: int, cy: int, radius: int = 2) -> dict[str, float]:
    """Sum available resources within Euclidean radius of (cx, cy)."""
    totals: dict[str, float] = {res.value: 0.0 for res in ResourceType}
    for tile in world_map.tiles:
        if math.hypot(tile.x - cx, tile.y - cy) <= radius + 0.01:
            for res_type, deposit in tile.resources.items():
                totals[res_type.value] += deposit.quantity
    return {k: round(v, 1) for k, v in sorted(totals.items())}


def _spawn_suitability(world_map: WorldMap, tile: Tile) -> float:
    """Rate a tile as a fair starting location based on habitability and nearby resources."""
    if tile.terrain in WATER_TERRAINS or tile.terrain not in HABITABLE_TERRAINS:
        # Non-ideal fallback tiles still receive a tiny score if map is unusually harsh.
        return tile.habitability_score * 0.25

    nearby = summarize_nearby_resources(world_map, tile.x, tile.y, radius=2)
    wood_ok = min(1.0, nearby[ResourceType.WOOD.value] / 120.0)
    stone_ok = min(1.0, nearby[ResourceType.STONE.value] / 90.0)
    water_ok = min(1.0, nearby[ResourceType.FRESHWATER.value] / 140.0)
    fertile_ok = min(1.0, nearby[ResourceType.FERTILE_LAND.value] / 160.0)
    mineral_bonus = 0.08 if (
        nearby[ResourceType.IRON.value] > 0 or nearby[ResourceType.COPPER.value] > 0
    ) else 0.0

    return round(
        tile.habitability_score * 0.48
        + water_ok * 0.18
        + fertile_ok * 0.16
        + wood_ok * 0.10
        + stone_ok * 0.08
        + mineral_bonus,
        4,
    )


def find_suitable_spawn_locations(
    world_map: WorldMap,
    count: int,
    seed: int = 42,
    existing_coords: list[tuple[int, int]] | None = None,
) -> list[tuple[int, int]]:
    """Select `count` distinct, habitable, well-separated starting tile coordinates."""
    if count <= 0:
        return []

    occupied = set(existing_coords or [])
    chosen: list[tuple[int, int]] = list(occupied)
    results: list[tuple[int, int]] = []

    digest = hashlib.sha256(f"{seed}:spawns".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))

    scored_candidates: list[tuple[float, float, Tile]] = []
    for tile in world_map.tiles:
        if (tile.x, tile.y) in occupied:
            continue
        score = _spawn_suitability(world_map, tile)
        # Small deterministic tie-breaker so equally good sites vary cleanly across seeds.
        scored_candidates.append((score, rng.random() * 0.01, tile))

    scored_candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    # Prefer top habitable candidates first so settlements always start on good land.
    habitable_pool = [item for item in scored_candidates if item[2].terrain in HABITABLE_TERRAINS]
    pool = habitable_pool if len(habitable_pool) >= count else scored_candidates

    target_min_dist = max(4.0, math.hypot(world_map.width, world_map.height) / max(count + 1.5, 3.0))

    for _ in range(count):
        best_tile: Tile | None = None
        best_combined = -1.0

        # Relax minimum distance progressively if map space is tight.
        for relax in (1.0, 0.72, 0.45, 0.0):
            min_d = target_min_dist * relax
            for score, tie, tile in pool:
                if (tile.x, tile.y) in chosen:
                    continue
                if chosen:
                    nearest = min(math.hypot(tile.x - cx, tile.y - cy) for cx, cy in chosen)
                    if nearest < min_d:
                        continue
                    dist_bonus = min(0.28, nearest / max(world_map.width, world_map.height) * 0.45)
                else:
                    dist_bonus = 0.0
                combined = score + dist_bonus + tie
                if combined > best_combined:
                    best_combined = combined
                    best_tile = tile
            if best_tile is not None:
                break

        if best_tile is None:
            break

        chosen.append((best_tile.x, best_tile.y))
        results.append((best_tile.x, best_tile.y))

    return results
