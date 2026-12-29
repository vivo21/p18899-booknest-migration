"""旧 JSON 快照到 SQLite 的幂等迁移命令。

用法：
    python -m booknest.migrate --source data/legacy_snapshot.json --database sqlite:///data/booknest.db
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.engine import Connection, Engine

from .database import Base, make_engine
from .demo_data import DEMO_SNAPSHOT
from .models import Book, Loan, Member
from .timeutil import (
    parse_source_date,
    parse_source_int,
    parse_source_money,
    parse_source_text,
    require_source_date,
)


def normalize_snapshot(raw: Any) -> dict[str, list[dict[str, Any]]]:
    if not isinstance(raw, dict):
        raise ValueError("源文件顶层必须是 JSON 对象")
    raw_books = raw.get("books") or []
    raw_members = raw.get("members") or []
    raw_loans = raw.get("loans") or []
    if not all(isinstance(value, list) for value in (raw_books, raw_members, raw_loans)):
        raise ValueError("books、members、loans 必须是数组")

    books: list[dict[str, Any]] = []
    for item in raw_books:
        if not isinstance(item, dict):
            raise ValueError("books 中的记录必须是对象")
        books.append(
            {
                "id": parse_source_int(item.get("id"), "books.id"),
                "title": parse_source_text(item.get("title"), "books.title"),
                "author": parse_source_text(item.get("author"), "books.author"),
                "isbn": parse_source_text(item.get("isbn"), "books.isbn"),
                "copies_total": parse_source_int(
                    item.get("copies_total"), "books.copies_total"
                ),
                "replacement_cents": parse_source_money(
                    item.get("replacement_cents"), "books.replacement_cents"
                ),
            }
        )

    members: list[dict[str, Any]] = []
    for item in raw_members:
        if not isinstance(item, dict):
            raise ValueError("members 中的记录必须是对象")
        email = parse_source_text(
            item.get("email"), "members.email", required=False
        )
        members.append(
            {
                "id": parse_source_int(item.get("id"), "members.id"),
                "name": parse_source_text(item.get("name"), "members.name"),
                "email": email or None,
                "max_loans": parse_source_int(
                    item.get("max_loans"), "members.max_loans"
                ),
            }
        )

    loans: list[dict[str, Any]] = []
    for item in raw_loans:
        if not isinstance(item, dict):
            raise ValueError("loans 中的记录必须是对象")
        raw_version = item.get("version", 1)
        version = parse_source_int(
            1 if raw_version is None else raw_version, "loans.version"
        )
        if version < 1:
            raise ValueError("loans.version 必须大于等于 1")
        loans.append(
            {
                "id": parse_source_int(item.get("id"), "loans.id"),
                "code": parse_source_text(item.get("code"), "loans.code"),
                "book_id": parse_source_int(item.get("book_id"), "loans.book_id"),
                "member_id": parse_source_int(
                    item.get("member_id"), "loans.member_id"
                ),
                "borrowed_on": require_source_date(
                    item.get("borrowed_on"), "loans.borrowed_on"
                ),
                "due_on": require_source_date(item.get("due_on"), "loans.due_on"),
                "returned_on": parse_source_date(
                    item.get("returned_on"), "loans.returned_on"
                ),
                "version": version,
            }
        )
    return {"books": books, "members": members, "loans": loans}


def _apply(connection: Connection, data: dict[str, list[dict[str, Any]]]) -> dict:
    report = {
        "books": {"processed": len(data["books"]), "inserted": 0, "updated": 0},
        "members": {
            "processed": len(data["members"]),
            "inserted": 0,
            "updated": 0,
        },
        "loans": {
            "processed": len(data["loans"]),
            "inserted": 0,
            "updated": 0,
            "skipped_orphan": 0,
        },
    }

    for book in data["books"]:
        exists = (
            connection.execute(select(Book.id).where(Book.id == book["id"])).first()
            is not None
        )
        values = {key: value for key, value in book.items() if key != "id"}
        if exists:
            connection.execute(
                update(Book).where(Book.id == book["id"]).values(**values)
            )
            report["books"]["updated"] += 1
        else:
            connection.execute(insert(Book).values(**book))
            report["books"]["inserted"] += 1

    for member in data["members"]:
        exists = (
            connection.execute(
                select(Member.id).where(Member.id == member["id"])
            ).first()
            is not None
        )
        values = {key: value for key, value in member.items() if key != "id"}
        if exists:
            connection.execute(
                update(Member).where(Member.id == member["id"]).values(**values)
            )
            report["members"]["updated"] += 1
        else:
            connection.execute(insert(Member).values(**member))
            report["members"]["inserted"] += 1

    book_ids = set(connection.scalars(select(Book.id)).all())
    member_ids = set(connection.scalars(select(Member.id)).all())
    for loan in data["loans"]:
        if loan["book_id"] not in book_ids or loan["member_id"] not in member_ids:
            report["loans"]["skipped_orphan"] += 1
            continue
        exists = (
            connection.execute(select(Loan.id).where(Loan.id == loan["id"])).first()
            is not None
        )
        values = {key: value for key, value in loan.items() if key != "id"}
        if exists:
            connection.execute(
                update(Loan).where(Loan.id == loan["id"]).values(**values)
            )
            report["loans"]["updated"] += 1
        else:
            connection.execute(insert(Loan).values(**loan))
            report["loans"]["inserted"] += 1

    return report


def import_snapshot(engine: Engine, raw: Any) -> dict:
    normalized = normalize_snapshot(raw)
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        return _apply(connection, normalized)


def seed_database(engine: Engine, *, wipe: bool) -> dict:
    Base.metadata.create_all(engine)
    normalized = normalize_snapshot(DEMO_SNAPSHOT)
    with engine.begin() as connection:
        if wipe:
            connection.execute(delete(Loan))
            connection.execute(delete(Member))
            connection.execute(delete(Book))
        return _apply(connection, normalized)


def is_empty(engine: Engine) -> bool:
    with engine.connect() as connection:
        for model in (Book, Member, Loan):
            if connection.scalar(select(func.count()).select_from(model)):
                return False
    return True


def migrate(source: Path, database_url: str) -> dict:
    raw = json.loads(Path(source).read_text(encoding="utf-8"))
    engine = make_engine(database_url)
    try:
        return import_snapshot(engine, raw)
    finally:
        engine.dispose()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="把 BookNest 旧 JSON 快照幂等迁移到 SQLite"
    )
    parser.add_argument("--source", required=True, help="旧 JSON 快照路径")
    parser.add_argument("--database", required=True, help="目标 SQLite URL")
    args = parser.parse_args(argv)
    try:
        report = migrate(Path(args.source), args.database)
    except Exception as exc:  # noqa: BLE001 - CLI 将失败写成非零退出码与说明
        print(f"迁移失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
