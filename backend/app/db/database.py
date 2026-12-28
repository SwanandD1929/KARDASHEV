"""Lightweight SQLite repository for worlds, civilizations, and tick history."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.models.civilization import Civilization
from app.models.world import TickSnapshot, WorldState, WorldSummary


class Database:
    """Stores persistent world state and immutable simulation history in SQLite."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS worlds (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    tick INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    years_per_tick INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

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
                    timestamp TEXT NOT NULL,
                    events_json TEXT NOT NULL,
                    UNIQUE(world_id, tick),
                    FOREIGN KEY (world_id) REFERENCES worlds(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_tick_history_world_tick
                    ON tick_history(world_id, tick DESC);
                """
            )

    def save_world(self, world: WorldState, snapshot: TickSnapshot | None = None) -> None:
        """Persist world metadata, all civilizations, and an optional tick snapshot atomically."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO worlds (id, name, seed, tick, year, years_per_tick, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    seed = excluded.seed,
                    tick = excluded.tick,
                    year = excluded.year,
                    years_per_tick = excluded.years_per_tick,
                    updated_at = excluded.updated_at
                """,
                (
                    world.id,
                    world.name,
                    world.seed,
                    world.tick,
                    world.year,
                    world.years_per_tick,
                    world.created_at.isoformat(),
                    world.updated_at.isoformat(),
                ),
            )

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

            if snapshot is not None:
                events_json = json.dumps(
                    [event.model_dump(mode="json") for event in snapshot.events]
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO tick_history (world_id, tick, year, timestamp, events_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot.world_id,
                        snapshot.tick,
                        snapshot.year,
                        snapshot.timestamp.isoformat(),
                        events_json,
                    ),
                )

    def list_worlds(self) -> list[WorldSummary]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    w.id,
                    w.name,
                    w.seed,
                    w.tick,
                    w.year,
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
                tick=row["tick"],
                year=row["year"],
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
        return WorldState(
            id=row["id"],
            name=row["name"],
            seed=row["seed"],
            tick=row["tick"],
            year=row["year"],
            years_per_tick=row["years_per_tick"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            civilizations=civilizations,
        )

    def delete_world(self, world_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM worlds WHERE id = ?", (world_id,))
            return cursor.rowcount > 0

    def get_history(self, world_id: str, limit: int = 50) -> list[TickSnapshot]:
        safe_limit = max(1, min(limit, 500))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT world_id, tick, year, timestamp, events_json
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
                timestamp=datetime.fromisoformat(row["timestamp"]),
                events=json.loads(row["events_json"]),
            )
            for row in rows
        ]
