"""Lightweight SQLite repository for worlds, terrain tiles, civilizations, and history."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.models.civilization import Civilization
from app.models.environment import (
    ClimateZone,
    DisasterEvent,
    EnvironmentState,
    Season,
    SimulationClock,
)
from app.models.geography import (
    ResourceType,
    TerrainType,
    Tile,
    TileResource,
    WorldMap,
    WorldMapMetadata,
)
from app.models.world import CivilizationEvent, TickSnapshot, WorldState, WorldSummary


class Database:
    """Stores persistent world state, terrain grid, disasters, and tick history in SQLite."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _ensure_column(
        self,
        conn: sqlite3.Connection,
        table: str,
        column: str,
        definition: str,
    ) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS worlds (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    width INTEGER NOT NULL DEFAULT 40,
                    height INTEGER NOT NULL DEFAULT 24,
                    tick INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    years_per_tick INTEGER NOT NULL,
                    ticks_per_season INTEGER NOT NULL DEFAULT 1,
                    season TEXT NOT NULL DEFAULT 'Spring',
                    paused INTEGER NOT NULL DEFAULT 1,
                    speed_ticks_per_sec REAL NOT NULL DEFAULT 1.0,
                    environment_json TEXT NOT NULL DEFAULT '{}',
                    map_meta_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS world_tiles (
                    world_id TEXT NOT NULL,
                    x INTEGER NOT NULL,
                    y INTEGER NOT NULL,
                    elevation REAL NOT NULL,
                    temperature_c REAL NOT NULL,
                    rainfall_mm REAL NOT NULL,
                    terrain TEXT NOT NULL,
                    climate_zone TEXT NOT NULL,
                    has_river INTEGER NOT NULL,
                    continent_id INTEGER,
                    habitability_score REAL NOT NULL,
                    resources_json TEXT NOT NULL,
                    PRIMARY KEY (world_id, x, y),
                    FOREIGN KEY (world_id) REFERENCES worlds(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_world_tiles_terrain
                    ON world_tiles(world_id, terrain);

                CREATE INDEX IF NOT EXISTS idx_world_tiles_climate
                    ON world_tiles(world_id, climate_zone);

                CREATE TABLE IF NOT EXISTS civilizations (
                    id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    FOREIGN KEY (world_id) REFERENCES worlds(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_civilizations_world
                    ON civilizations(world_id);

                CREATE TABLE IF NOT EXISTS tick_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    world_id TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    season TEXT NOT NULL DEFAULT 'Spring',
                    timestamp TEXT NOT NULL,
                    events_json TEXT NOT NULL,
                    disasters_json TEXT NOT NULL DEFAULT '[]',
                    UNIQUE(world_id, tick),
                    FOREIGN KEY (world_id) REFERENCES worlds(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_tick_history_world_tick
                    ON tick_history(world_id, tick DESC);

                CREATE TABLE IF NOT EXISTS disaster_events (
                    id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    season TEXT NOT NULL,
                    disaster_type TEXT NOT NULL,
                    severity REAL NOT NULL,
                    epicenter_x INTEGER NOT NULL,
                    epicenter_y INTEGER NOT NULL,
                    radius INTEGER NOT NULL,
                    event_json TEXT NOT NULL,
                    FOREIGN KEY (world_id) REFERENCES worlds(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_disasters_world_tick
                    ON disaster_events(world_id, tick DESC);

                CREATE TABLE IF NOT EXISTS civilization_events (
                    id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    season TEXT NOT NULL,
                    civilization_id TEXT NOT NULL,
                    civilization_name TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    message TEXT NOT NULL,
                    FOREIGN KEY (world_id) REFERENCES worlds(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_civ_events_world_tick
                    ON civilization_events(world_id, tick DESC);
                """
            )

            # Safe non-breaking migrations for existing Milestone 1/2 SQLite databases.
            self._ensure_column(conn, "worlds", "width", "INTEGER NOT NULL DEFAULT 40")
            self._ensure_column(conn, "worlds", "height", "INTEGER NOT NULL DEFAULT 24")
            self._ensure_column(conn, "worlds", "ticks_per_season", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column(conn, "worlds", "season", "TEXT NOT NULL DEFAULT 'Spring'")
            self._ensure_column(conn, "worlds", "paused", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column(conn, "worlds", "speed_ticks_per_sec", "REAL NOT NULL DEFAULT 1.0")
            self._ensure_column(conn, "worlds", "environment_json", "TEXT NOT NULL DEFAULT '{}'")
            self._ensure_column(conn, "worlds", "map_meta_json", "TEXT")
            self._ensure_column(conn, "tick_history", "season", "TEXT NOT NULL DEFAULT 'Spring'")
            self._ensure_column(conn, "tick_history", "disasters_json", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column(
                conn,
                "tick_history",
                "civilization_events_json",
                "TEXT NOT NULL DEFAULT '[]'",
            )

    def save_world(
        self,
        world: WorldState,
        snapshot: TickSnapshot | None = None,
        world_map: WorldMap | None = None,
        *,
        replace_civilizations: bool = False,
    ) -> None:
        """Persist world state, optional terrain map, disasters, and tick snapshot atomically."""
        if world_map is not None:
            meta = WorldMapMetadata(
                width=world_map.width,
                height=world_map.height,
                seed=world_map.seed,
                ocean_ratio=world_map.ocean_ratio,
                continent_count=world_map.continent_count,
                river_count=world_map.river_count,
                lake_count=world_map.lake_count,
                terrain_counts=world_map.terrain_counts,
                resource_totals=world_map.resource_totals,
            )
            world.map_metadata = meta

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO worlds (
                    id, name, seed, width, height, tick, year, years_per_tick,
                    ticks_per_season, season, paused, speed_ticks_per_sec,
                    environment_json, map_meta_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    seed = excluded.seed,
                    width = excluded.width,
                    height = excluded.height,
                    tick = excluded.tick,
                    year = excluded.year,
                    years_per_tick = excluded.years_per_tick,
                    ticks_per_season = excluded.ticks_per_season,
                    season = excluded.season,
                    paused = excluded.paused,
                    speed_ticks_per_sec = excluded.speed_ticks_per_sec,
                    environment_json = excluded.environment_json,
                    map_meta_json = excluded.map_meta_json,
                    updated_at = excluded.updated_at
                """,
                (
                    world.id,
                    world.name,
                    world.seed,
                    world.width,
                    world.height,
                    world.tick,
                    world.year,
                    world.years_per_tick,
                    world.clock.ticks_per_season,
                    world.clock.season.value,
                    1 if world.clock.paused else 0,
                    world.clock.speed_ticks_per_sec,
                    world.environment.model_dump_json(),
                    world.map_metadata.model_dump_json() if world.map_metadata else None,
                    world.created_at.isoformat(),
                    world.updated_at.isoformat(),
                ),
            )

            if replace_civilizations:
                conn.execute("DELETE FROM civilizations WHERE world_id = ?", (world.id,))

            for civ in world.civilizations:
                conn.execute(
                    """
                    INSERT INTO civilizations (id, world_id, name, state_json)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        state_json = excluded.state_json
                    """,
                    (civ.id, world.id, civ.name, civ.model_dump_json()),
                )

            if world_map is not None:
                conn.execute("DELETE FROM world_tiles WHERE world_id = ?", (world.id,))
                conn.executemany(
                    """
                    INSERT INTO world_tiles (
                        world_id, x, y, elevation, temperature_c, rainfall_mm,
                        terrain, climate_zone, has_river, continent_id,
                        habitability_score, resources_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            world.id,
                            tile.x,
                            tile.y,
                            tile.elevation,
                            tile.temperature_c,
                            tile.rainfall_mm,
                            tile.terrain.value,
                            tile.climate_zone.value,
                            1 if tile.has_river else 0,
                            tile.continent_id,
                            tile.habitability_score,
                            json.dumps(
                                {k.value: v.model_dump(mode="json") for k, v in tile.resources.items()}
                            ),
                        )
                        for tile in world_map.tiles
                    ],
                )

            if snapshot is not None:
                events_json = json.dumps(
                    [event.model_dump(mode="json") for event in snapshot.events]
                )
                civ_events_json = json.dumps(
                    [ev.model_dump(mode="json") for ev in snapshot.civilization_events]
                )
                disasters_json = json.dumps(
                    [d.model_dump(mode="json") for d in snapshot.disasters]
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO tick_history (
                        world_id, tick, year, season, timestamp,
                        events_json, civilization_events_json, disasters_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot.world_id,
                        snapshot.tick,
                        snapshot.year,
                        snapshot.season.value,
                        snapshot.timestamp.isoformat(),
                        events_json,
                        civ_events_json,
                        disasters_json,
                    ),
                )
                for ev in snapshot.civilization_events:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO civilization_events (
                            id, world_id, tick, year, season, civilization_id,
                            civilization_name, event_type, severity, message
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ev.id,
                            world.id,
                            ev.tick,
                            ev.year,
                            ev.season.value,
                            ev.civilization_id,
                            ev.civilization_name,
                            ev.event_type.value,
                            ev.severity,
                            ev.message,
                        ),
                    )
                for disaster in snapshot.disasters:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO disaster_events (
                            id, world_id, tick, year, season, disaster_type,
                            severity, epicenter_x, epicenter_y, radius, event_json
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            disaster.id,
                            world.id,
                            disaster.tick,
                            disaster.year,
                            disaster.season.value,
                            disaster.disaster_type.value,
                            disaster.severity,
                            disaster.epicenter_x,
                            disaster.epicenter_y,
                            disaster.radius,
                            disaster.model_dump_json(),
                        ),
                    )

    def clear_world_history(self, world_id: str) -> None:
        """Clear tick history, civilization events, and disaster events when resetting a world."""
        with self._connect() as conn:
            conn.execute("DELETE FROM tick_history WHERE world_id = ?", (world_id,))
            conn.execute("DELETE FROM disaster_events WHERE world_id = ?", (world_id,))
            conn.execute("DELETE FROM civilization_events WHERE world_id = ?", (world_id,))

    def list_worlds(self) -> list[WorldSummary]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    w.id,
                    w.name,
                    w.seed,
                    w.width,
                    w.height,
                    w.tick,
                    w.year,
                    w.season,
                    w.paused,
                    w.created_at,
                    w.updated_at,
                    COUNT(c.id) AS civilization_count
                FROM worlds w
                LEFT JOIN civilizations c ON c.world_id = w.id
                GROUP BY w.id
                ORDER BY w.updated_at DESC
                """
            ).fetchall()

        return [
            WorldSummary(
                id=row["id"],
                name=row["name"],
                seed=row["seed"],
                width=row["width"],
                height=row["height"],
                tick=row["tick"],
                year=row["year"],
                season=Season(row["season"]),
                paused=bool(row["paused"]),
                civilization_count=row["civilization_count"],
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]

    def get_world(self, world_id: str) -> WorldState | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM worlds WHERE id = ?",
                (world_id,),
            ).fetchone()
            if row is None:
                return None

            civ_rows = conn.execute(
                "SELECT state_json FROM civilizations WHERE world_id = ? ORDER BY name ASC",
                (world_id,),
            ).fetchall()

        civilizations = [Civilization.model_validate_json(r["state_json"]) for r in civ_rows]
        season = Season(row["season"])
        clock = SimulationClock(
            tick=row["tick"],
            year=row["year"],
            season=season,
            years_per_tick=row["years_per_tick"],
            ticks_per_season=row["ticks_per_season"],
            paused=bool(row["paused"]),
            speed_ticks_per_sec=row["speed_ticks_per_sec"],
        )

        raw_env = row["environment_json"]
        environment = (
            EnvironmentState.model_validate_json(raw_env)
            if raw_env and raw_env != "{}"
            else EnvironmentState(season=season)
        )
        raw_meta = row["map_meta_json"]
        map_meta = WorldMapMetadata.model_validate_json(raw_meta) if raw_meta else None

        return WorldState(
            id=row["id"],
            name=row["name"],
            seed=row["seed"],
            width=row["width"],
            height=row["height"],
            tick=row["tick"],
            year=row["year"],
            years_per_tick=row["years_per_tick"],
            clock=clock,
            environment=environment,
            map_metadata=map_meta,
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            civilizations=civilizations,
        )

    def _row_to_tile(self, row: sqlite3.Row) -> Tile:
        raw_resources = json.loads(row["resources_json"])
        resources = {
            ResourceType(k): TileResource.model_validate(v)
            for k, v in raw_resources.items()
        }
        return Tile(
            x=row["x"],
            y=row["y"],
            elevation=row["elevation"],
            temperature_c=row["temperature_c"],
            rainfall_mm=row["rainfall_mm"],
            terrain=TerrainType(row["terrain"]),
            climate_zone=ClimateZone(row["climate_zone"]),
            has_river=bool(row["has_river"]),
            continent_id=row["continent_id"],
            habitability_score=row["habitability_score"],
            resources=resources,
        )

    def get_world_map(self, world_id: str) -> WorldMap | None:
        world = self.get_world(world_id)
        if world is None or world.map_metadata is None:
            return None
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM world_tiles WHERE world_id = ? ORDER BY y ASC, x ASC",
                (world_id,),
            ).fetchall()
        tiles = [self._row_to_tile(row) for row in rows]
        return WorldMap(
            **world.map_metadata.model_dump(),
            tiles=tiles,
        )

    def get_world_tiles(
        self,
        world_id: str,
        *,
        terrain: str | None = None,
        climate_zone: str | None = None,
        x_min: int | None = None,
        x_max: int | None = None,
        y_min: int | None = None,
        y_max: int | None = None,
    ) -> list[Tile]:
        clauses = ["world_id = ?"]
        params: list[object] = [world_id]

        if terrain is not None:
            clauses.append("terrain = ?")
            params.append(terrain)
        if climate_zone is not None:
            clauses.append("climate_zone = ?")
            params.append(climate_zone)
        if x_min is not None:
            clauses.append("x >= ?")
            params.append(x_min)
        if x_max is not None:
            clauses.append("x <= ?")
            params.append(x_max)
        if y_min is not None:
            clauses.append("y >= ?")
            params.append(y_min)
        if y_max is not None:
            clauses.append("y <= ?")
            params.append(y_max)

        sql = f"SELECT * FROM world_tiles WHERE {' AND '.join(clauses)} ORDER BY y ASC, x ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_tile(row) for row in rows]

    def get_disasters(self, world_id: str, limit: int = 30) -> list[DisasterEvent]:
        safe_limit = max(1, min(limit, 200))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_json
                FROM disaster_events
                WHERE world_id = ?
                ORDER BY tick DESC
                LIMIT ?
                """,
                (world_id, safe_limit),
            ).fetchall()
        return [DisasterEvent.model_validate_json(row["event_json"]) for row in rows]

    def delete_world(self, world_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM worlds WHERE id = ?", (world_id,))
            return cursor.rowcount > 0

    def get_civilization_events(
        self,
        world_id: str,
        *,
        limit: int = 40,
        civilization_id: str | None = None,
        event_type: str | None = None,
    ) -> list[CivilizationEvent]:
        safe_limit = max(1, min(limit, 500))
        clauses = ["world_id = ?"]
        params: list[object] = [world_id]
        if civilization_id:
            clauses.append("civilization_id = ?")
            params.append(civilization_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        params.append(safe_limit)
        sql = (
            f"SELECT id, tick, year, season, civilization_id, civilization_name, "
            f"event_type, severity, message FROM civilization_events "
            f"WHERE {' AND '.join(clauses)} ORDER BY tick DESC, rowid DESC LIMIT ?"
        )
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            CivilizationEvent(
                id=row["id"],
                tick=row["tick"],
                year=row["year"],
                season=Season(row["season"]),
                civilization_id=row["civilization_id"],
                civilization_name=row["civilization_name"],
                event_type=row["event_type"],
                severity=row["severity"],
                message=row["message"],
            )
            for row in rows
        ]

    def get_history(self, world_id: str, limit: int = 50) -> list[TickSnapshot]:
        safe_limit = max(1, min(limit, 500))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT world_id, tick, year, season, timestamp,
                       events_json, civilization_events_json, disasters_json
                FROM tick_history
                WHERE world_id = ?
                ORDER BY tick DESC
                LIMIT ?
                """,
                (world_id, safe_limit),
            ).fetchall()

        return [
            TickSnapshot(
                world_id=row["world_id"],
                tick=row["tick"],
                year=row["year"],
                season=Season(row["season"]),
                timestamp=datetime.fromisoformat(row["timestamp"]),
                events=json.loads(row["events_json"]),
                civilization_events=json.loads(row["civilization_events_json"]),
                disasters=json.loads(row["disasters_json"]),
            )
            for row in rows
        ]
