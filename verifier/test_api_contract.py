from __future__ import annotations

import math

from support import (
    BASE_AS_OF,
    base_snapshot,
    book_dict,
    create_candidate_app,
    loan_dict,
    make_db,
    member_dict,
)

LOAN_ITEM_KEYS = {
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


def test_books_and_members_contract(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, base_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        books = client.get("/api/books")
        assert books.status_code == 200
        books_payload = books.json()
        assert books_payload["total"] == 4
        assert [item["id"] for item in books_payload["items"]] == [1, 2, 3, 4]
        assert books_payload["items"][0] == {
            "id": 1,
            "title": "验收图书甲",
            "author": "验收作者",
            "isbn": "978-7-9000-0001-1",
            "copies_total": 2,
            "copies_available": 0,
            "replacement_cents": 5800,
        }
        available = {item["id"]: item["copies_available"] for item in books_payload["items"]}
        assert available == {1: 0, 2: 1, 3: 1, 4: 1}

        members = client.get("/api/members")
        assert members.status_code == 200
        members_payload = members.json()
        assert members_payload["total"] == 3
        assert [item["id"] for item in members_payload["items"]] == [1, 2, 3]
        assert members_payload["items"][0] == {
            "id": 1,
            "name": "验收读者甲",
            "email": "reader1@example.test",
            "max_loans": 3,
            "active_loans": 2,
        }
        assert [item["active_loans"] for item in members_payload["items"]] == [2, 1, 1]


def test_loans_item_shape_and_default_order(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, base_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        response = client.get(
            "/api/loans", params={"as_of": BASE_AS_OF, "page_size": 50}
        )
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
        assert payload["page"] == 1
        assert payload["page_size"] == 50
        assert payload["total"] == 6
        assert payload["total_pages"] == 1
        assert payload["as_of"] == BASE_AS_OF
        assert [item["id"] for item in payload["items"]] == [5, 3, 1, 2, 4, 6]
        for item in payload["items"]:
            assert set(item) == LOAN_ITEM_KEYS

        first = payload["items"][0]
        assert first == {
            "id": 5,
            "code": "L-2005",
            "book_id": 4,
            "book_title": "验收图书丁",
            "member_id": 2,
            "member_name": "验收读者乙",
            "borrowed_on": "2026-05-01",
            "due_on": "2026-05-15",
            "returned_on": "2026-05-14",
            "status": "returned",
            "overdue": False,
            "overdue_days": 0,
            "fine_cents": 0,
            "version": 1,
        }
        overdue = next(item for item in payload["items"] if item["id"] == 1)
        assert overdue["status"] == "overdue"
        assert overdue["overdue"] is True
        assert overdue["overdue_days"] == 5
        assert overdue["fine_cents"] == 250
        assert overdue["returned_on"] is None


def test_overdue_and_fine_are_driven_by_as_of(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, base_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        at_due = client.get(
            "/api/loans", params={"as_of": "2026-06-10", "page_size": 50}
        ).json()
        loan_one = next(item for item in at_due["items"] if item["id"] == 1)
        assert loan_one["status"] == "active"
        assert loan_one["overdue"] is False
        assert loan_one["overdue_days"] == 0
        assert loan_one["fine_cents"] == 0
        assert at_due["summary"] == {
            "total": 6,
            "active": 4,
            "overdue": 0,
            "returned": 2,
            "fine_cents_open": 0,
        }

        day_after = client.get(
            "/api/loans", params={"as_of": "2026-06-11", "page_size": 50}
        ).json()
        loan_one = next(item for item in day_after["items"] if item["id"] == 1)
        assert loan_one["status"] == "overdue"
        assert loan_one["overdue"] is True
        assert loan_one["overdue_days"] == 1
        assert loan_one["fine_cents"] == 50
        assert day_after["summary"] == {
            "total": 6,
            "active": 3,
            "overdue": 1,
            "returned": 2,
            "fine_cents_open": 50,
        }

        returned = client.get(
            "/api/loans",
            params={"as_of": "2026-07-30", "q": "L-2003", "page_size": 50},
        ).json()["items"][0]
        assert returned["status"] == "returned"
        assert returned["overdue"] is False
        assert returned["returned_on"] == "2026-06-08"
        assert returned["overdue_days"] == 5
        assert returned["fine_cents"] == 250

        early_return = client.get(
            "/api/loans",
            params={"as_of": "2026-07-30", "q": "L-2005", "page_size": 50},
        ).json()["items"][0]
        assert early_return["overdue_days"] == 0
        assert early_return["fine_cents"] == 0


def test_q_is_literal_case_insensitive_and_trimmed(tmp_path):
    from fastapi.testclient import TestClient

    snapshot = {
        "books": [
            book_dict(1, title="折扣 50% 指南", copies_total=2),
            book_dict(2, title="夜班_A 手册", copies_total=2),
            book_dict(3, title="路径 C\\D 笔记", copies_total=2),
            book_dict(4, title="Alpha 手册", copies_total=2),
        ],
        "members": [member_dict(1, name="检索读者", max_loans=9)],
        "loans": [
            loan_dict(
                1,
                code="L-4001",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-20",
            ),
            loan_dict(
                2,
                code="L-4002",
                book_id=2,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-21",
            ),
            loan_dict(
                3,
                code="L-4003",
                book_id=3,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-22",
            ),
            loan_dict(
                4,
                code="L-4004",
                book_id=4,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-23",
            ),
        ],
    }
    _, url = make_db(tmp_path, snapshot)
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        def ids_for(q: str) -> list[int]:
            response = client.get(
                "/api/loans",
                params={"as_of": BASE_AS_OF, "q": q, "page_size": 50},
            )
            assert response.status_code == 200, response.text
            return [item["id"] for item in response.json()["items"]]

        assert ids_for("50%") == [1]
        assert ids_for("%") == [1]
        assert ids_for("夜班_") == [2]
        assert ids_for("_") == [2]
        assert ids_for("C\\D") == [3]
        assert ids_for("\\") == [3]
        assert ids_for(" 50% ") == [1]
        assert ids_for("alpha") == [4]
        assert ids_for("ALPHA") == [4]
        assert ids_for("L-4002") == [2]
        assert ids_for("检索读者") == [1, 2, 3, 4]
        assert ids_for("不存在的书") == []
        empty = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "q": "不存在的书", "page_size": 50},
        ).json()
        assert empty["total"] == 0
        assert empty["total_pages"] == 0
        assert empty["items"] == []
        assert empty["summary"] == {
            "total": 0,
            "active": 0,
            "overdue": 0,
            "returned": 0,
            "fine_cents_open": 0,
        }


def test_status_filter_summary_scope_and_pagination(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, base_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        base_summary = {
            "total": 6,
            "active": 3,
            "overdue": 1,
            "returned": 2,
            "fine_cents_open": 250,
        }

        overdue = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "status": "overdue", "page_size": 50},
        ).json()
        assert [item["id"] for item in overdue["items"]] == [1]
        assert overdue["total"] == 1
        assert overdue["total_pages"] == 1
        assert overdue["summary"] == base_summary

        returned = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "status": "returned", "page_size": 50},
        ).json()
        assert [item["id"] for item in returned["items"]] == [5, 3]
        assert returned["total"] == 2
        assert returned["summary"] == base_summary

        active = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "status": "active", "page_size": 50},
        ).json()
        assert [item["id"] for item in active["items"]] == [2, 4, 6]
        assert active["total"] == 3
        assert active["summary"] == base_summary

        by_member = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "q": "验收读者甲", "page_size": 50},
        ).json()
        assert [item["id"] for item in by_member["items"]] == [3, 1, 6]
        assert by_member["total"] == 3
        assert by_member["summary"] == {
            "total": 3,
            "active": 1,
            "overdue": 1,
            "returned": 1,
            "fine_cents_open": 250,
        }

        by_member_overdue = client.get(
            "/api/loans",
            params={
                "as_of": BASE_AS_OF,
                "q": "验收读者甲",
                "status": "overdue",
                "page_size": 50,
            },
        ).json()
        assert [item["id"] for item in by_member_overdue["items"]] == [1]
        assert by_member_overdue["summary"] == by_member["summary"]

        pages: list[int] = []
        for page in (1, 2, 3):
            payload = client.get(
                "/api/loans",
                params={"as_of": BASE_AS_OF, "page": page, "page_size": 2},
            ).json()
            assert payload["total"] == 6
            assert payload["total_pages"] == math.ceil(6 / 2)
            pages.extend(item["id"] for item in payload["items"])
        assert pages == [5, 3, 1, 2, 4, 6]

        beyond = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "page": 4, "page_size": 2},
        ).json()
        assert beyond["items"] == []
        assert beyond["total"] == 6
        assert beyond["total_pages"] == 3
        assert beyond["summary"] == base_summary


