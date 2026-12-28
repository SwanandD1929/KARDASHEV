"""Deterministic procedural world generator with geography, hydrology, climate, and resources."""

from __future__ import annotations

import hashlib
import math
import random
from collections import Counter, deque

from app.models.environment import ClimateZone
from app.models.geography import (
    ResourceType,
    TerrainType,
    Tile,
    TileResource,
    WorldMap,
)


WATER_TERRAINS = {
    TerrainType.DEEP_OCEAN,
    TerrainType.OCEAN,
    TerrainType.COAST,
    TerrainType.LAKE,
}

HABITABLE_TERRAINS = {
    TerrainType.PLAINS,
    TerrainType.FOREST,
    TerrainType.HILLS,
    TerrainType.RIVER,
}


def _seed_rng(seed: int, salt: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{salt}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _smoothstep(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _value_noise_2d(
    width: int,
    height: int,
    grid_w: int,
    grid_h: int,
    rng: random.Random,
) -> list[list[float]]:
    """Generate smooth 2D interpolated value noise in [0.0, 1.0]."""
    lattice = [
        [rng.random() for _ in range(grid_w + 1)]
        for _ in range(grid_h + 1)
    ]
    out: list[list[float]] = []
    for y in range(height):
        vy = (y / max(height - 1, 1)) * (grid_h - 1)
        y0 = int(math.floor(vy))
        y1 = min(y0 + 1, grid_h)
        ty = _smoothstep(vy - y0)
        row: list[float] = []
        for x in range(width):
            vx = (x / max(width - 1, 1)) * (grid_w - 1)
            x0 = int(math.floor(vx))
            x1 = min(x0 + 1, grid_w)
            tx = _smoothstep(vx - x0)

            n00 = lattice[y0][x0]
            n10 = lattice[y0][x1]
            n01 = lattice[y1][x0]
            n11 = lattice[y1][x1]

            nx0 = n00 + (n10 - n00) * tx
            nx1 = n01 + (n11 - n01) * tx
            row.append(nx0 + (nx1 - nx0) * ty)
        out.append(row)
    return out


def _fbm_field(
    width: int,
    height: int,
    seed: int,
    salt: str,
    octaves: list[tuple[int, int, float]],
) -> list[list[float]]:
    """Blend multiple value-noise octaves normalized to [0.0, 1.0]."""
    rng = _seed_rng(seed, salt)
    total_weight = sum(weight for _, _, weight in octaves)
    field = [[0.0 for _ in range(width)] for _ in range(height)]

    for gw, gh, weight in octaves:
        layer = _value_noise_2d(width, height, max(2, gw), max(2, gh), rng)
        for y in range(height):
            for x in range(width):
                field[y][x] += layer[y][x] * weight

    lo = min(val for row in field for val in row)
    hi = max(val for row in field for val in row)
    span = max(hi - lo, 1e-6)
    return [[(val - lo) / span for val in row] for row in field]


def _neighbors4(x: int, y: int, width: int, height: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    if x > 0:
        out.append((x - 1, y))
    if x < width - 1:
        out.append((x + 1, y))
    if y > 0:
        out.append((x, y - 1))
    if y < height - 1:
        out.append((x, y + 1))
    return out


def _neighbors8(x: int, y: int, width: int, height: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            nx, ny = x + dx, y + dy
            if 0 <= nx < width and 0 <= ny < height:
                out.append((nx, ny))
    return out


def _classify_climate(latitude_abs: float, elevation: float, rainfall_mm: float, temp_c: float) -> ClimateZone:
    if elevation >= 0.78 and temp_c < 10.0:
        return ClimateZone.ALPINE
    if temp_c <= -2.0 or latitude_abs >= 0.80:
        return ClimateZone.POLAR
    if rainfall_mm < 360.0 and temp_c >= 8.0:
        return ClimateZone.ARID
    if latitude_abs <= 0.24 and temp_c >= 19.0:
        return ClimateZone.TROPICAL
    if latitude_abs <= 0.44 and temp_c >= 12.0:
        return ClimateZone.SUBTROPICAL
    return ClimateZone.TEMPERATE


def _make_deposit(quantity: float, regen_rate: float = 0.0, availability: float = 1.0) -> TileResource:
    qty = round(max(0.0, quantity), 2)
    avail = 0.0 if qty <= 0.0 else round(max(0.05, min(1.0, availability)), 3)
    return TileResource(
        quantity=qty,
        max_quantity=qty,
        availability=avail,
        regeneration_rate=round(max(0.0, regen_rate), 3),
    )


class WorldGenerator:
    """Generates deterministic, geographically grounded planetary grids."""

    SEA_LEVEL = 0.42

    def generate(self, seed: int, width: int = 40, height: int = 24) -> WorldMap:
        width = max(12, min(width, 96))
        height = max(10, min(height, 64))

        # 1. Elevation field with continental shaping so oceans & continents form naturally.
        raw_elev = _fbm_field(
            width,
            height,
            seed,
            "elevation",
            octaves=[
                (4, 3, 0.50),
                (8, 5, 0.28),
                (14, 9, 0.14),
                (22, 14, 0.08),
            ],
        )
        elevation: list[list[float]] = []
        for y in range(height):
            ny = (y / max(height - 1, 1)) * 2.0 - 1.0
            row: list[float] = []
            for x in range(width):
                nx = (x / max(width - 1, 1)) * 2.0 - 1.0
                # Gentle continental shelf falloff near map poles & edges.
                edge_dist = max(abs(nx), abs(ny))
                radial_penalty = 0.24 * max(0.0, edge_dist - 0.58) ** 1.4 * 4.0
                # Subtle mid-ocean ridge splitting effect for multi-continent layout.
                elev_val = raw_elev[y][x] * 0.92 + 0.12 - radial_penalty
                row.append(max(0.0, min(1.0, elev_val)))
            elevation.append(row)

        # Normalize sea level quantile so roughly 44-58% of tiles are ocean/water.
        flat_elev = sorted(v for r in elevation for v in r)
        sea_threshold = flat_elev[int(len(flat_elev) * 0.46)]
        # Remap smoothly so sea_threshold lands cleanly on SEA_LEVEL (0.42).
        for y in range(height):
            for x in range(width):
                e = elevation[y][x]
                if e <= sea_threshold:
                    elevation[y][x] = (e / max(sea_threshold, 1e-6)) * self.SEA_LEVEL
                else:
                    elevation[y][x] = self.SEA_LEVEL + (
                        (e - sea_threshold) / max(1.0 - sea_threshold, 1e-6)
                    ) * (1.0 - self.SEA_LEVEL)

        # 2. Label continents via BFS flood-fill over land cells.
        continent_map: list[list[int | None]] = [[None for _ in range(width)] for _ in range(height)]
        continent_id = 0
        for y in range(height):
            for x in range(width):
                if elevation[y][x] >= self.SEA_LEVEL and continent_map[y][x] is None:
                    continent_id += 1
                    queue: deque[tuple[int, int]] = deque([(x, y)])
                    continent_map[y][x] = continent_id
                    while queue:
                        cx, cy = queue.popleft()
                        for nx, ny in _neighbors4(cx, cy, width, height):
                            if elevation[ny][nx] >= self.SEA_LEVEL and continent_map[ny][nx] is None:
                                continent_map[ny][nx] = continent_id
                                queue.append((nx, ny))

        # 3. Distance-to-ocean field (BFS) for coastal moisture & rainfall modeling.
        ocean_dist = [[999 for _ in range(width)] for _ in range(height)]
        water_q: deque[tuple[int, int]] = deque()
        for y in range(height):
            for x in range(width):
                if elevation[y][x] < self.SEA_LEVEL:
                    ocean_dist[y][x] = 0
                    water_q.append((x, y))
        while water_q:
            cx, cy = water_q.popleft()
            for nx, ny in _neighbors4(cx, cy, width, height):
                if ocean_dist[ny][nx] > ocean_dist[cy][cx] + 1:
                    ocean_dist[ny][nx] = ocean_dist[cy][cx] + 1
                    water_q.append((nx, ny))

        # 4. Temperature (°C) from latitude, elevation lapse rate, and regional noise.
        temp_noise = _fbm_field(width, height, seed, "temperature", [(5, 4, 0.7), (10, 7, 0.3)])
        temperature: list[list[float]] = []
        for y in range(height):
            lat_abs = abs((y / max(height - 1, 1)) * 2.0 - 1.0)
            base_temp = 29.0 - 44.0 * (lat_abs ** 1.25)
            row = []
            for x in range(width):
                alt_above_sea = max(0.0, elevation[y][x] - self.SEA_LEVEL)
                lapse = -28.0 * alt_above_sea
                t = base_temp + lapse + (temp_noise[y][x] - 0.5) * 7.0
                row.append(round(max(-28.0, min(42.0, t)), 1))
            temperature.append(row)

        # 5. Rainfall (mm/year) from latitude bands, ocean proximity, and orographic rain shadow.
        moisture_noise = _fbm_field(width, height, seed, "moisture", [(5, 4, 0.55), (11, 8, 0.45)])
        rainfall: list[list[float]] = []
        max_dist = max(1, max(d for r in ocean_dist for d in r))
        for y in range(height):
            lat_abs = abs((y / max(height - 1, 1)) * 2.0 - 1.0)
            # Wet near equator (ITCZ) and mid-latitudes; drier subtropical belt (~0.33).
            lat_wetness = (
                0.78
                + 0.38 * math.exp(-((lat_abs / 0.22) ** 2))
                - 0.32 * math.exp(-(((lat_abs - 0.38) / 0.14) ** 2))
                + 0.16 * math.exp(-(((lat_abs - 0.66) / 0.16) ** 2))
            )
            row = []
            for x in range(width):
                prox_factor = 1.15 - 0.62 * (ocean_dist[y][x] / max_dist)
                # Rain shadow east of high mountain ridges (simplified prevailing westerlies).
                shadow = 0.0
                if x > 0 and elevation[y][x - 1] > 0.72 and elevation[y][x] < elevation[y][x - 1]:
                    shadow = 0.32
                rain_norm = max(
                    0.05,
                    (moisture_noise[y][x] * 0.72 + 0.28) * lat_wetness * prox_factor - shadow,
                )
                row.append(round(max(40.0, min(2800.0, rain_norm * 1650.0)), 1))
            rainfall.append(row)

        # 6. Inland lakes: low interior land depressions with moderate+ rainfall.
        lake_mask = [[False for _ in range(width)] for _ in range(height)]
        lake_count = 0
        max_lakes = max(2, (width * height) // 260)
        lake_candidates: list[tuple[float, int, int]] = []
        for y in range(1, height - 1):
            for x in range(1, width - 1):
                if elevation[y][x] < self.SEA_LEVEL + 0.02 or elevation[y][x] > 0.62:
                    continue
                if ocean_dist[y][x] < 2 or rainfall[y][x] < 650.0 or temperature[y][x] < -2.0:
                    continue
                avg_neighbor = sum(elevation[ny][nx] for nx, ny in _neighbors4(x, y, width, height)) / 4.0
                depression = avg_neighbor - elevation[y][x]
                if depression >= -0.01:
                    lake_candidates.append((depression + rainfall[y][x] / 10000.0, x, y))

        lake_candidates.sort(reverse=True)
        for _, lx, ly in lake_candidates:
            if lake_count >= max_lakes:
                break
            if any(
                lake_mask[ny][nx]
                for ny in range(max(0, ly - 3), min(height, ly + 4))
                for nx in range(max(0, lx - 3), min(width, lx + 4))
            ):
                continue
            lake_mask[ly][lx] = True
            lake_count += 1
            # Optionally expand into one adjacent low tile to form organic lakes.
            best_adj = min(
                _neighbors4(lx, ly, width, height),
                key=lambda pt: elevation[pt[1]][pt[0]],
            )
            bx, by = best_adj
            if elevation[by][bx] >= self.SEA_LEVEL + 0.01 and elevation[by][bx] <= 0.62:
                lake_mask[by][bx] = True

        # 7. Rivers: carve steepest-descent paths from wet upland headwaters to water.
        river_mask = [[False for _ in range(width)] for _ in range(height)]
        rng_river = _seed_rng(seed, "rivers")
        target_rivers = max(3, (width * height) // 160)
        headwaters = [
            (elevation[y][x] + rainfall[y][x] / 4000.0, x, y)
            for y in range(1, height - 1)
            for x in range(1, width - 1)
            if 0.60 <= elevation[y][x] <= 0.90
            and rainfall[y][x] >= 700.0
            and temperature[y][x] >= 0.0
            and not lake_mask[y][x]
        ]
        headwaters.sort(reverse=True)
        rng_river.shuffle(headwaters[: max(1, len(headwaters) // 3)])

        river_count = 0
        used_starts: list[tuple[int, int]] = []
        for _, sx, sy in headwaters:
            if river_count >= target_rivers:
                break
            if any(abs(sx - ux) + abs(sy - uy) < 5 for ux, uy in used_starts):
                continue

            path: list[tuple[int, int]] = [(sx, sy)]
            visited = {(sx, sy)}
            cx, cy = sx, sy
            reached_water = False

            for _ in range(width + height):
                candidates = [
                    (nx, ny)
                    for nx, ny in _neighbors4(cx, cy, width, height)
                    if (nx, ny) not in visited
                ]
                if not candidates:
                    break
                # Prefer ocean/lake/existing river, otherwise steepest downhill.
                water_adj = [
                    pt
                    for pt in candidates
                    if elevation[pt[1]][pt[0]] < self.SEA_LEVEL
                    or lake_mask[pt[1]][pt[0]]
                    or river_mask[pt[1]][pt[0]]
                ]
                if water_adj:
                    reached_water = True
                    break
                next_pt = min(candidates, key=lambda pt: elevation[pt[1]][pt[0]])
                if elevation[next_pt[1]][next_pt[0]] > elevation[cy][cx] + 0.04:
                    break
                path.append(next_pt)
                visited.add(next_pt)
                cx, cy = next_pt

            if reached_water and len(path) >= 3:
                for px, py in path:
                    river_mask[py][px] = True
                used_starts.append((sx, sy))
                river_count += 1

        # 8. Separate mineral noise fields for non-uniform iron, copper, and coal deposits.
        iron_field = _fbm_field(width, height, seed, "iron", [(7, 5, 0.55), (15, 11, 0.45)])
        copper_field = _fbm_field(width, height, seed, "copper", [(6, 5, 0.5), (14, 10, 0.5)])
        coal_field = _fbm_field(width, height, seed, "coal", [(6, 4, 0.6), (13, 9, 0.4)])

        # 9. Classify terrain, climate zones, resources, and habitability per tile.
        tiles: list[Tile] = []
        terrain_counter: Counter[str] = Counter()
        resource_totals: Counter[str] = Counter()
        ocean_tiles = 0

        for y in range(height):
            lat_abs = abs((y / max(height - 1, 1)) * 2.0 - 1.0)
            for x in range(width):
                e = elevation[y][x]
                t = temperature[y][x]
                r = rainfall[y][x]
                has_river = river_mask[y][x]
                is_lake = lake_mask[y][x]
                climate = _classify_climate(lat_abs, e, r, t)

                if e < self.SEA_LEVEL - 0.16:
                    terrain = TerrainType.DEEP_OCEAN
                elif e < self.SEA_LEVEL - 0.04:
                    terrain = TerrainType.OCEAN
                elif e < self.SEA_LEVEL:
                    terrain = TerrainType.COAST
                elif is_lake:
                    terrain = TerrainType.LAKE
                elif has_river and e < 0.78:
                    terrain = TerrainType.RIVER
                elif e >= 0.80:
                    terrain = TerrainType.SNOW if t <= -1.0 else TerrainType.MOUNTAIN
                elif e >= 0.68:
                    terrain = TerrainType.HILLS if t > -2.0 else TerrainType.SNOW
                elif t <= -2.5:
                    terrain = TerrainType.SNOW
                elif t <= 3.5:
                    terrain = TerrainType.TUNDRA
                elif r < 380.0 and t >= 9.0:
                    terrain = TerrainType.DESERT
                elif r >= 820.0 and t >= 4.5:
                    terrain = TerrainType.FOREST
                else:
                    terrain = TerrainType.PLAINS

                if terrain in {TerrainType.DEEP_OCEAN, TerrainType.OCEAN, TerrainType.COAST}:
                    ocean_tiles += 1

                # Adjacent freshwater bonus (river or lake within 1 step).
                adj_freshwater = any(
                    river_mask[ny][nx] or lake_mask[ny][nx]
                    for nx, ny in _neighbors8(x, y, width, height)
                )

                resources = self._distribute_resources(
                    terrain=terrain,
                    elevation=e,
                    rainfall_mm=r,
                    has_river=has_river,
                    adj_freshwater=adj_freshwater,
                    iron_signal=iron_field[y][x],
                    copper_signal=copper_field[y][x],
                    coal_signal=coal_field[y][x],
                )

                habitability = self._compute_habitability(
                    terrain=terrain,
                    temp_c=t,
                    rainfall_mm=r,
                    has_river=has_river,
                    adj_freshwater=adj_freshwater,
                    resources=resources,
                )

                terrain_counter[terrain.value] += 1
                for res_type, deposit in resources.items():
                    resource_totals[res_type.value] += deposit.quantity

                tiles.append(
                    Tile(
                        x=x,
                        y=y,
                        elevation=round(e, 3),
                        temperature_c=t,
                        rainfall_mm=r,
                        terrain=terrain,
                        climate_zone=climate,
                        has_river=has_river,
                        continent_id=continent_map[y][x] if terrain not in {TerrainType.DEEP_OCEAN, TerrainType.OCEAN, TerrainType.COAST} else None,
                        habitability_score=habitability,
                        resources=resources,
                    )
                )

        return WorldMap(
            width=width,
            height=height,
            seed=seed,
            ocean_ratio=round(ocean_tiles / max(len(tiles), 1), 3),
            continent_count=continent_id,
            river_count=river_count,
            lake_count=lake_count,
            terrain_counts=dict(sorted(terrain_counter.items())),
            resource_totals={k: round(v, 1) for k, v in sorted(resource_totals.items())},
            tiles=tiles,
        )

    def _distribute_resources(
        self,
        *,
        terrain: TerrainType,
        elevation: float,
        rainfall_mm: float,
        has_river: bool,
        adj_freshwater: bool,
        iron_signal: float,
        copper_signal: float,
        coal_signal: float,
    ) -> dict[ResourceType, TileResource]:
        is_sea = terrain in {TerrainType.DEEP_OCEAN, TerrainType.OCEAN, TerrainType.COAST}

        if is_sea:
            return {
                ResourceType.WOOD: _make_deposit(0.0),
                ResourceType.STONE: _make_deposit(0.0),
                ResourceType.IRON: _make_deposit(0.0),
                ResourceType.COPPER: _make_deposit(0.0),
                ResourceType.COAL: _make_deposit(0.0),
                ResourceType.FRESHWATER: _make_deposit(0.0),
                ResourceType.FERTILE_LAND: _make_deposit(0.0),
            }

        # Wood — abundant in forests, moderate on plains/riverbanks/hills.
        if terrain == TerrainType.FOREST:
            wood = _make_deposit(90.0 + (rainfall_mm / 25.0), regen_rate=3.5, availability=0.95)
        elif terrain == TerrainType.RIVER:
            wood = _make_deposit(45.0, regen_rate=2.0, availability=0.85)
        elif terrain == TerrainType.PLAINS:
            wood = _make_deposit(22.0 + (rainfall_mm / 80.0), regen_rate=1.2, availability=0.75)
        elif terrain == TerrainType.HILLS:
            wood = _make_deposit(30.0 if rainfall_mm > 650 else 10.0, regen_rate=1.0, availability=0.7)
        else:
            wood = _make_deposit(0.0)

        # Stone — abundant in mountains and hills.
        if terrain == TerrainType.MOUNTAIN:
            stone = _make_deposit(160.0 + elevation * 60.0, availability=0.85)
        elif terrain == TerrainType.HILLS:
            stone = _make_deposit(95.0 + elevation * 40.0, availability=0.9)
        elif terrain in {TerrainType.DESERT, TerrainType.TUNDRA}:
            stone = _make_deposit(25.0, availability=0.6)
        elif terrain in {TerrainType.PLAINS, TerrainType.FOREST, TerrainType.RIVER}:
            stone = _make_deposit(18.0, availability=0.65)
        else:
            stone = _make_deposit(10.0, availability=0.4)

        # Non-uniform mineral deposits driven by independent noise signals.
        if terrain in {TerrainType.MOUNTAIN, TerrainType.HILLS} and iron_signal >= 0.56:
            iron_qty = 45.0 + (iron_signal - 0.56) * 280.0
            iron = _make_deposit(iron_qty, availability=0.75 if terrain == TerrainType.HILLS else 0.55)
        elif iron_signal >= 0.80 and terrain in {TerrainType.PLAINS, TerrainType.DESERT}:
            iron = _make_deposit(20.0 + (iron_signal - 0.80) * 120.0, availability=0.45)
        else:
            iron = _make_deposit(0.0)

        if terrain in {TerrainType.HILLS, TerrainType.MOUNTAIN, TerrainType.DESERT} and copper_signal >= 0.58:
            copper_qty = 35.0 + (copper_signal - 0.58) * 240.0
            copper = _make_deposit(copper_qty, availability=0.72)
        elif copper_signal >= 0.82 and terrain == TerrainType.PLAINS:
            copper = _make_deposit(18.0 + (copper_signal - 0.82) * 90.0, availability=0.5)
        else:
            copper = _make_deposit(0.0)

        if terrain in {TerrainType.HILLS, TerrainType.PLAINS, TerrainType.FOREST} and coal_signal >= 0.60:
            coal_qty = 40.0 + (coal_signal - 0.60) * 250.0
            coal = _make_deposit(coal_qty, availability=0.78)
        else:
            coal = _make_deposit(0.0)

        # Freshwater — rivers and lakes regenerate quickly; deserts are arid.
        if terrain in {TerrainType.RIVER, TerrainType.LAKE} or has_river:
            freshwater = _make_deposit(120.0, regen_rate=18.0, availability=1.0)
        elif adj_freshwater:
            freshwater = _make_deposit(75.0, regen_rate=10.0, availability=0.9)
        elif terrain == TerrainType.FOREST:
            freshwater = _make_deposit(40.0 + rainfall_mm / 50.0, regen_rate=4.5, availability=0.75)
        elif terrain == TerrainType.PLAINS:
            freshwater = _make_deposit(28.0 + rainfall_mm / 55.0, regen_rate=3.5, availability=0.7)
        elif terrain == TerrainType.DESERT:
            freshwater = _make_deposit(4.0, regen_rate=0.2, availability=0.2)
        else:
            freshwater = _make_deposit(18.0, regen_rate=1.5, availability=0.45)

        # Fertile land — alluvial riverbanks and temperate plains excel.
        if terrain == TerrainType.RIVER:
            fertile = _make_deposit(95.0, regen_rate=4.0, availability=0.98)
        elif terrain == TerrainType.PLAINS:
            fertile_base = 65.0 + min(30.0, rainfall_mm / 40.0)
            fertile = _make_deposit(fertile_base, regen_rate=3.0, availability=0.9)
        elif terrain == TerrainType.FOREST:
            fertile = _make_deposit(55.0, regen_rate=2.2, availability=0.78)
        elif terrain == TerrainType.HILLS:
            fertile = _make_deposit(28.0, regen_rate=1.0, availability=0.55)
        elif terrain == TerrainType.TUNDRA:
            fertile = _make_deposit(8.0, regen_rate=0.3, availability=0.25)
        else:
            fertile = _make_deposit(0.0)

        return {
            ResourceType.WOOD: wood,
            ResourceType.STONE: stone,
            ResourceType.IRON: iron,
            ResourceType.COPPER: copper,
            ResourceType.COAL: coal,
            ResourceType.FRESHWATER: freshwater,
            ResourceType.FERTILE_LAND: fertile,
        }

    def _compute_habitability(
        self,
        *,
        terrain: TerrainType,
        temp_c: float,
        rainfall_mm: float,
        has_river: bool,
        adj_freshwater: bool,
        resources: dict[ResourceType, TileResource],
    ) -> float:
        if terrain in WATER_TERRAINS or terrain in {TerrainType.SNOW, TerrainType.MOUNTAIN}:
            return 0.0
        if terrain == TerrainType.DESERT:
            base = 0.14
        elif terrain == TerrainType.TUNDRA:
            base = 0.18
        elif terrain == TerrainType.HILLS:
            base = 0.48
        elif terrain == TerrainType.FOREST:
            base = 0.62
        elif terrain == TerrainType.RIVER:
            base = 0.78
        else:  # PLAINS
            base = 0.70

        # Ideal mean temperature window ~10°C to 24°C.
        temp_score = max(0.0, 1.0 - abs(temp_c - 17.0) / 26.0)
        rain_score = max(0.0, min(1.0, rainfall_mm / 1000.0)) if rainfall_mm <= 1600 else max(0.4, 1.0 - (rainfall_mm - 1600) / 2200.0)
        water_bonus = 0.16 if (has_river or adj_freshwater) else 0.0
        fertile_bonus = 0.12 * min(1.0, resources[ResourceType.FERTILE_LAND].quantity / 90.0)
        wood_bonus = 0.06 * min(1.0, resources[ResourceType.WOOD].quantity / 80.0)

        score = base * 0.55 + temp_score * 0.22 + rain_score * 0.10 + water_bonus + fertile_bonus + wood_bonus
        return round(max(0.0, min(1.0, score)), 3)
