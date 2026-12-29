from __future__ import annotations

import httpx

from support import LiveServer, database_url, worktree_path


def test_uvicorn_factory_boots_health_and_empty_database(tmp_path):
    target = database_url(tmp_path / "startup-empty.db")
    with LiveServer(worktree_path(), target, seed=False) as server:
        health = httpx.get(f"{server.base_url}/api/health", timeout=10)
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "storage": "sqlite"}
        books = httpx.get(f"{server.base_url}/api/books", timeout=10).json()
        assert books == {"items": [], "total": 0}


def test_uvicorn_factory_seeds_demo_data(tmp_path):
    target = database_url(tmp_path / "startup-seeded.db")
    with LiveServer(worktree_path(), target, seed=True) as server:
        health = httpx.get(f"{server.base_url}/api/health", timeout=10).json()
        assert health["storage"] == "sqlite"
        books = httpx.get(f"{server.base_url}/api/books", timeout=10).json()
        assert books["total"] == 10
        assert books["items"][0]["title"] == "长夜将尽"
        loans = httpx.get(
            f"{server.base_url}/api/loans",
            params={"as_of": "2026-12-29", "page_size": 50},
            timeout=10,
        ).json()
        assert loans["total"] == 13
        assert loans["summary"] == {
            "total": 13,
            "active": 8,
            "overdue": 2,
            "returned": 3,
            "fine_cents_open": 850,
        }


def test_static_spa_is_served_and_api_404_kept_json(tmp_path):
    target = database_url(tmp_path / "startup-static.db")
    with LiveServer(
        worktree_path(), target, seed=True, require_static=True
    ) as server:
        index = httpx.get(f"{server.base_url}/", timeout=10)
        assert index.status_code == 200
        assert "text/html" in index.headers.get("content-type", "")
        assert "图书借阅台" in index.text

        deep = httpx.get(f"{server.base_url}/loans/12345", timeout=10)
        assert deep.status_code == 200
        assert "图书借阅台" in deep.text

        unknown_api = httpx.get(f"{server.base_url}/api/not-a-real-route", timeout=10)
        assert unknown_api.status_code == 404
        assert unknown_api.headers.get("content-type", "").startswith("application/json")


def test_health_reports_sqlite_through_factory(tmp_path):
    from support import create_candidate_app, make_db

    _, target = make_db(tmp_path, {"books": [], "members": [], "loans": []}, "health.db")
    app = create_candidate_app(target, seed=False)
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        assert client.get("/api/health").json() == {
            "status": "ok",
            "storage": "sqlite",
        }