def test_invalid_query_parameters_return_422(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, base_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        for params in (
            {"status": "bogus"},
            {"page": 0},
            {"page_size": 0},
            {"page_size": 51},
            {"as_of": "2026-13-01"},
            {"as_of": "not-a-date"},
            {"q": "书" * 81},
        ):
            response = client.get("/api/loans", params=params)
            assert response.status_code == 422, (params, response.status_code, response.text)


def test_q_boundary_80_and_81_and_whitespace(tmp_path):
    from fastapi.testclient import TestClient

    title_80 = "边" * 80
    snapshot = {
        "books": [book_dict(1, title=title_80, copies_total=2)],
        "members": [member_dict(1, name="边界读者", max_loans=3)],
        "loans": [
            loan_dict(
                1,
                code="L-6001",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-20",
            )
        ],
    }
    _, url = make_db(tmp_path, snapshot)
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        exactly = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "q": title_80, "page_size": 50},
        )
        assert exactly.status_code == 200, exactly.text
        assert exactly.json()["total"] == 1
        assert exactly.json()["items"][0]["id"] == 1

        too_long = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "q": title_80 + "界", "page_size": 50},
        )
        assert too_long.status_code == 422

        whitespace = client.get(
            "/api/loans",
            params={"as_of": BASE_AS_OF, "q": "   ", "page_size": 50},
        )
        assert whitespace.status_code == 200
        assert whitespace.json()["total"] == 1
