from __future__ import annotations

import copy
import sqlite3

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from support import (
    base_snapshot,
    book_dict,
    create_candidate_app,
    database_url,
    loan_dict,
    logical_dump,
    make_db,
    member_dict,
    migrate_report,
    run_migrate,
    worktree_path,
    write_snapshot,
)


def test_schema_tables_columns_constraints_and_foreign_keys(tmp_path):
    db_path, url = make_db(tmp_path, base_snapshot())
    assert url.endswith("verify.db")
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"books", "members", "loans"} <= tables

        book_columns = {
            row["name"]: row for row in connection.execute("PRAGMA table_info(books)")
        }
        member_columns = {
            row["name"]: row for row in connection.execute("PRAGMA table_info(members)")
        }
        loan_columns = {
            row["name"]: row for row in connection.execute("PRAGMA table_info(loans)")
        }
        assert {"id", "title", "author", "isbn", "copies_total", "replacement_cents"} <= set(book_columns)
        assert {"id", "name", "email", "max_loans"} <= set(member_columns)
        assert {
            "id",
            "code",
            "book_id",
            "member_id",
            "borrowed_on",
            "due_on",
            "returned_on",
            "version",
        } <= set(loan_columns)

        for column in ("title", "author", "isbn", "copies_total", "replacement_cents"):
            assert book_columns[column]["notnull"] == 1, column
        for column in ("name", "max_loans"):
            assert member_columns[column]["notnull"] == 1, column
        for column in ("code", "book_id", "member_id", "borrowed_on", "due_on", "version"):
            assert loan_columns[column]["notnull"] == 1, column
        assert loan_columns["returned_on"]["notnull"] == 0

        def unique_column_sets(table: str) -> set[tuple[str, ...]]:
            result: set[tuple[str, ...]] = set()
            for index in connection.execute(f"PRAGMA index_list({table})"):
                if not index["unique"]:
                    continue
                columns = tuple(
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA index_info('{}')".format(index["name"])
                    )
                )
                result.add(columns)
            return result

        assert ("isbn",) in unique_column_sets("books")
        assert ("code",) in unique_column_sets("loans")

        foreign_keys = list(connection.execute("PRAGMA foreign_key_list(loans)"))
        pairs = {(row["from"], row["table"], row["to"]) for row in foreign_keys}
        assert ("book_id", "books", "id") in pairs
        assert ("member_id", "members", "id") in pairs
    finally:
        connection.close()


def test_engine_is_sqlalchemy_and_enforces_foreign_keys(tmp_path):
    _, url = make_db(tmp_path, base_snapshot())
    app = create_candidate_app(url, seed=False)
    assert isinstance(app.state.engine, Engine)
    with app.state.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        with pytest.raises(IntegrityError):
            connection.execute(
                text(
                    "INSERT INTO loans (code, book_id, member_id, borrowed_on, due_on, version) "
                    "VALUES ('L-BAD-FK', 999999, 1, '2026-06-01', '2026-06-15', 1)"
                )
            )
            connection.commit()
        connection.rollback()


