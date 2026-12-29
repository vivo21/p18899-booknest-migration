"""公开冒烟测试：冻结旧原型的 HTTP 契约与演示数据。

这些测试在迁移前与迁移后都应通过，用于保护既有字段、排序与基本流程。
"""

from __future__ import annotations

AS_OF = "2026-12-29"


def test_health_and_catalog_contract(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "storage" in health.json()

    books = client.get("/api/books")
    assert books.status_code == 200
    payload = books.json()
    assert payload["total"] == 10
    first = payload["items"][0]
    assert first == {
        "id": 1,
        "title": "长夜将尽",
        "author": "林砚",
        "isbn": "978-7-0001-0001-1",
        "copies_total": 2,
        "copies_available": 0,
        "replacement_cents": 5800,
    }

    members = client.get("/api/members")
    assert members.status_code == 200
    member_payload = members.json()
    assert member_payload["total"] == 6
    assert member_payload["items"][0]["name"] == "周岚"
    assert member_payload["items"][0]["active_loans"] == 2


def test_loans_list_contract_pagination_and_summary(client):
    response = client.get("/api/loans", params={"as_of": AS_OF, "page": 1, "page_size": 8})
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "items",
        "page",
        "page_size",
        "total",
        "total_pages",
        "as_of",
        "summary",
    }
    assert payload["as_of"] == AS_OF
    assert payload["total"] == 13
    assert payload["total_pages"] == 2
    assert len(payload["items"]) == 8
    assert payload["summary"] == {
        "total": 13,
        "active": 8,
        "overdue": 2,
        "returned": 3,
        "fine_cents_open": 850,
    }
    assert [item["due_on"] for item in payload["items"]] == sorted(
        item["due_on"] for item in payload["items"]
    )
    first = payload["items"][0]
    assert first["code"] == "L-1004"
    assert first["status"] == "returned"
    assert first["fine_cents"] == 200
    assert set(first) == {
        "id",
        "code",
        "book_id",
        "book_title",
        "member_id",
        "member_name",
        "borrowed_on",
        "due_on",
        "returned_on",
        "status",
        "overdue",
        "overdue_days",
        "fine_cents",
        "version",
    }

    second = client.get(
        "/api/loans", params={"as_of": AS_OF, "page": 2, "page_size": 8}
    )
    assert second.status_code == 200
    second_payload = second.json()
    assert second_payload["total_pages"] == 2
    assert len(second_payload["items"]) == 5
    first_ids = {item["id"] for item in payload["items"]}
    second_ids = {item["id"] for item in second_payload["items"]}
    assert first_ids.isdisjoint(second_ids)
    assert len(first_ids | second_ids) == 13


def test_loans_search_and_status_filter(client):
    search = client.get(
        "/api/loans", params={"as_of": AS_OF, "q": " 周岚 ", "page_size": 50}
    )
    assert search.status_code == 200
    assert {item["id"] for item in search.json()["items"]} == {1, 3}

    by_code = client.get("/api/loans", params={"as_of": AS_OF, "q": "L-1003"})
    assert by_code.status_code == 200
    assert by_code.json()["total"] == 1
    assert by_code.json()["items"][0]["id"] == 3

    overdue = client.get(
        "/api/loans",
        params={"as_of": AS_OF, "status": "overdue", "page_size": 50},
    )
    assert overdue.status_code == 200
    overdue_payload = overdue.json()
    assert [item["id"] for item in overdue_payload["items"]] == [1, 8]
    assert overdue_payload["summary"]["total"] == 13
    assert overdue_payload["summary"]["active"] == 8
    assert overdue_payload["summary"]["overdue"] == 2
    assert overdue_payload["summary"]["returned"] == 3
    assert overdue_payload["summary"]["fine_cents_open"] == 850


def test_checkout_happy_path(client):
    response = client.post(
        "/api/loans",
        json={
            "book_id": 2,
            "member_id": 3,
            "borrowed_on": "2026-12-29",
            "as_of": "2026-12-29",
        },
    )
    assert response.status_code == 201, response.text
    loan = response.json()
    assert loan["id"] == 14
    assert loan["code"] == "L-1014"
    assert loan["borrowed_on"] == "2026-12-29"
    assert loan["due_on"] == "2027-01-12"
    assert loan["returned_on"] is None
    assert loan["status"] == "active"
    assert loan["version"] == 1
    assert loan["overdue"] is False
    assert loan["overdue_days"] == 0
    assert loan["fine_cents"] == 0

    books = client.get("/api/books").json()["items"]
    book_two = next(item for item in books if item["id"] == 2)
    assert book_two["copies_available"] == 0
    members = client.get("/api/members").json()["items"]
    member_three = next(item for item in members if item["id"] == 3)
    assert member_three["active_loans"] == 3


def test_checkout_error_codes(client):
    missing_book = client.post("/api/loans", json={"book_id": 9999, "member_id": 3})
    assert missing_book.status_code == 404
    assert missing_book.json()["detail"] == "book_not_found"

    missing_member = client.post("/api/loans", json={"book_id": 2, "member_id": 9999})
    assert missing_member.status_code == 404
    assert missing_member.json()["detail"] == "member_not_found"

    unavailable = client.post("/api/loans", json={"book_id": 1, "member_id": 3})
    assert unavailable.status_code == 409
    assert unavailable.json()["detail"] == "copy_unavailable"
    assert client.get("/api/loans", params={"as_of": AS_OF}).json()["total"] == 13


def test_renew_happy_path(client):
    response = client.post(
        "/api/loans/3/renew", json={"version": 1, "as_of": "2026-12-29"}
    )
    assert response.status_code == 200, response.text
    loan = response.json()
    assert loan["due_on"] == "2027-01-17"
    assert loan["version"] == 2


def test_return_happy_path_and_already_returned(client):
    response = client.post(
        "/api/loans/3/return",
        json={
            "version": 1,
            "returned_on": "2026-12-29",
            "as_of": "2026-12-29",
        },
    )
    assert response.status_code == 200, response.text
    loan = response.json()
    assert loan["returned_on"] == "2026-12-29"
    assert loan["status"] == "returned"
    assert loan["version"] == 2
    assert loan["fine_cents"] == 0

    again = client.post("/api/loans/3/return", json={"version": 2})
    assert again.status_code == 409
    assert again.json()["detail"] == "already_returned"

    renew_again = client.post("/api/loans/3/renew", json={"version": 2})
    assert renew_again.status_code == 409
    assert renew_again.json()["detail"] == "already_returned"


def test_not_found_and_validation_errors(client):
    missing = client.post("/api/loans/9999/renew", json={"version": 1})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "not_found"

    assert client.get("/api/loans", params={"status": "bogus"}).status_code == 422
    assert client.get("/api/loans", params={"page": 0}).status_code == 422
    assert client.get("/api/loans", params={"page_size": 51}).status_code == 422
    assert client.get("/api/loans", params={"as_of": "bad-date"}).status_code == 422
    assert client.get("/api/loans", params={"q": "书" * 81}).status_code == 422
    assert client.post("/api/loans", json={}).status_code == 422
