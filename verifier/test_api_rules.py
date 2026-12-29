from __future__ import annotations

from support import (
    book_dict,
    create_candidate_app,
    loan_dict,
    make_db,
    member_dict,
    rules_snapshot,
)

AS_OF = "2026-06-10"


def _loan_payload(**overrides):
    payload = {
        "book_id": 1,
        "member_id": 1,
        "borrowed_on": "2026-06-01",
        "as_of": "2026-06-01",
    }
    payload.update(overrides)
    return payload


def test_checkout_creates_loan_defaults(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/loans",
            json={
                "book_id": 1,
                "member_id": 1,
                "borrowed_on": AS_OF,
                "as_of": AS_OF,
            },
        )
        assert response.status_code == 201, response.text
        assert response.json() == {
            "id": 1,
            "code": "L-1001",
            "book_id": 1,
            "book_title": "规则图书甲",
            "member_id": 1,
            "member_name": "规则读者甲",
            "borrowed_on": AS_OF,
            "due_on": "2026-06-24",
            "returned_on": None,
            "status": "active",
            "overdue": False,
            "overdue_days": 0,
            "fine_cents": 0,
            "version": 1,
        }
        books = {item["id"]: item for item in client.get("/api/books").json()["items"]}
        assert books[1]["copies_available"] == 0
        members = {
            item["id"]: item for item in client.get("/api/members").json()["items"]
        }
        assert members[1]["active_loans"] == 1

        second = client.post(
            "/api/loans",
            json={"book_id": 2, "member_id": 1, "as_of": AS_OF},
        )
        assert second.status_code == 201, second.text
        assert second.json()["id"] == 2
        assert second.json()["code"] == "L-1002"
        assert second.json()["borrowed_on"] == AS_OF
        assert second.json()["due_on"] == "2026-06-24"


