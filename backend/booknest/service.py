"""替代实现的写入层：用带条件的 UPDATE 一次完成版本与状态守卫。"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, timedelta
from typing import Iterator, Optional

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Connection, Engine

from .errors import ApiError
from .models import Book, Loan, Member
from .repository import LOAN_COLUMNS, LoanSnapshot, _joined, _snapshot
from .timeutil import utc_today

LOAN_DAYS = 14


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


def _current(connection: Connection, loan_id: int) -> Optional[LoanSnapshot]:
    row = connection.execute(
        _joined(select(*LOAN_COLUMNS)).where(Loan.id == loan_id)
    ).first()
    return _snapshot(row) if row is not None else None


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

        unreturned = select(func.count(Loan.id)).where(
            Loan.book_id == book_id, Loan.returned_on.is_(None)
        )
        overdue = select(func.count(Loan.id)).where(
            Loan.member_id == member_id,
            Loan.returned_on.is_(None),
            Loan.due_on < effective_borrowed,
        )
        active = select(func.count(Loan.id)).where(
            Loan.member_id == member_id, Loan.returned_on.is_(None)
        )
        stats = connection.execute(
            select(
                unreturned.scalar_subquery().label("unreturned"),
                overdue.scalar_subquery().label("overdue"),
                active.scalar_subquery().label("active"),
            )
        ).one()
        if stats.unreturned >= book.copies_total:
            raise ApiError(409, "copy_unavailable")
        if stats.overdue:
            raise ApiError(409, "member_has_overdue")
        if stats.active >= member.max_loans:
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
        result = connection.execute(
            update(Loan)
            .where(
                Loan.id == loan_id,
                Loan.version == version,
                Loan.returned_on.is_(None),
                Loan.due_on >= as_of_date,
            )
            .values(
                due_on=func.date(Loan.due_on, "+{} days".format(LOAN_DAYS)),
                version=Loan.version + 1,
            )
        )
        if result.rowcount == 0:
            current = _current(connection, loan_id)
            if current is None:
                raise ApiError(404, "not_found")
            if current.version != version:
                raise ApiError(
                    409, "version_conflict", current=current.view(as_of_date)
                )
            if current.returned_on is not None:
                raise ApiError(409, "already_returned")
            raise ApiError(409, "overdue_cannot_renew")
        current = _current(connection, loan_id)
        assert current is not None
        return current.view(as_of_date)


def return_loan(
    engine: Engine,
    *,
    loan_id: int,
    version: int,
    returned_on: Optional[date] = None,
    as_of: Optional[date] = None,
) -> dict:
    as_of_date = as_of or utc_today()
    effective_return = returned_on or as_of_date
    with write_transaction(engine) as connection:
        result = connection.execute(
            update(Loan)
            .where(
                Loan.id == loan_id,
                Loan.version == version,
                Loan.returned_on.is_(None),
                Loan.borrowed_on <= effective_return,
            )
            .values(returned_on=effective_return, version=Loan.version + 1)
        )
        if result.rowcount == 0:
            current = _current(connection, loan_id)
            if current is None:
                raise ApiError(404, "not_found")
            if current.version != version:
                raise ApiError(
                    409, "version_conflict", current=current.view(as_of_date)
                )
            if current.returned_on is not None:
                raise ApiError(409, "already_returned")
            raise ApiError(422, "invalid_return_date")
        current = _current(connection, loan_id)
        assert current is not None
        return current.view(as_of_date)