def test_migration_normalizes_text_money_and_dates(tmp_path):
    snapshot = {
        "books": [
            {
                "id": 7,
                "title": "  验收 图书 七  ",
                "author": " 验收作者七 ",
                "isbn": " 978-7-9000-0007-3 ",
                "copies_total": "4",
                "replacement_cents": "$58.00",
            },
            {
                "id": 8,
                "title": "验收图书八",
                "author": "验收作者八",
                "isbn": "978-7-9000-0008-0",
                "copies_total": 1,
                "replacement_cents": "4,200",
            },
            {
                "id": 9,
                "title": "验收图书九",
                "author": "验收作者九",
                "isbn": "978-7-9000-0009-7",
                "copies_total": 2,
                "replacement_cents": "5800",
            },
            {
                "id": 10,
                "title": "验收图书十",
                "author": "验收作者十",
                "isbn": "978-7-9000-0010-3",
                "copies_total": 2,
                "replacement_cents": "¥12.34",
            },
        ],
        "members": [
            {
                "id": 5,
                "name": " 验收读者五 ",
                "email": "   ",
                "max_loans": "2",
            },
            {
                "id": 6,
                "name": "验收读者六",
                "email": " reader6@example.test ",
                "max_loans": 3,
            },
        ],
        "loans": [
            {
                "id": 11,
                "code": " L-9001 ",
                "book_id": 7,
                "member_id": 5,
                "borrowed_on": "2026/06/01",
                "due_on": "2026-06-15",
                "returned_on": "",
            },
            {
                "id": 12,
                "code": " L-9002 ",
                "book_id": 8,
                "member_id": 6,
                "borrowed_on": "2026/06/02",
                "due_on": "2026-06-16",
                "returned_on": "2026/06/12",
            },
            {
                "id": 13,
                "code": " L-9003 ",
                "book_id": 9,
                "member_id": 5,
                "borrowed_on": "2026-06-03",
                "due_on": "2026-06-17",
                "returned_on": None,
            },
        ],
    }
    _, url = make_db(tmp_path, snapshot)
    app = create_candidate_app(url, seed=False)
    with ClientScope(app) as client:
        books = {item["id"]: item for item in client.get("/api/books").json()["items"]}
        assert books[7]["title"] == "验收 图书 七"
        assert books[7]["author"] == "验收作者七"
        assert books[7]["isbn"] == "978-7-9000-0007-3"
        assert books[7]["copies_total"] == 4
        assert books[7]["replacement_cents"] == 5800
        assert books[8]["replacement_cents"] == 4200
        assert books[9]["replacement_cents"] == 5800
        assert books[10]["replacement_cents"] == 1234

        members = {item["id"]: item for item in client.get("/api/members").json()["items"]}
        assert members[5]["name"] == "验收读者五"
        assert members[5]["email"] is None
        assert members[5]["max_loans"] == 2
        assert members[6]["email"] == "reader6@example.test"
        assert members[6]["max_loans"] == 3

        loans = {
            item["id"]: item
            for item in client.get(
                "/api/loans", params={"as_of": "2026-06-20", "page_size": 50}
            ).json()["items"]
        }
        assert loans[11]["code"] == "L-9001"
        assert loans[11]["borrowed_on"] == "2026-06-01"
        assert loans[11]["due_on"] == "2026-06-15"
        assert loans[11]["returned_on"] is None
        assert loans[11]["version"] == 1
        assert loans[12]["returned_on"] == "2026-06-12"
        assert loans[13]["borrowed_on"] == "2026-06-03"


class ClientScope:
    def __init__(self, app):
        self.app = app

    def __enter__(self):
        from fastapi.testclient import TestClient

        self.client = TestClient(self.app)
        return self.client

    def __exit__(self, exc_type, exc, tb):
        self.client.close()


def test_migration_skips_orphan_loans_and_reports(tmp_path):
    snapshot = {
        "books": [book_dict(1, title="孤儿测试图书", copies_total=2)],
        "members": [member_dict(1, name="孤儿测试读者", max_loans=3)],
        "loans": [
            loan_dict(
                1,
                code="L-9101",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-15",
            ),
            loan_dict(
                2,
                code="L-9102",
                book_id=99,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-15",
            ),
            loan_dict(
                3,
                code="L-9103",
                book_id=1,
                member_id=99,
                borrowed_on="2026-06-01",
                due_on="2026-06-15",
            ),
        ],
    }
    db_path = tmp_path / "orphan.db"
    target = database_url(db_path)
    source = write_snapshot(tmp_path / "orphan.snapshot.json", snapshot)
    report, _ = migrate_report(source, target)

    assert report["books"] == {"processed": 1, "inserted": 1, "updated": 0}
    assert report["members"] == {"processed": 1, "inserted": 1, "updated": 0}
    assert report["loans"] == {
        "processed": 3,
        "inserted": 1,
        "updated": 0,
        "skipped_orphan": 2,
    }
    app = create_candidate_app(target, seed=False)
    with ClientScope(app) as client:
        payload = client.get(
            "/api/loans", params={"as_of": "2026-06-15", "page_size": 50}
        ).json()
        assert [item["id"] for item in payload["items"]] == [1]
        assert payload["total"] == 1


