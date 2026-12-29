"""BookNest 迁移后的 FastAPI 应用：路由只做参数校验与调用分层。"""

from __future__ import annotations

import os
from datetime import date
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import repository, service
from .config import resolve_database_url, resolve_static_dir
from .database import Base, make_engine, make_sessionmaker
from .errors import ApiError
from .migrate import is_empty, seed_database
from .repository import LOAN_STATUSES
from .schemas import LoanCreate, LoanRenew, LoanReturn
from .timeutil import utc_today


def _seed_if_needed(engine, seed: Optional[bool]) -> None:
    if seed is True:
        seed_database(engine, wipe=True)
        return
    if seed is False:
        return
    env_flag = os.environ.get("BOOKNEST_SEED")
    if env_flag == "1":
        seed_database(engine, wipe=True)
    elif env_flag == "0":
        return
    elif is_empty(engine):
        seed_database(engine, wipe=False)


def create_app(
    database_url: str | None = None,
    *,
    seed: bool | None = None,
    static_dir: str | None = None,
) -> FastAPI:
    engine = make_engine(resolve_database_url(database_url))
    Base.metadata.create_all(engine)
    _seed_if_needed(engine, seed)

    app = FastAPI(title="BookNest 图书借阅台")
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        body: dict[str, Any] = {"detail": exc.detail}
        if exc.current is not None:
            body["current"] = exc.current
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "storage": "sqlite"}

    @app.get("/api/books")
    def list_books() -> dict[str, Any]:
        return repository.list_books(engine)

    @app.get("/api/members")
    def list_members() -> dict[str, Any]:
        return repository.list_members(engine)

    @app.get("/api/loans")
    def list_loans(
        q: str = "",
        status: str = "all",
        as_of: Optional[date] = None,
        page: int = Query(1, ge=1),
        page_size: int = Query(8, ge=1, le=50),
    ) -> dict[str, Any]:
        query = q.strip()
        if len(query) > 80:
            raise ApiError(422, "query_too_long")
        if status not in LOAN_STATUSES:
            raise ApiError(422, "invalid_status")
        return repository.list_loans(
            engine,
            q=query,
            status=status,
            as_of=as_of or utc_today(),
            page=page,
            page_size=page_size,
        )

    @app.post("/api/loans", status_code=201)
    def checkout(payload: LoanCreate) -> dict[str, Any]:
        return service.checkout(
            engine,
            book_id=payload.book_id,
            member_id=payload.member_id,
            borrowed_on=payload.borrowed_on,
            as_of=payload.as_of,
        )

    @app.post("/api/loans/{loan_id}/renew")
    def renew(loan_id: int, payload: LoanRenew) -> dict[str, Any]:
        return service.renew(
            engine,
            loan_id=loan_id,
            version=payload.version,
            as_of=payload.as_of,
        )

    @app.post("/api/loans/{loan_id}/return")
    def give_back(loan_id: int, payload: LoanReturn) -> dict[str, Any]:
        return service.return_loan(
            engine,
            loan_id=loan_id,
            version=payload.version,
            returned_on=payload.returned_on,
            as_of=payload.as_of,
        )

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