def test_checkout_copy_unavailable(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        first = client.post("/api/loans", json=_loan_payload())
        assert first.status_code == 201, first.text
        second = client.post(
            "/api/loans",
            json=_loan_payload(member_id=3, borrowed_on=AS_OF, as_of=AS_OF),
        )
        assert second.status_code == 409
        assert second.json() == {"detail": "copy_unavailable"}
        assert client.get(
            "/api/loans", params={"as_of": AS_OF, "page_size": 50}
        ).json()["total"] == 1
        books = {item["id"]: item for item in client.get("/api/books").json()["items"]}
        assert books[1]["copies_available"] == 0


def test_checkout_member_loan_limit(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        first = client.post(
            "/api/loans",
            json=_loan_payload(member_id=2, borrowed_on=AS_OF, as_of=AS_OF),
        )
        assert first.status_code == 201, first.text
        second = client.post(
            "/api/loans",
            json=_loan_payload(book_id=2, member_id=2, borrowed_on=AS_OF, as_of=AS_OF),
        )
        assert second.status_code == 409
        assert second.json() == {"detail": "loan_limit_reached"}
        loans = client.get("/api/loans", params={"as_of": AS_OF, "page_size": 50}).json()
        assert loans["total"] == 1
        members = {
            item["id"]: item for item in client.get("/api/members").json()["items"]
        }
        assert members[2]["active_loans"] == 1


def test_checkout_blocked_by_overdue_member_with_boundary(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        first = client.post("/api/loans", json=_loan_payload())
        assert first.status_code == 201, first.text

        blocked = client.post(
            "/api/loans",
            json=_loan_payload(
                book_id=2,
                member_id=1,
                borrowed_on="2026-06-16",
                as_of="2026-06-16",
            ),
        )
        assert blocked.status_code == 409
        assert blocked.json() == {"detail": "member_has_overdue"}

        boundary = client.post(
            "/api/loans",
            json=_loan_payload(
                book_id=2,
                member_id=1,
                borrowed_on="2026-06-15",
                as_of="2026-06-15",
            ),
        )
        assert boundary.status_code == 201, boundary.text
        assert boundary.json()["id"] == 2


def test_renew_extends_from_due_date_and_increments_version(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        created = client.post("/api/loans", json=_loan_payload())
        assert created.status_code == 201
        assert created.json()["due_on"] == "2026-06-15"

        first = client.post(
            "/api/loans/1/renew", json={"version": 1, "as_of": "2026-06-14"}
        )
        assert first.status_code == 200, first.text
        assert first.json()["due_on"] == "2026-06-29"
        assert first.json()["version"] == 2

        second = client.post(
            "/api/loans/1/renew", json={"version": 2, "as_of": "2026-06-28"}
        )
        assert second.status_code == 200, second.text
        assert second.json()["due_on"] == "2026-07-13"
        assert second.json()["version"] == 3

        third = client.post(
            "/api/loans/1/renew", json={"version": 3, "as_of": "2026-06-15"}
        )
        assert third.status_code == 200, third.text
        assert third.json()["due_on"] == "2026-07-27"
        assert third.json()["version"] == 4


def test_renew_overdue_blocked_with_boundary(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        created = client.post("/api/loans", json=_loan_payload())
        assert created.status_code == 201

        blocked = client.post(
            "/api/loans/1/renew", json={"version": 1, "as_of": "2026-06-16"}
        )
        assert blocked.status_code == 409
        assert blocked.json() == {"detail": "overdue_cannot_renew"}
        unchanged = client.get(
            "/api/loans", params={"as_of": "2026-06-15", "q": "L-1001"}
        ).json()["items"][0]
        assert unchanged["due_on"] == "2026-06-15"
        assert unchanged["version"] == 1

        boundary = client.post(
            "/api/loans/1/renew", json={"version": 1, "as_of": "2026-06-15"}
        )
        assert boundary.status_code == 200, boundary.text
        assert boundary.json()["due_on"] == "2026-06-29"
        assert boundary.json()["version"] == 2


def test_return_sets_date_and_keeps_historical_fine(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        created = client.post("/api/loans", json=_loan_payload())
        assert created.status_code == 201

        returned = client.post(
            "/api/loans/1/return",
            json={
                "version": 1,
                "returned_on": "2026-06-20",
                "as_of": "2026-06-20",
            },
        )
        assert returned.status_code == 200, returned.text
        body = returned.json()
        assert body["returned_on"] == "2026-06-20"
        assert body["status"] == "returned"
        assert body["overdue"] is False
        assert body["overdue_days"] == 5
        assert body["fine_cents"] == 250
        assert body["version"] == 2

        later = client.get(
            "/api/loans",
            params={"as_of": "2026-07-30", "q": "L-1001", "page_size": 50},
        ).json()
        assert later["items"][0]["overdue_days"] == 5
        assert later["items"][0]["fine_cents"] == 250
        assert later["summary"]["returned"] == 1
        assert later["summary"]["fine_cents_open"] == 0


def test_return_errors_and_not_found(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        created = client.post("/api/loans", json=_loan_payload())
        assert created.status_code == 201

        invalid = client.post(
            "/api/loans/1/return",
            json={
                "version": 1,
                "returned_on": "2026-05-31",
                "as_of": "2026-06-10",
            },
        )
        assert invalid.status_code == 422
        assert invalid.json() == {"detail": "invalid_return_date"}
        unchanged = client.get(
            "/api/loans", params={"as_of": AS_OF, "q": "L-1001"}
        ).json()["items"][0]
        assert unchanged["returned_on"] is None
        assert unchanged["version"] == 1

        returned = client.post(
            "/api/loans/1/return",
            json={"version": 1, "returned_on": AS_OF, "as_of": AS_OF},
        )
        assert returned.status_code == 200, returned.text
        assert returned.json()["version"] == 2

        again = client.post("/api/loans/1/return", json={"version": 2, "as_of": AS_OF})
        assert again.status_code == 409
        assert again.json()["detail"] == "already_returned"

        renew_after = client.post(
            "/api/loans/1/renew", json={"version": 2, "as_of": "2026-06-09"}
        )
        assert renew_after.status_code == 409
        assert renew_after.json()["detail"] == "already_returned"

        missing_renew = client.post(
            "/api/loans/9999/renew", json={"version": 1, "as_of": AS_OF}
        )
        assert missing_renew.status_code == 404
        assert missing_renew.json()["detail"] == "not_found"

        missing_return = client.post(
            "/api/loans/9999/return", json={"version": 1, "as_of": AS_OF}
        )
        assert missing_return.status_code == 404
        assert missing_return.json()["detail"] == "not_found"

        missing_book = client.post(
            "/api/loans", json=_loan_payload(book_id=9999)
        )
        assert missing_book.status_code == 404
        assert missing_book.json()["detail"] == "book_not_found"

        missing_member = client.post(
            "/api/loans", json=_loan_payload(member_id=9999)
        )
        assert missing_member.status_code == 404
        assert missing_member.json()["detail"] == "member_not_found"


def test_failed_checkout_does_not_mutate_or_consume_ids(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        first = client.post(
            "/api/loans",
            json=_loan_payload(member_id=2, borrowed_on=AS_OF, as_of=AS_OF),
        )
        assert first.status_code == 201, first.text
        assert first.json()["id"] == 1

        failed = client.post(
            "/api/loans",
            json=_loan_payload(
                book_id=2, member_id=2, borrowed_on=AS_OF, as_of=AS_OF
            ),
        )
        assert failed.status_code == 409
        assert failed.json()["detail"] == "loan_limit_reached"

        next_ok = client.post(
            "/api/loans",
            json=_loan_payload(book_id=2, member_id=1, borrowed_on=AS_OF, as_of=AS_OF),
        )
        assert next_ok.status_code == 201, next_ok.text
        assert next_ok.json()["id"] == 2
        assert next_ok.json()["code"] == "L-1002"
        assert client.get(
            "/api/loans", params={"as_of": AS_OF, "page_size": 50}
        ).json()["total"] == 2


def test_checkout_validation_priority(tmp_path):
    from fastapi.testclient import TestClient

    snapshot = {
        "books": [
            book_dict(1, title="优先级图书甲", copies_total=1),
            book_dict(2, title="优先级图书乙", copies_total=2),
            book_dict(3, title="优先级图书丙", copies_total=1),
        ],
        "members": [
            member_dict(1, name="优先级读者甲", max_loans=1),
            member_dict(2, name="优先级读者乙", max_loans=5),
        ],
        "loans": [
            loan_dict(
                1,
                code="L-5001",
                book_id=1,
                member_id=2,
                borrowed_on="2026-06-01",
                due_on="2026-06-10",
            ),
            loan_dict(
                2,
                code="L-5002",
                book_id=2,
                member_id=1,
                borrowed_on="2026-05-01",
                due_on="2026-05-15",
            ),
        ],
    }
    _, url = make_db(tmp_path, snapshot)
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        schedule = {"borrowed_on": "2026-06-20", "as_of": "2026-06-20"}

        case = client.post(
            "/api/loans", json={"book_id": 9999, "member_id": 9999, **schedule}
        )
        assert case.status_code == 404
        assert case.json()["detail"] == "book_not_found"

        case = client.post(
            "/api/loans", json={"book_id": 3, "member_id": 9999, **schedule}
        )
        assert case.status_code == 404
        assert case.json()["detail"] == "member_not_found"

        case = client.post(
            "/api/loans", json={"book_id": 1, "member_id": 1, **schedule}
        )
        assert case.status_code == 409
        assert case.json()["detail"] == "copy_unavailable"

        case = client.post(
            "/api/loans", json={"book_id": 2, "member_id": 1, **schedule}
        )
        assert case.status_code == 409
        assert case.json()["detail"] == "member_has_overdue"

        assert client.get(
            "/api/loans", params={"as_of": "2026-06-20", "page_size": 50}
        ).json()["total"] == 2


def test_return_defaults_to_as_of_and_borrowed_on_boundary(tmp_path):
    from fastapi.testclient import TestClient

    _, url = make_db(tmp_path, rules_snapshot())
    app = create_candidate_app(url, seed=False)
    with TestClient(app) as client:
        first = client.post("/api/loans", json=_loan_payload())
        assert first.status_code == 201, first.text

        returned = client.post(
            "/api/loans/1/return", json={"version": 1, "as_of": "2026-06-16"}
        )
        assert returned.status_code == 200, returned.text
        body = returned.json()
        assert body["returned_on"] == "2026-06-16"
        assert body["overdue_days"] == 1
        assert body["fine_cents"] == 50
        assert body["version"] == 2

        second = client.post(
            "/api/loans",
            json=_loan_payload(
                book_id=2,
                member_id=1,
                borrowed_on="2026-06-10",
                as_of="2026-06-10",
            ),
        )
        assert second.status_code == 201, second.text
        assert second.json()["id"] == 2

        boundary = client.post(
            "/api/loans/2/return",
            json={
                "version": 1,
                "returned_on": "2026-06-10",
                "as_of": "2026-06-10",
            },
        )
        assert boundary.status_code == 200, boundary.text
        assert boundary.json()["returned_on"] == "2026-06-10"
        assert boundary.json()["overdue_days"] == 0
        assert boundary.json()["fine_cents"] == 0
        assert boundary.json()["version"] == 2
