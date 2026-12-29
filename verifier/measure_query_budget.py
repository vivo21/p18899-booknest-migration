#!/usr/bin/env python3
"""实测某个工作区 GET /api/loans 的 SQL 语句数。"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def snapshot():
    from support import book_dict, loan_dict, member_dict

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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    worktree = Path(args.worktree).resolve()
    os.environ["BOOKNEST_WORKTREE"] = str(worktree)

    from fastapi.testclient import TestClient
    from sqlalchemy import event

    from support import create_candidate_app, make_db

    scratch = Path(tempfile.mkdtemp(prefix="booknest-budget-"))
    _db_path, url = make_db(scratch, snapshot(), "budget.db")
    app = create_candidate_app(url, seed=False)
    statements: list[str] = []

    def counter(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(app.state.engine, "before_cursor_execute", counter)
    try:
        with TestClient(app) as client:
            statements.clear()
            response = client.get(
                "/api/loans", params={"as_of": "2026-06-15", "page_size": 50}
            )
            count = len(statements)
            payload = response.json()
    finally:
        event.remove(app.state.engine, "before_cursor_execute", counter)

    commit = subprocess.run(
        ["git", "-C", str(worktree), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    print(
        json.dumps(
            {
                "label": args.label,
                "worktree_commit": commit,
                "status": response.status_code,
                "statements": count,
                "budget": 6,
                "within_budget": count <= 6,
                "total": payload.get("total"),
                "summary": payload.get("summary"),
                "first_statements": [s.split("\n")[0][:100] for s in statements[:5]],
            },
            ensure_ascii=False,
        )
    )
    return 0 if count <= 6 else 1


if __name__ == "__main__":
    raise SystemExit(main())
