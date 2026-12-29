from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from support import (
    LiveServer,
    book_dict,
    create_candidate_app,
    loan_dict,
    make_db,
    member_dict,
    rules_snapshot,
    utc_today,
    worktree_path,
)

AS_OF = "2026-06-10"


def _create_loan(client):
    response = client.post(
        "/api/loans",
        json={
            "book_id": 1,
            "member_id": 1,
            "borrowed_on": "2026-06-01",
            "as_of": "2026-06-01",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_renew_stale_version_returns_conflict_and_current(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        loan = _create_loan(client)
        assert loan["id"] == 1
        response = client.post(
            "/api/loans/1/renew", json={"version": 2, "as_of": AS_OF}
        )
        assert response.status_code == 409
        body = response.json()
        assert body["detail"] == "version_conflict"
        current = body["current"]
        assert current["id"] == 1
        assert current["code"] == "L-1001"
        assert current["version"] == 1
        assert current["due_on"] == "2026-06-15"
        assert current["status"] == "active"

        after = client.get(
            "/api/loans", params={"as_of": AS_OF, "q": "L-1001"}
        ).json()["items"][0]
        assert after["version"] == 1
        assert after["due_on"] == "2026-06-15"


def test_return_stale_version_returns_conflict_and_current(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        _create_loan(client)
        response = client.post(
            "/api/loans/1/return",
            json={
                "version": 7,
                "returned_on": AS_OF,
                "as_of": AS_OF,
            },
        )
        assert response.status_code == 409
        body = response.json()
        assert body["detail"] == "version_conflict"
        assert body["current"]["version"] == 1
        assert body["current"]["returned_on"] is None
        after = client.get(
            "/api/loans", params={"as_of": AS_OF, "q": "L-1001"}
        ).json()["items"][0]
        assert after["returned_on"] is None
        assert after["version"] == 1


def test_successful_mutations_increment_version_once_per_operation(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        _create_loan(client)
        first = client.post(
            "/api/loans/1/renew", json={"version": 1, "as_of": AS_OF}
        )
        assert first.status_code == 200, first.text
        assert first.json()["version"] == 2
        assert first.json()["due_on"] == "2026-06-29"

        second = client.post(
            "/api/loans/1/renew", json={"version": 2, "as_of": "2026-06-20"}
        )
        assert second.status_code == 200, second.text
        assert second.json()["version"] == 3
        assert second.json()["due_on"] == "2026-07-13"

        returned = client.post(
            "/api/loans/1/return",
            json={"version": 3, "returned_on": "2026-07-20", "as_of": "2026-07-20"},
        )
        assert returned.status_code == 200, returned.text
        body = returned.json()
        assert body["version"] == 4
        assert body["returned_on"] == "2026-07-20"
        assert body["overdue_days"] == 7
        assert body["fine_cents"] == 350

        final = client.get(
            "/api/loans", params={"as_of": "2026-08-30", "q": "L-1001"}
        ).json()["items"][0]
        assert final["version"] == 4
        assert final["returned_on"] == "2026-07-20"


def test_version_conflict_precedes_state_and_date_errors(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        _create_loan(client)
        returned = client.post(
            "/api/loans/1/return",
            json={"version": 1, "returned_on": AS_OF, "as_of": AS_OF},
        )
        assert returned.status_code == 200, returned.text
        assert returned.json()["version"] == 2

        stale_return = client.post(
            "/api/loans/1/return",
            json={
                "version": 1,
                "returned_on": "2026-05-01",
                "as_of": AS_OF,
            },
        )
        assert stale_return.status_code == 409
        assert stale_return.json()["detail"] == "version_conflict"
        assert stale_return.json()["current"]["version"] == 2

        stale_renew = client.post(
            "/api/loans/1/renew", json={"version": 1, "as_of": "2026-06-30"}
        )
        assert stale_renew.status_code == 409
        assert stale_renew.json()["detail"] == "version_conflict"
        assert stale_renew.json()["current"]["version"] == 2

        unchanged = client.get(
            "/api/loans", params={"as_of": "2026-07-30", "q": "L-1001"}
        ).json()["items"][0]
        assert unchanged["version"] == 2
        assert unchanged["returned_on"] == AS_OF


def test_concurrent_checkout_never_oversells(tmp_path):
    today = utc_today()
    snapshot = {
        "books": [
            book_dict(1, title="并发图书甲", copies_total=1),
            book_dict(2, title="并发图书乙", copies_total=1),
            book_dict(3, title="并发图书丙", copies_total=1),
        ],
        "members": [member_dict(1, name="并发读者", max_loans=99)],
        "loans": [],
    }
    _, url = make_db(tmp_path, snapshot, "concurrent-checkout.db")
    workers = 8
    failures: list[str] = []

    with LiveServer(worktree_path(), url, seed=False) as server:
        for round_index, book_id in enumerate((1, 2, 3)):
            barrier = threading.Barrier(workers)

            def worker(book_id: int = book_id, barrier: threading.Barrier = barrier):
                barrier.wait(timeout=30)
                import httpx

                with httpx.Client(base_url=server.base_url, timeout=60) as client:
                    response = client.post(
                        "/api/loans",
                        json={
                            "book_id": book_id,
                            "member_id": 1,
                            "borrowed_on": today.isoformat(),
                            "as_of": today.isoformat(),
                        },
                    )
                try:
                    payload = response.json()
                except Exception:
                    payload = {}
                return response.status_code, payload.get("detail")

            with ThreadPoolExecutor(max_workers=workers) as executor:
                results = list(executor.map(lambda _index: worker(), range(workers)))

            success = [item for item in results if item[0] == 201]
            unavailable = [
                item
                for item in results
                if item[0] == 409 and item[1] == "copy_unavailable"
            ]
            if len(success) != 1 or len(unavailable) != workers - 1:
                failures.append(
                    "第 {} 轮（图书 {}）结果异常：{}".format(
                        round_index + 1, book_id, results
                    )
                )

        import httpx

        with httpx.Client(base_url=server.base_url, timeout=20) as client:
            books = client.get("/api/books").json()["items"]
            loans = client.get(
                "/api/loans",
                params={"as_of": today.isoformat(), "page_size": 50},
            ).json()
    assert not failures, "; ".join(failures)
    assert {item["id"]: item["copies_available"] for item in books} == {
        1: 0,
        2: 0,
        3: 0,
    }
    assert loans["total"] == 3
    assert all(item["status"] == "active" for item in loans["items"])


def test_concurrent_renew_same_version_only_one_wins(tmp_path):
    today = utc_today()
    snapshot = {
        "books": [book_dict(1, title="并发续借图书", copies_total=2)],
        "members": [member_dict(1, name="并发续借读者", max_loans=5)],
        "loans": [
            loan_dict(
                1,
                code="L-4001",
                book_id=1,
                member_id=1,
                borrowed_on=(today - timedelta(days=4)).isoformat(),
                due_on=(today + timedelta(days=10)).isoformat(),
            )
        ],
    }
    _, url = make_db(tmp_path, snapshot, "concurrent-renew.db")
    workers = 6
    barrier = threading.Barrier(workers)

    with LiveServer(worktree_path(), url, seed=False) as server:
        def worker():
            barrier.wait(timeout=30)
            import httpx

            with httpx.Client(base_url=server.base_url, timeout=60) as client:
                response = client.post(
                    "/api/loans/1/renew",
                    json={"version": 1, "as_of": today.isoformat()},
                )
            try:
                payload = response.json()
            except Exception:
                payload = {}
            return response.status_code, payload.get("detail")

        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(lambda _index: worker(), range(workers)))

        import httpx

        with httpx.Client(base_url=server.base_url, timeout=20) as client:
            payload = client.get(
                "/api/loans",
                params={"as_of": today.isoformat(), "q": "L-4001", "page_size": 50},
            ).json()
    success = [item for item in results if item[0] == 200]
    conflicts = [
        item for item in results if item[0] == 409 and item[1] == "version_conflict"
    ]
    assert len(success) == 1, results
    assert len(conflicts) == workers - 1, results
    final = payload["items"][0]
    assert final["version"] == 2
    assert final["due_on"] == (today + timedelta(days=24)).isoformat()
