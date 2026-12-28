"""Integration tests for FastAPI REST endpoints."""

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
