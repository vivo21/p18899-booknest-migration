"""BookNest 旧原型：单个模块承载路由与业务，数据保存在 JSON 文件。"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import resolve_static_dir, resolve_store_path
from .errors import ApiError
from .legacy_store import LegacyStore
from .schemas import LoanCreate, LoanRenew, LoanReturn

LOAN_STATUSES = {"all", "active", "overdue", "returned"}
FINE_PER_DAY_CENTS = 50
LOAN_DAYS = 14


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _parse_date(value: Optional[str]) -> date:
    if value is None or value == "":
        return _today()
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ApiError(422, "invalid_date") from exc


def _is_returned(loan: dict[str, Any]) -> bool:
    return loan.get("returned_on") not in (None, "")


def _build_loan_view(
    data: dict[str, list[dict[str, Any]]],
    loan: dict[str, Any],
    as_of: date,
) -> dict[str, Any]:
    book = LegacyStore.find(data["books"], int(loan["book_id"]))
    member = LegacyStore.find(data["members"], int(loan["member_id"]))
    returned_on = loan.get("returned_on") or None
    due_on = date.fromisoformat(str(loan["due_on"]))
    borrowed_on = date.fromisoformat(str(loan["borrowed_on"]))
    effective_end = date.fromisoformat(str(returned_on)) if returned_on else as_of
    overdue_days = max(0, (effective_end - due_on).days)
    overdue = returned_on is None and overdue_days > 0
    if returned_on is not None:
        status = "returned"
    elif overdue:
        status = "overdue"
    else:
        status = "active"
    return {
        "id": int(loan["id"]),
        "code": str(loan["code"]),
        "book_id": int(loan["book_id"]),
        "book_title": str(book["title"]) if book else "",
        "member_id": int(loan["member_id"]),
        "member_name": str(member["name"]) if member else "",
        "borrowed_on": borrowed_on.isoformat(),
        "due_on": due_on.isoformat(),
        "returned_on": str(returned_on) if returned_on else None,
        "status": status,
        "overdue": overdue,
        "overdue_days": overdue_days,
        "fine_cents": overdue_days * FINE_PER_DAY_CENTS,
        "version": int(loan.get("version", 1)),
    }


def _copy_summary(views: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(views),
        "active": sum(1 for view in views if view["status"] == "active"),
        "overdue": sum(1 for view in views if view["status"] == "overdue"),
        "returned": sum(1 for view in views if view["status"] == "returned"),
        "fine_cents_open": sum(
            view["fine_cents"] for view in views if view["status"] == "overdue"
        ),
    }


def create_app(
    database_url: str | None = None,
    *,
    seed: bool | None = None,
    static_dir: str | None = None,
) -> FastAPI:
    store = LegacyStore(resolve_store_path(database_url))

    if seed is True:
        store.reseed()
    elif seed is None:
        store.seed_if_empty()

    app = FastAPI(title="BookNest 图书借阅台")
    app.state.engine = None
    app.state.store = store

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        body: dict[str, Any] = {"detail": exc.detail}
        if exc.current is not None:
            body["current"] = exc.current
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "storage": "json"}

    @app.get("/api/books")
    def list_books() -> dict[str, Any]:
        data = store.load()
        items: list[dict[str, Any]] = []
        for book in sorted(data["books"], key=lambda row: int(row["id"])):
            active = sum(
                1
                for loan in data["loans"]
                if int(loan["book_id"]) == int(book["id"]) and not _is_returned(loan)
            )
            items.append(
                {
                    "id": int(book["id"]),
                    "title": book["title"],
                    "author": book["author"],
                    "isbn": book["isbn"],
                    "copies_total": int(book["copies_total"]),
                    "copies_available": int(book["copies_total"]) - active,
                    "replacement_cents": int(book["replacement_cents"]),
                }
            )
        return {"items": items, "total": len(items)}

    @app.get("/api/members")
    def list_members() -> dict[str, Any]:
        data = store.load()
        items: list[dict[str, Any]] = []
        for member in sorted(data["members"], key=lambda row: int(row["id"])):
            active = sum(
                1
                for loan in data["loans"]
                if int(loan["member_id"]) == int(member["id"])
                and not _is_returned(loan)
            )
            items.append(
                {
                    "id": int(member["id"]),
                    "name": member["name"],
                    "email": member.get("email") or None,
                    "max_loans": int(member["max_loans"]),
                    "active_loans": active,
                }
            )
        return {"items": items, "total": len(items)}

    @app.get("/api/loans")
    def list_loans(
        q: str = "",
        status: str = "all",
        as_of: Optional[str] = None,
        page: int = 1,
        page_size: int = 8,
    ) -> dict[str, Any]:
        query = q.strip()
        if len(query) > 80:
            raise ApiError(422, "query_too_long")
        if status not in LOAN_STATUSES:
            raise ApiError(422, "invalid_status")
        if page < 1:
            raise ApiError(422, "invalid_page")
        if page_size < 1 or page_size > 50:
            raise ApiError(422, "invalid_page_size")
        as_of_date = _parse_date(as_of)

        data = store.load()
        views = [_build_loan_view(data, loan, as_of_date) for loan in data["loans"]]
        if query:
            needle = query.casefold()
            views = [
                view
                for view in views
                if needle in view["code"].casefold()
                or needle in view["book_title"].casefold()
                or needle in view["member_name"].casefold()
            ]
        summary = _copy_summary(views)
        if status != "all":
            views = [view for view in views if view["status"] == status]
        views.sort(key=lambda view: (view["due_on"], view["id"]))
        total = len(views)
        total_pages = math.ceil(total / page_size) if total else 0
        start = (page - 1) * page_size
        items = views[start : start + page_size]
        return {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "as_of": as_of_date.isoformat(),
            "summary": summary,
        }

    @app.post("/api/loans", status_code=201)
    def checkout(payload: LoanCreate) -> dict[str, Any]:
        data = store.load()
        book = LegacyStore.find(data["books"], payload.book_id)
        if book is None:
            raise ApiError(404, "book_not_found")
        member = LegacyStore.find(data["members"], payload.member_id)
        if member is None:
            raise ApiError(404, "member_not_found")
        active_copies = sum(
            1
            for loan in data["loans"]
            if int(loan["book_id"]) == payload.book_id and not _is_returned(loan)
        )
        if active_copies >= int(book["copies_total"]):
            raise ApiError(409, "copy_unavailable")
        as_of = payload.as_of or _today()
        borrowed_on = payload.borrowed_on or as_of
        new_id = LegacyStore.next_id(data["loans"])
        loan = {
            "id": new_id,
            "code": f"L-{1000 + new_id}",
            "book_id": payload.book_id,
            "member_id": payload.member_id,
            "borrowed_on": borrowed_on.isoformat(),
            "due_on": (borrowed_on + timedelta(days=LOAN_DAYS)).isoformat(),
            "returned_on": None,
            "version": 1,
        }
        data["loans"].append(loan)
        store.save(data)
        return _build_loan_view(data, loan, as_of)

    @app.post("/api/loans/{loan_id}/renew")
    def renew(loan_id: int, payload: LoanRenew) -> dict[str, Any]:
        data = store.load()
        loan = LegacyStore.find(data["loans"], loan_id)
        if loan is None:
            raise ApiError(404, "not_found")
        if _is_returned(loan):
            raise ApiError(409, "already_returned")
        as_of = payload.as_of or _today()
        loan["due_on"] = (
            date.fromisoformat(str(loan["due_on"])) + timedelta(days=LOAN_DAYS)
        ).isoformat()
        loan["version"] = int(loan.get("version", 1)) + 1
        store.save(data)
        return _build_loan_view(data, loan, as_of)

    @app.post("/api/loans/{loan_id}/return")
    def give_back(loan_id: int, payload: LoanReturn) -> dict[str, Any]:
        data = store.load()
        loan = LegacyStore.find(data["loans"], loan_id)
        if loan is None:
            raise ApiError(404, "not_found")
        if _is_returned(loan):
            raise ApiError(409, "already_returned")
        as_of = payload.as_of or _today()
        returned_on = payload.returned_on or as_of
        if returned_on < date.fromisoformat(str(loan["borrowed_on"])):
            raise ApiError(422, "invalid_return_date")
        loan["returned_on"] = returned_on.isoformat()
        loan["version"] = int(loan.get("version", 1)) + 1
        store.save(data)
        return _build_loan_view(data, loan, as_of)

    static = resolve_static_dir(static_dir)
    index_file = static / "index.html"
    if index_file.is_file():
        assets = static / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = static / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(index_file)

    return app
