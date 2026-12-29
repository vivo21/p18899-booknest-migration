"""独立验收测试的公共支撑代码。"""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import httpx

BASE_AS_OF = "2026-06-15"


def worktree_path() -> Path:
    configured = os.environ.get("BOOKNEST_WORKTREE")
    if configured:
        return Path(configured).resolve()
    return Path(__file__).resolve().parents[1].resolve()


def backend_dir() -> Path:
    return worktree_path() / "backend"


def ensure_backend_on_path() -> None:
    path = str(backend_dir())
    if path not in sys.path:
        sys.path.insert(0, path)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def find_edge() -> Optional[str]:
    configured = os.environ.get("BOOKNEST_EDGE_PATH")
    candidates = [
        configured,
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/usr/bin/microsoft-edge",
        "/usr/bin/google-chrome",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def database_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def write_snapshot(path: Path, snapshot: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def candidate_env() -> dict[str, str]:
    env = os.environ.copy()
    path_key = next((key for key in env if key.upper() == "PATH"), "PATH")
    env[path_key] = env.get(path_key, "")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(backend_dir()), env.get("PYTHONPATH", "")]
    )
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run_migrate(
    source: Path, target_url: str, *, expect_success: bool = True
) -> subprocess.CompletedProcess:
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "booknest.migrate",
            "--source",
            str(source),
            "--database",
            target_url,
        ],
        cwd=str(worktree_path()),
        env=candidate_env(),
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if expect_success and completed.returncode != 0:
        raise AssertionError(
            "迁移命令失败 rc={}\nstdout={}\nstderr={}".format(
                completed.returncode, completed.stdout, completed.stderr
            )
        )
    return completed


def migrate_report(
    source: Path, target_url: str
) -> tuple[dict[str, Any], subprocess.CompletedProcess]:
    completed = run_migrate(source, target_url)
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            "迁移命令的标准输出不是单个 JSON 对象：{!r}".format(completed.stdout)
        ) from exc
    assert isinstance(report, dict), "迁移报告必须是 JSON 对象"
    return report, completed


def make_db(
    tmp_path: Path, snapshot: dict[str, Any], name: str = "verify.db"
) -> tuple[Path, str]:
    db_path = tmp_path / name
    target = database_url(db_path)
    source = write_snapshot(tmp_path / (name + ".snapshot.json"), snapshot)
    run_migrate(source, target)
    return db_path, target


def create_candidate_app(
    target_url: str, *, seed: bool | None = False, static_dir: Any = None
):
    ensure_backend_on_path()
    from booknest.main import create_app

    return create_app(database_url=target_url, seed=seed, static_dir=static_dir)