def test_migration_is_idempotent_and_preserves_ids(tmp_path):
    snapshot = base_snapshot()
    db_path = tmp_path / "idempotent.db"
    target = database_url(db_path)
    source = write_snapshot(tmp_path / "idempotent.snapshot.json", snapshot)

    first_report, _ = migrate_report(source, target)
    dump_first = logical_dump(db_path)
    assert first_report["books"]["inserted"] == 4
    assert first_report["members"]["inserted"] == 3
    assert first_report["loans"]["inserted"] == 6
    assert first_report["loans"]["skipped_orphan"] == 0

    second_report, _ = migrate_report(source, target)
    dump_second = logical_dump(db_path)
    assert dump_second == dump_first
    assert second_report["books"] == {"processed": 4, "inserted": 0, "updated": 4}
    assert second_report["members"] == {"processed": 3, "inserted": 0, "updated": 3}
    assert second_report["loans"] == {
        "processed": 6,
        "inserted": 0,
        "updated": 6,
        "skipped_orphan": 0,
    }

    app = create_candidate_app(target, seed=False)
    with ClientScope(app) as client:
        books = client.get("/api/books").json()
        members = client.get("/api/members").json()
        loans = client.get(
            "/api/loans", params={"as_of": "2026-06-15", "page_size": 50}
        ).json()
        assert [item["id"] for item in books["items"]] == [1, 2, 3, 4]
        assert [item["id"] for item in members["items"]] == [1, 2, 3]
        assert [item["id"] for item in loans["items"]] == [5, 3, 1, 2, 4, 6]

        created = client.post(
            "/api/loans",
            json={
                "book_id": 2,
                "member_id": 2,
                "borrowed_on": "2026-06-18",
                "as_of": "2026-06-18",
            },
        )
        assert created.status_code == 201, created.text
        created_body = created.json()
        assert created_body["id"] == 7
        assert created_body["code"] == "L-1007"


def test_migration_malformed_source_is_atomic(tmp_path):
    db_path = tmp_path / "atomic.db"
    target = database_url(db_path)
    good = write_snapshot(tmp_path / "good.snapshot.json", base_snapshot())
    migrate_report(good, target)
    dump_before = logical_dump(db_path)

    bad_precision = copy.deepcopy(base_snapshot())
    bad_precision["books"][0]["replacement_cents"] = "58.005"
    bad_precision_path = write_snapshot(tmp_path / "bad-precision.json", bad_precision)
    failed = run_migrate(bad_precision_path, target, expect_success=False)
    assert failed.returncode != 0
    assert logical_dump(db_path) == dump_before

    bad_date = copy.deepcopy(base_snapshot())
    bad_date["loans"][0]["borrowed_on"] = "2026.06.01"
    bad_date_path = write_snapshot(tmp_path / "bad-date.json", bad_date)
    failed_date = run_migrate(bad_date_path, target, expect_success=False)
    assert failed_date.returncode != 0
    assert logical_dump(db_path) == dump_before

    duplicate_isbn = copy.deepcopy(base_snapshot())
    duplicate_isbn["books"][1]["isbn"] = duplicate_isbn["books"][0]["isbn"]
    duplicate_isbn_path = write_snapshot(tmp_path / "duplicate-isbn.json", duplicate_isbn)
    failed_duplicate = run_migrate(duplicate_isbn_path, target, expect_success=False)
    assert failed_duplicate.returncode != 0
    assert logical_dump(db_path) == dump_before


