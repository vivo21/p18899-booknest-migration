"""替代实现的查询层：ORM Session + joinedload，一次查询加载图书与读者。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, joinedload

from .database import make_sessionmaker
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


def _joined(stmt):
    return stmt.join(Book, Loan.book_id == Book.id).join(
        Member, Loan.member_id == Member.id
    )


def _snapshot(row) -> LoanSnapshot:
    return LoanSnapshot(*row)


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


def _base_select():
    return (
        select(Loan)
        .options(joinedload(Loan.book), joinedload(Loan.member))
        .join(Book, Loan.book_id == Book.id)
        .join(Member, Loan.member_id == Member.id)
    )


def loan_view(loan: Loan, as_of: date) -> dict[str, Any]:
    effective_end = loan.returned_on if loan.returned_on is not None else as_of
    overdue_days = max(0, (effective_end - loan.due_on).days)
    overdue = loan.returned_on is None and overdue_days > 0
    if loan.returned_on is not None:
        status = "returned"
    elif overdue:
        status = "overdue"
    else:
        status = "active"
    return {
        "id": loan.id,
        "code": loan.code,
        "book_id": loan.book_id,
        "book_title": loan.book.title if loan.book is not None else "",
        "member_id": loan.member_id,
        "member_name": loan.member.name if loan.member is not None else "",
        "borrowed_on": loan.borrowed_on.isoformat(),
        "due_on": loan.due_on.isoformat(),
        "returned_on": loan.returned_on.isoformat() if loan.returned_on else None,
        "status": status,
        "overdue": overdue,
        "overdue_days": overdue_days,
        "fine_cents": overdue_days * FINE_PER_DAY_CENTS,
        "version": loan.version,
    }


def list_loans(
    engine: Engine,
    *,
    q: str,
    status: str,
    as_of: date,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    session: Session = make_sessionmaker(engine)()
    try:
        summary_stmt = (
            select(Loan.due_on, Loan.returned_on)
            .join(Book, Loan.book_id == Book.id)
            .join(Member, Loan.member_id == Member.id)
        )
        search_clause = _search_clause(q)
        if search_clause is not None:
            summary_stmt = summary_stmt.where(search_clause)
        summary_rows = session.execute(summary_stmt).all()
        active = overdue = returned = fine_cents_open = 0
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

        clauses = []
        if search_clause is not None:
            clauses.append(search_clause)
        if status == "active":
            clauses.extend([Loan.returned_on.is_(None), Loan.due_on >= as_of])
        elif status == "overdue":
            clauses.extend([Loan.returned_on.is_(None), Loan.due_on < as_of])
        elif status == "returned":
            clauses.append(Loan.returned_on.is_not(None))

        count_stmt = (
            select(func.count(Loan.id))
            .join(Book, Loan.book_id == Book.id)
            .join(Member, Loan.member_id == Member.id)
            .where(*clauses)
        )
        total = session.scalar(count_stmt) or 0
        total_pages = math.ceil(total / page_size) if total else 0
        items_stmt = (
            _base_select()
            .where(*clauses)
            .order_by(Loan.due_on.asc(), Loan.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        loans = session.scalars(items_stmt).unique().all()
        items = [loan_view(loan, as_of) for loan in loans]
    finally:
        session.close()

    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "as_of": as_of.isoformat(),
        "summary": summary,
    }


def list_books(engine: Engine) -> dict[str, Any]:
    session: Session = make_sessionmaker(engine)()
    try:
        books = session.scalars(select(Book).order_by(Book.id.asc())).all()
        unreturned = dict(
            session.execute(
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
                "copies_available": book.copies_total
                - int(unreturned.get(book.id, 0)),
                "replacement_cents": book.replacement_cents,
            }
            for book in books
        ]
    finally:
        session.close()
    return {"items": items, "total": len(items)}


def list_members(engine: Engine) -> dict[str, Any]:
    session: Session = make_sessionmaker(engine)()
    try:
        members = session.scalars(select(Member).order_by(Member.id.asc())).all()
        unreturned = dict(
            session.execute(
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
    finally:
        session.close()
    return {"items": items, "total": len(items)}


def default_as_of() -> date:
    return utc_today()