def client_for(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


def detail_of(response: Any) -> str:
    try:
        payload = response.json()
    except Exception:
        return ""
    detail = payload.get("detail") if isinstance(payload, dict) else ""
    return detail if isinstance(detail, str) else ""


def sqlite_rows(db_path: Path, table: str) -> list[tuple]:
    connection = sqlite3.connect(str(db_path))
    try:
        return connection.execute(
            "SELECT * FROM {} ORDER BY id".format(table)
        ).fetchall()
    finally:
        connection.close()


def logical_dump(db_path: Path) -> dict[str, list[tuple]]:
    return {
        table: sqlite_rows(db_path, table)
        for table in ("books", "members", "loans")
    }


# ---------------------------------------------------------------------------
# 夹具数据
# ---------------------------------------------------------------------------


def book_dict(
    book_id: int,
    *,
    title: Optional[str] = None,
    author: str = "验收作者",
    isbn: Optional[str] = None,
    copies_total: int = 1,
    replacement_cents: int = 5000,
    **extra: Any,
) -> dict[str, Any]:
    row = {
        "id": book_id,
        "title": title or "验收图书{}".format(chr(0x4E00 + book_id - 1)),
        "author": author,
        "isbn": isbn or "978-7-9000-{:04d}-{}".format(book_id, book_id % 10),
        "copies_total": copies_total,
        "replacement_cents": replacement_cents,
    }
    row.update(extra)
    return row


def member_dict(
    member_id: int,
    *,
    name: Optional[str] = None,
    email: Optional[str] = None,
    max_loans: int = 3,
    **extra: Any,
) -> dict[str, Any]:
    row = {
        "id": member_id,
        "name": name or "验收读者{}".format(chr(0x4E00 + member_id - 1)),
        "email": email if email is not None else "reader{}@example.test".format(member_id),
        "max_loans": max_loans,
    }
    row.update(extra)
    return row


def loan_dict(
    loan_id: int,
    *,
    code: Optional[str] = None,
    book_id: int,
    member_id: int,
    borrowed_on: str,
    due_on: str,
    returned_on: Optional[str] = None,
    version: int = 1,
) -> dict[str, Any]:
    return {
        "id": loan_id,
        "code": code or "L-{}".format(2000 + loan_id),
        "book_id": book_id,
        "member_id": member_id,
        "borrowed_on": borrowed_on,
        "due_on": due_on,
        "returned_on": returned_on,
        "version": version,
    }


def base_snapshot() -> dict[str, Any]:
    return {
        "books": [
            book_dict(1, title="验收图书甲", copies_total=2, replacement_cents=5800),
            book_dict(2, title="验收图书乙", copies_total=1, replacement_cents=4600),
            book_dict(3, title="验收图书丙", copies_total=3, replacement_cents=5200),
            book_dict(4, title="验收图书丁", copies_total=1, replacement_cents=6100),
        ],
        "members": [
            member_dict(1, name="验收读者甲", max_loans=3),
            member_dict(2, name="验收读者乙", max_loans=2),
            member_dict(3, name="验收读者丙", max_loans=1),
        ],
        "loans": [
            loan_dict(
                1,
                code="L-2001",
                book_id=1,
                member_id=1,
                borrowed_on="2026-06-01",
                due_on="2026-06-10",
            ),
            loan_dict(
                2,
                code="L-2002",
                book_id=1,
                member_id=2,
                borrowed_on="2026-06-05",
                due_on="2026-06-19",
            ),
            loan_dict(
                3,
                code="L-2003",
                book_id=2,
                member_id=1,
                borrowed_on="2026-05-20",
                due_on="2026-06-03",
                returned_on="2026-06-08",
            ),
            loan_dict(
                4,
                code="L-2004",
                book_id=3,
                member_id=3,
                borrowed_on="2026-06-10",
                due_on="2026-06-24",
            ),
            loan_dict(
                5,
                code="L-2005",
                book_id=4,
                member_id=2,
                borrowed_on="2026-05-01",
                due_on="2026-05-15",
                returned_on="2026-05-14",
            ),
            loan_dict(
                6,
                code="L-2006",
                book_id=3,
                member_id=1,
                borrowed_on="2026-06-12",
                due_on="2026-06-26",
            ),
        ],
    }


def rules_snapshot() -> dict[str, Any]:
    return {
        "books": [
            book_dict(1, title="规则图书甲", copies_total=1),
            book_dict(2, title="规则图书乙", copies_total=2),
            book_dict(3, title="规则图书丙", copies_total=1),
        ],
        "members": [
            member_dict(1, name="规则读者甲", max_loans=2),
            member_dict(2, name="规则读者乙", max_loans=1),
            member_dict(3, name="规则读者丙", max_loans=3),
        ],
        "loans": [],
    }


def e2e_snapshot(today: date) -> dict[str, Any]:
    def day(offset: int) -> str:
        return (today + timedelta(days=offset)).isoformat()

    books = [
        book_dict(1, title="验收图书甲", copies_total=50),
        book_dict(2, title="验收图书乙", copies_total=50),
        book_dict(3, title="验收图书丙", copies_total=50),
        book_dict(4, title="验收图书 长夜", copies_total=10),
        book_dict(5, title="验收图书 长夜将尽", copies_total=10),
    ]
    members = [
        member_dict(1, name="验收读者甲", max_loans=99),
        member_dict(2, name="验收读者乙", max_loans=99),
    ]
    loans = []
    for index in range(1, 10):
        loans.append(
            loan_dict(
                index,
                code=f"L-300{index}",
                book_id=1,
                member_id=1,
                borrowed_on=day(-5),
                due_on=day(9),
            )
        )
    loans.append(
        loan_dict(10, code="L-3010", book_id=4, member_id=2, borrowed_on=day(-1), due_on=day(13))
    )
    loans.append(
        loan_dict(11, code="L-3011", book_id=5, member_id=2, borrowed_on=day(-1), due_on=day(13))
    )
    loans.append(
        loan_dict(12, code="L-3012", book_id=2, member_id=2, borrowed_on=day(-20), due_on=day(-4))
    )
    loans.append(
        loan_dict(13, code="L-3013", book_id=2, member_id=2, borrowed_on=day(-20), due_on=day(-4))
    )
    loans.append(
        loan_dict(
            14,
            code="L-3014",
            book_id=3,
            member_id=2,
            borrowed_on=day(-30),
            due_on=day(-16),
            returned_on=day(-18),
        )
    )
    return {"books": books, "members": members, "loans": loans}


# ---------------------------------------------------------------------------
# 真实服务与延迟代理
# ---------------------------------------------------------------------------


class LiveServer:
    """启动候选工程自己的 uvicorn 进程，并等待真实健康检查。"""

    def __init__(
        self,
        worktree: Path,
        target_url: str,
        *,
        seed: bool = False,
        static_dir: Optional[Path] = None,
        require_static: bool = False,
        log_path: Optional[Path] = None,
    ) -> None:
        self.worktree = worktree.resolve()
        self.target_url = target_url
        self.seed = seed
        self.static_dir = static_dir or (self.worktree / "web" / "dist")
        self.require_static = require_static
        self.log_path = log_path or (self.worktree / "verifier-live.log")
        self.proc: Optional[subprocess.Popen] = None
        self.base_url = ""
        self._log_handle = None

    def __enter__(self) -> "LiveServer":
        if self.require_static and not (self.static_dir / "index.html").is_file():
            raise RuntimeError(
                "前端构建不存在：{}；请先执行 pnpm build".format(
                    self.static_dir / "index.html"
                )
            )
        port = free_port()
        self.base_url = f"http://127.0.0.1:{port}"
        env = candidate_env()
        env["BOOKNEST_DATABASE_URL"] = self.target_url
        env["BOOKNEST_SEED"] = "1" if self.seed else "0"
        env["BOOKNEST_STATIC_DIR"] = str(self.static_dir)
        env["BOOKNEST_WORKTREE"] = str(self.worktree)
        self._log_handle = open(self.log_path, "w", encoding="utf-8")
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "booknest.main:create_app",
            "--factory",
            "--app-dir",
            str(self.worktree / "backend"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
            "--no-access-log",
        ]
        self.proc = subprocess.Popen(
            command,
            cwd=self.worktree,
            env=env,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.monotonic() + 45
        last_error = ""
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    "uvicorn 提前退出，退出码 {}；日志：\n{}".format(
                        self.proc.returncode, self.read_log()
                    )
                )
            try:
                response = httpx.get(f"{self.base_url}/api/health", timeout=1.5)
                if response.status_code == 200:
                    return self
                last_error = f"HTTP {response.status_code}"
            except Exception as exc:  # noqa: BLE001 - 启动期间连接失败属正常重试
                last_error = repr(exc)
            time.sleep(0.15)
        raise RuntimeError(
            "等待服务启动超时：{}；日志：\n{}".format(last_error, self.read_log())
        )

    def read_log(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None


class DelayedApiProxy:
    """转发到真实应用，并扣住指定 q 的列表响应，直到测试放行。"""

    def __init__(
        self,
        upstream_base_url: str,
        delayed_q: str,
        *,
        max_wait: float = 20.0,
    ) -> None:
        self.upstream_base_url = upstream_base_url.rstrip("/")
        self.delayed_q = delayed_q
        self.max_wait = max_wait
        self.seen = threading.Event()
        self.release = threading.Event()
        self.base_url = ""
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def __enter__(self) -> "DelayedApiProxy":
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query)
                if (
                    parsed.path == "/api/loans"
                    and query.get("q") == [proxy.delayed_q]
                ):
                    proxy.seen.set()
                    proxy.release.wait(proxy.max_wait)
                headers = {
                    key: value
                    for key, value in self.headers.items()
                    if key.lower()
                    not in {"host", "connection", "accept-encoding"}
                }
                headers["Accept-Encoding"] = "identity"
                try:
                    with httpx.Client(
                        base_url=proxy.upstream_base_url, timeout=30
                    ) as client:
                        upstream = client.get(self.path, headers=headers)
                    body = upstream.content
                    self.send_response(upstream.status_code)
                    for key, value in upstream.headers.items():
                        if key.lower() in {
                            "content-length",
                            "transfer-encoding",
                            "connection",
                            "content-encoding",
                        }:
                            continue
                        self.send_header(key, value)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    return
                except Exception as exc:  # noqa: BLE001 - 代理错误回传为 502
                    try:
                        payload = f"代理失败：{type(exc).__name__}".encode("utf-8")
                        self.send_response(502)
                        self.send_header("Content-Type", "text/plain; charset=utf-8")
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                    except OSError:
                        return

            def do_HEAD(self):  # noqa: N802
                return self.do_GET()

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        port = int(self._server.server_address[1])
        self.base_url = f"http://127.0.0.1:{port}"
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="booknest-verifier-proxy",
            daemon=True,
        )
        self._thread.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                response = httpx.get(f"{self.base_url}/api/health", timeout=1)
                if response.status_code == 200:
                    return self
            except Exception:  # noqa: BLE001 - 启动期间连接失败属正常重试
                pass
            time.sleep(0.05)
        self.__exit__(None, None, None)
        raise RuntimeError("延迟代理启动失败")

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