def test_migration_money_formats_extended(tmp_path):
    snapshot = {
        "books": [
            book_dict(1, title="金额图书一", copies_total=1, replacement_cents="$5,800"),
            book_dict(2, title="金额图书二", copies_total=1, replacement_cents="¥1,234"),
            book_dict(3, title="金额图书三", copies_total=1, replacement_cents="58.1"),
            book_dict(4, title="金额图书四", copies_total=1, replacement_cents="58.00"),
        ],
        "members": [member_dict(1, name="金额读者", max_loans=3)],
        "loans": [],
    }
    _, url = make_db(tmp_path, snapshot)
    app = create_candidate_app(url, seed=False)
    with ClientScope(app) as client:
        books = {item["id"]: item for item in client.get("/api/books").json()["items"]}
        assert books[1]["replacement_cents"] == 5800
        assert books[2]["replacement_cents"] == 1234
        assert books[3]["replacement_cents"] == 5810
        assert books[4]["replacement_cents"] == 5800


def test_migration_second_run_overwrites_fields_and_continues_ids(tmp_path):
    first = {
        "books": [
            book_dict(1, title="覆盖前图书", copies_total=2, replacement_cents=5000),
            book_dict(2, title="借出图书", copies_total=2, replacement_cents=5000),
        ],
        "members": [member_dict(1, name="覆盖读者", max_loans=5)],
        "loans": [
            loan_dict(
                1,
                code="L-2001",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-07-01",
            ),
            loan_dict(
                10,
                code="L-2010",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-02",
                due_on="2026-07-02",
            ),
        ],
    }
    second = {
        "books": [
            book_dict(
                1,
                title="覆盖后图书",
                author="覆盖作者",
                copies_total=3,
                replacement_cents=6000,
            ),
            book_dict(2, title="借出图书", copies_total=2, replacement_cents=5000),
            book_dict(3, title="新增图书", copies_total=1, replacement_cents=5000),
        ],
        "members": [member_dict(1, name="覆盖后读者", max_loans=6)],
        "loans": [
            loan_dict(
                1,
                code="L-2001",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-07-05",
                version=2,
            ),
            loan_dict(
                10,
                code="L-2010",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-02",
                due_on="2026-07-10",
                version=2,
            ),
        ],
    }
    target = database_url(tmp_path / "overwrite.db")
    source_first = write_snapshot(tmp_path / "overwrite-1.json", first)
    source_second = write_snapshot(tmp_path / "overwrite-2.json", second)

    first_report, _ = migrate_report(source_first, target)
    assert first_report["books"] == {"processed": 2, "inserted": 2, "updated": 0}
    assert first_report["members"] == {"processed": 1, "inserted": 1, "updated": 0}
    assert first_report["loans"] == {
        "processed": 2,
        "inserted": 2,
        "updated": 0,
        "skipped_orphan": 0,
    }

    second_report, _ = migrate_report(source_second, target)
    assert second_report["books"] == {"processed": 3, "inserted": 1, "updated": 2}
    assert second_report["members"] == {"processed": 1, "inserted": 0, "updated": 1}
    assert second_report["loans"] == {
        "processed": 2,
        "inserted": 0,
        "updated": 2,
        "skipped_orphan": 0,
    }

    app = create_candidate_app(target, seed=False)
    with ClientScope(app) as client:
        books = {item["id"]: item for item in client.get("/api/books").json()["items"]}
        assert books[1]["title"] == "覆盖后图书"
        assert books[1]["author"] == "覆盖作者"
        assert books[1]["copies_total"] == 3
        assert books[1]["replacement_cents"] == 6000
        assert books[3]["title"] == "新增图书"

        members = {item["id"]: item for item in client.get("/api/members").json()["items"]}
        assert members[1]["name"] == "覆盖后读者"
        assert members[1]["max_loans"] == 6
        assert members[1]["active_loans"] == 2

        loan = client.get(
            "/api/loans", params={"as_of": "2026-06-15", "q": "L-2010", "page_size": 50}
        ).json()["items"][0]
        assert loan["version"] == 2
        assert loan["due_on"] == "2026-07-10"
        assert loan["book_title"] == "覆盖后图书"

        created = client.post(
            "/api/loans",
            json={
                "book_id": 2,
                "member_id": 1,
                "borrowed_on": "2026-06-15",
                "as_of": "2026-06-15",
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["id"] == 11
        assert created.json()["code"] == "L-1011"
