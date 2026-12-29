from __future__ import annotations

from sqlalchemy import event

from support import (
    book_dict,
    create_candidate_app,
    loan_dict,
    make_db,
    member_dict,
)


def _budget_snapshot():
    books = [
        book_dict(index, title="预算图书{:02d}".format(index), copies_total=5)
        for index in range(1, 13)
    ]
    members = [
        member_dict(index, name="预算读者{}".format(index), max_loans=20)
        for index in range(1, 9)
    ]
    loans = []
    for index in range(1, 61):
        loan = loan_dict(
            index,
            code="L-{:04d}".format(3000 + index),
            book_id=(index - 1) % 12 + 1,
            member_id=(index - 1) % 8 + 1,
            borrowed_on="2026-06-01",
            due_on="2026-06-10" if index % 4 == 1 else "2026-06-20",
        )
        if index % 5 == 0:
            loan["returned_on"] = "2026-06-12"
        loans.append(loan)
    return {"books": books, "members": members, "loans": loans}


def _expected_summary(loans):
    active = overdue = returned = 0
    fine_open = 0
    from datetime import date

    as_of = date(2026, 6, 15)
    for loan in loans:
        due_on = date.fromisoformat(loan["due_on"])
        if loan.get("returned_on"):
            returned += 1
        elif due_on < as_of:
            overdue += 1
            fine_open += (as_of - due_on).days * 50
        else:
            active += 1
    return {
        "total": len(loans),
        "active": active,
        "overdue": overdue,
        "returned": returned,
        "fine_cents_open": fine_open,
    }


def test_loans_query_budget_with_full_relations(tmp_path):
    from fastapi.testclient import TestClient

    snapshot = _budget_snapshot()
    expected_summary = _expected_summary(snapshot["loans"])
    assert expected_summary == {
        "total": 60,
        "active": 36,
        "overdue": 12,
        "returned": 12,
        "fine_cents_open": 3000,
    }
    _, url = make_db(tmp_path, snapshot, "budget.db")
    app = create_candidate_app(url, seed=False)
    statements: list[str] = []

    def before_cursor_execute(
        _conn, _cursor, statement, _parameters, _context, _executemany
    ):
        statements.append(statement)

    event.listen(app.state.engine, "before_cursor_execute", before_cursor_execute)
    try:
        with TestClient(app) as client:
            statements.clear()
            response = client.get(
                "/api/loans", params={"as_of": "2026-06-15", "page_size": 50}
            )
            first_count = len(statements)
            assert response.status_code == 200, response.text
            payload = response.json()
            assert first_count >= 1, "列表查询没有访问数据库"
            assert first_count <= 6, "GET /api/loans 执行了 {} 条 SQL：{}".format(
                first_count, statements
            )
            assert payload["total"] == 60
            assert payload["total_pages"] == 2
            assert payload["summary"] == expected_summary
            assert len(payload["items"]) == 50
            for item in payload["items"]:
                assert item["book_title"].startswith("预算图书")
                assert item["member_name"].startswith("预算读者")
                assert item["code"].startswith("L-")

            statements.clear()
            filtered = client.get(
                "/api/loans",
                params={
                    "as_of": "2026-06-15",
                    "page_size": 20,
                    "page": 2,
                    "status": "active",
                    "q": "预算图书",
                },
            )
            second_count = len(statements)
            assert filtered.status_code == 200, filtered.text
            assert second_count >= 1
            assert second_count <= 6, "筛选后 GET /api/loans 执行了 {} 条 SQL：{}".format(
                second_count, statements
            )
            filtered_payload = filtered.json()
            assert filtered_payload["total"] == 36
            assert filtered_payload["total_pages"] == 2
            assert len(filtered_payload["items"]) == 16
            assert all(item["status"] == "active" for item in filtered_payload["items"])
    finally:
        event.remove(app.state.engine, "before_cursor_execute", before_cursor_execute)
