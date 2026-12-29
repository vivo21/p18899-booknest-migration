"""业务写入层：BEGIN IMMEDIATE 串行化写事务，版本检查与写入在同一事务内完成。"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from typing import Iterator, Optional

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Connection, Engine

from .errors import ApiError
from .models import Book, Loan, Member
from .repository import LOAN_DAYS, LoanSnapshot, fetch_loan_snapshot
from .timeutil import utc_today


@contextmanager
def write_transaction(engine: Engine) -> Iterator[Connection]:
    connection = engine.connect()
    try:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def checkout(
    engine: Engine,
    *,
    book_id: int,
    member_id: int,
    borrowed_on: Optional[date] = None,
    as_of: Optional[date] = None,
) -> dict:
    as_of_date = as_of or utc_today()
    effective_borrowed = borrowed_on or as_of_date
    with write_transaction(engine) as connection:
        book = connection.execute(
            select(Book.id, Book.title, Book.copies_total).where(Book.id == book_id)
        ).first()
        if book is None:
            raise ApiError(404, "book_not_found")
        member = connection.execute(
            select(Member.id, Member.name, Member.max_loans).where(
                Member.id == member_id
            )
        ).first()
        if member is None:
            raise ApiError(404, "member_not_found")

        unreturned = (
            connection.scalar(
                select(func.count(Loan.id)).where(
                    Loan.book_id == book_id, Loan.returned_on.is_(None)
                )
            )
            or 0
        )
        if unreturned >= book.copies_total:
            raise ApiError(409, "copy_unavailable")

        overdue = (
            connection.scalar(
                select(func.count(Loan.id)).where(
                    Loan.member_id == member_id,
                    Loan.returned_on.is_(None),
                    Loan.due_on < effective_borrowed,
                )
            )
            or 0
        )
        if overdue:
            raise ApiError(409, "member_has_overdue")

        active_loans = (
            connection.scalar(
                select(func.count(Loan.id)).where(
                    Loan.member_id == member_id, Loan.returned_on.is_(None)
                )
            )
            or 0
        )
        if active_loans >= member.max_loans:
            raise ApiError(409, "loan_limit_reached")

        next_id = (connection.scalar(select(func.max(Loan.id))) or 0) + 1
        due_on = effective_borrowed + timedelta(days=LOAN_DAYS)
        code = f"L-{1000 + next_id}"
        connection.execute(
            insert(Loan).values(
                id=next_id,
                code=code,
                book_id=book_id,
                member_id=member_id,
                borrowed_on=effective_borrowed,
                due_on=due_on,
                returned_on=None,
                version=1,
            )
        )
        snapshot = LoanSnapshot(
            id=next_id,
            code=code,
            book_id=book_id,
            book_title=book.title,
            member_id=member_id,
            member_name=member.name,
            borrowed_on=effective_borrowed,
            due_on=due_on,
            returned_on=None,
            version=1,
        )
        return snapshot.view(as_of_date)


def renew(
    engine: Engine,
    *,
    loan_id: int,
    version: int,
    as_of: Optional[date] = None,
) -> dict:
    as_of_date = as_of or utc_today()
    with write_transaction(engine) as connection:
        snapshot = fetch_loan_snapshot(connection, loan_id)
        if snapshot is None:
            raise ApiError(404, "not_found")
        if snapshot.version != version:
            raise ApiError(
                409, "version_conflict", current=snapshot.view(as_of_date)
            )
        if snapshot.returned_on is not None:
            raise ApiError(409, "already_returned")
        if snapshot.due_on < as_of_date:
            raise ApiError(409, "overdue_cannot_renew")
        new_due = snapshot.due_on + timedelta(days=LOAN_DAYS)
        result = connection.execute(
            update(Loan)
            .where(Loan.id == loan_id, Loan.version == version)
            .values(due_on=new_due, version=version + 1)
        )
        if result.rowcount != 1:
            current = fetch_loan_snapshot(connection, loan_id)
            raise ApiError(
                409,
                "version_conflict",
                current=current.view(as_of_date) if current else None,
            )
        return replace(snapshot, due_on=new_due, version=version + 1).view(
            as_of_date
        )


def return_loan(
    engine: Engine,
    *,
    loan_id: int,
    version: int,
    returned_on: Optional[date] = None,
    as_of: Optional[date] = None,
) -> dict:
    as_of_date = as_of or utc_today()
    with write_transaction(engine) as connection:
        snapshot = fetch_loan_snapshot(connection, loan_id)
        if snapshot is None:
            raise ApiError(404, "not_found")
        if snapshot.version != version:
            raise ApiError(
                409, "version_conflict", current=snapshot.view(as_of_date)
            )
        if snapshot.returned_on is not None:
            raise ApiError(409, "already_returned")
        effective_return = returned_on or as_of_date
        if effective_return < snapshot.borrowed_on:
            raise ApiError(422, "invalid_return_date")
        result = connection.execute(
            update(Loan)
            .where(Loan.id == loan_id, Loan.version == version)
            .values(returned_on=effective_return, version=version + 1)
        )
        if result.rowcount != 1:
            current = fetch_loan_snapshot(connection, loan_id)
            raise ApiError(
                409,
                "version_conflict",
                current=current.view(as_of_date) if current else None,
            )
        return replace(
            snapshot, returned_on=effective_return, version=version + 1
        ).view(as_of_date)
