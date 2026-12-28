"""Integration tests for FastAPI REST endpoints (Milestone 1 + Milestone 2)."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(db_path=tmp_path / "api_test.db")
    return TestClient(create_app(settings))


def test_health_and_world_lifecycle(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        create_res = client.post(
            "/api/v1/worlds",
            json={
                "name": "Genesis",
                "seed": 42,
                "years_per_tick": 10,
                "initial_civilizations": ["Aurelia", "Solari"],
            },
        )
        assert create_res.status_code == 201
        world = create_res.json()
        world_id = world["id"]
        assert len(world["civilizations"]) == 2

        spawn_res = client.post(
            f"/api/v1/worlds/{world_id}/civilizations",
            json={"name": "Lyra", "initial_population": 800},
        )
        assert spawn_res.status_code == 201
        assert spawn_res.json()["name"] == "Lyra"

        step_res = client.post(f"/api/v1/worlds/{world_id}/step", json={"ticks": 4})
        assert step_res.status_code == 200
        stepped = step_res.json()
        assert stepped["world"]["tick"] == 4
        assert stepped["world"]["year"] == 40
        assert len(stepped["snapshots"]) == 4

        history_res = client.get(f"/api/v1/worlds/{world_id}/history?limit=10")
        assert history_res.status_code == 200
        assert len(history_res.json()) == 4

        list_res = client.get("/api/v1/worlds")
        assert list_res.status_code == 200
        assert list_res.json()[0]["civilization_count"] == 3

        missing_res = client.get("/api/v1/worlds/nonexistent")
        assert missing_res.status_code == 404

        del_res = client.delete(f"/api/v1/worlds/{world_id}")
        assert del_res.status_code == 204


def test_world_engine_api_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        gen_res = client.post(
            "/api/v1/worlds/generate",
            json={
                "name": "Gaia-IV",
                "seed": 1337,
                "width": 32,
                "height": 20,
                "years_per_tick": 1,
                "civilization_count": 4,
                "initial_population": 100,
            },
        )
        assert gen_res.status_code == 201
        world = gen_res.json()
        world_id = world["id"]
        assert world["width"] == 32
        assert world["height"] == 20
        assert len(world["civilizations"]) == 4

        coords = set()
        for civ in world["civilizations"]:
            assert civ["population"]["total"] == 100
            assert civ["resources"]["food"] > 0
            assert civ["resources"]["water"] > 0
            assert civ["settlement_name"]
            assert civ["spawn_x"] is not None
            assert civ["spawn_y"] is not None
            coords.add((civ["spawn_x"], civ["spawn_y"]))
        assert len(coords) == 4

        map_res = client.get(f"/api/v1/worlds/{world_id}/map")
        assert map_res.status_code == 200
        world_map = map_res.json()
        assert len(world_map["tiles"]) == 32 * 20
        assert world_map["continent_count"] >= 1

        tiles_res = client.get(f"/api/v1/worlds/{world_id}/tiles?terrain=ocean")
        assert tiles_res.status_code == 200
        assert all(t["terrain"] == "ocean" for t in tiles_res.json())

        clock_res = client.post(
            f"/api/v1/worlds/{world_id}/clock",
            json={"paused": False, "speed_ticks_per_sec": 2.5},
        )
        assert clock_res.status_code == 200
        assert clock_res.json()["paused"] is False
        assert clock_res.json()["speed_ticks_per_sec"] == 2.5

        step_res = client.post(f"/api/v1/worlds/{world_id}/step", json={"ticks": 6})
        assert step_res.status_code == 200
        assert step_res.json()["world"]["tick"] == 6
        assert step_res.json()["world"]["clock"]["season"] == "Autumn"

        env_res = client.get(f"/api/v1/worlds/{world_id}/environment")
        assert env_res.status_code == 200
        env_data = env_res.json()
        assert env_data["clock"]["tick"] == 6
        assert "climate_distribution" in env_data["environment"]

        reset_res = client.post(f"/api/v1/worlds/{world_id}/reset")
        assert reset_res.status_code == 200
        reset_world = reset_res.json()
        assert reset_world["tick"] == 0
        assert reset_world["year"] == 0
        assert reset_world["clock"]["season"] == "Spring"
        assert len(reset_world["civilizations"]) == 4
        reset_coords = {(c["spawn_x"], c["spawn_y"]) for c in reset_world["civilizations"]}
        assert reset_coords == coords
