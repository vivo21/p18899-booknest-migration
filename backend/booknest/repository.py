"""查询层：所有读取都用 SQLAlchemy Core 的 select() 显式连接并一次加载关联列。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.engine import Connection, Engine

from .models import Book, Loan, Member
from .timeutil import utc_today

FINE_PER_DAY_CENTS = 50
LOAN_DAYS = 14
LOAN_STATUSES = {"all", "active", "overdue", "returned"}


@dataclass(frozen=True)
class LoanSnapshot:
    id: int
    code: str
    book_id: int
    book_title: str
    member_id: int
    member_name: str
    borrowed_on: date
    due_on: date
    returned_on: Optional[date]
    version: int

    def view(self, as_of: date) -> dict[str, Any]:
        effective_end = self.returned_on if self.returned_on is not None else as_of
        overdue_days = max(0, (effective_end - self.due_on).days)
        overdue = self.returned_on is None and overdue_days > 0
        if self.returned_on is not None:
            status = "returned"
        elif overdue:
            status = "overdue"
        else:
            status = "active"
        return {
            "id": self.id,
            "code": self.code,
            "book_id": self.book_id,
            "book_title": self.book_title,
            "member_id": self.member_id,
            "member_name": self.member_name,
            "borrowed_on": self.borrowed_on.isoformat(),
            "due_on": self.due_on.isoformat(),
            "returned_on": self.returned_on.isoformat() if self.returned_on else None,
            "status": status,
            "overdue": overdue,
            "overdue_days": overdue_days,
            "fine_cents": overdue_days * FINE_PER_DAY_CENTS,
            "version": self.version,
        }


LOAN_COLUMNS = (
    Loan.id,
    Loan.code,
    Loan.book_id,
    Book.title,
    Loan.member_id,
    Member.name,
    Loan.borrowed_on,
    Loan.due_on,
    Loan.returned_on,
    Loan.version,
)


def escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_clause(q: str):
    if not q:
        return None
    pattern = "%" + escape_like(q) + "%"
    return or_(
        Loan.code.ilike(pattern, escape="\\"),
        Book.title.ilike(pattern, escape="\\"),
        Member.name.ilike(pattern, escape="\\"),
    )


def _status_clauses(status: str, as_of: date) -> list:
    if status == "active":
        return [Loan.returned_on.is_(None), Loan.due_on >= as_of]
    if status == "overdue":
        return [Loan.returned_on.is_(None), Loan.due_on < as_of]
    if status == "returned":
        return [Loan.returned_on.is_not(None)]
    return []


def _joined(stmt):
    return stmt.join(Book, Loan.book_id == Book.id).join(
        Member, Loan.member_id == Member.id
    )


def _snapshot(row) -> LoanSnapshot:
    return LoanSnapshot(*row)


def fetch_loan_snapshot(
    connection: Connection, loan_id: int
) -> Optional[LoanSnapshot]:
    row = connection.execute(
        _joined(select(*LOAN_COLUMNS)).where(Loan.id == loan_id)
    ).first()
    return _snapshot(row) if row is not None else None


def list_loans(
    engine: Engine,
    *,
    q: str,
    status: str,
    as_of: date,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    clauses = []
    search = _search_clause(q)
    if search is not None:
        clauses.append(search)

    with engine.connect() as connection:
        summary_rows = connection.execute(
            _joined(select(Loan.due_on, Loan.returned_on)).where(*clauses)
        ).all()
        active = 0
        overdue = 0
        returned = 0
        fine_cents_open = 0
        for due_on, returned_on in summary_rows:
            if returned_on is not None:
                returned += 1
            elif due_on < as_of:
                overdue += 1
                fine_cents_open += (as_of - due_on).days * FINE_PER_DAY_CENTS
            else:
                active += 1
        summary = {
            "total": len(summary_rows),
            "active": active,
            "overdue": overdue,
            "returned": returned,
            "fine_cents_open": fine_cents_open,
        }

        status_clauses = _status_clauses(status, as_of)
        all_clauses = [*clauses, *status_clauses]
        total = (
            connection.scalar(
                _joined(select(func.count(Loan.id))).where(*all_clauses)
            )
            or 0
        )
        total_pages = math.ceil(total / page_size) if total else 0
        rows = connection.execute(
            _joined(select(*LOAN_COLUMNS))
            .where(*all_clauses)
            .order_by(Loan.due_on.asc(), Loan.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        extra = []
        for row in rows:
            title = connection.scalar(select(Book.title).where(Book.id == row.book_id))
            name = connection.scalar(
                select(Member.name).where(Member.id == row.member_id)
            )
            extra.append((title, name))

    return {
        "items": [
            _snapshot(
                (
                    row.id,
                    row.code,
                    row.book_id,
                    extra[index][0],
                    row.member_id,
                    extra[index][1],
                    row.borrowed_on,
                    row.due_on,
                    row.returned_on,
                    row.version,
                )
            ).view(as_of)
            for index, row in enumerate(rows)
        ],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "as_of": as_of.isoformat(),
        "summary": summary,
    }


def list_books(engine: Engine) -> dict[str, Any]:
    with engine.connect() as connection:
        books = connection.execute(
            select(
                Book.id,
                Book.title,
                Book.author,
                Book.isbn,
                Book.copies_total,
                Book.replacement_cents,
            ).order_by(Book.id.asc())
        ).all()
        unreturned = dict(
            connection.execute(
                select(Loan.book_id, func.count(Loan.id))
                .where(Loan.returned_on.is_(None))
                .group_by(Loan.book_id)
            ).all()
        )
    items = [
        {
            "id": book.id,
            "title": book.title,
            "author": book.author,
            "isbn": book.isbn,
            "copies_total": book.copies_total,
            "copies_available": book.copies_total - int(unreturned.get(book.id, 0)),
            "replacement_cents": book.replacement_cents,
        }
        for book in books
    ]
    return {"items": items, "total": len(items)}


def list_members(engine: Engine) -> dict[str, Any]:
    with engine.connect() as connection:
        members = connection.execute(
            select(Member.id, Member.name, Member.email, Member.max_loans).order_by(
                Member.id.asc()
            )
        ).all()
        unreturned = dict(
            connection.execute(
                select(Loan.member_id, func.count(Loan.id))
                .where(Loan.returned_on.is_(None))
                .group_by(Loan.member_id)
            ).all()
        )
    items = [
        {
            "id": member.id,
            "name": member.name,
            "email": member.email,
            "max_loans": member.max_loans,
            "active_loans": int(unreturned.get(member.id, 0)),
        }
        for member in members
    ]
    return {"items": items, "total": len(items)}


def default_as_of() -> date:
    return utc_today()
