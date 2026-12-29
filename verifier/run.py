#!/usr/bin/env python3
"""在指定分支/工作区上运行公开测试、构建与独立 verifier。"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import venv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


SOURCE_ROOT = Path(__file__).resolve().parents[1]
VERIFIER_DIR = Path(__file__).resolve().parent


def command_text(command: list[str]) -> str:
    return " ".join(command)


def run_command(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: Optional[int] = None,
) -> dict[str, Any]:
    started = time.monotonic()
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        env=env,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "command": command_text(command),
        "exit_code": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "duration_s": round(time.monotonic() - started, 3),
    }


def count_pytest(output: str) -> dict[str, Any]:
    def number(label: str) -> int:
        match = re.search(rf"(\d+) {label}", output)
        return int(match.group(1)) if match else 0

    return {
        "passed": number("passed"),
        "failed": number("failed"),
        "errors": number("errors?"),
        "skipped": number("skipped"),
        "failed_tests": re.findall(r"^FAILED (\S+)", output, flags=re.MULTILINE),
    }


def has_python_dependencies() -> bool:
    modules = [
        "fastapi",
        "pydantic",
        "sqlalchemy",
        "uvicorn",
        "pytest",
        "httpx",
        "playwright",
    ]
    return all(importlib.util.find_spec(name) is not None for name in modules)


def ensure_python(worktree: Path, use_current_env: bool) -> tuple[str, dict[str, Any]]:
    if has_python_dependencies():
        return sys.executable, {"mode": "current-environment"}
    if use_current_env:
        raise RuntimeError(
            "当前 Python 缺少 fastapi/sqlalchemy/uvicorn/pytest/httpx/playwright 等依赖，"
            "请去掉 --use-current-env 让运行器创建隔离环境。"
        )
    venv_dir = worktree / ".venv"
    if not (venv_dir / "Scripts" / "python.exe").is_file() and not (
        venv_dir / "bin" / "python"
    ).is_file():
        venv.EnvBuilder(with_pip=True, clear=False).create(venv_dir)
    python = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )
    install = run_command(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "-q",
            "-r",
            str(worktree / "backend" / "requirements-dev.txt"),
            "-r",
            str(VERIFIER_DIR / "requirements.txt"),
        ],
        cwd=worktree,
        env=os.environ.copy(),
        timeout=900,
    )
    if install["exit_code"] != 0:
        raise RuntimeError(
            "安装 Python 依赖失败：\n{}\n{}".format(install["stdout"], install["stderr"])
        )
    return str(python), {"mode": "isolated-venv", "path": str(venv_dir)}


def resolve_revision(repo: Path, revision: str) -> tuple[str, str]:
    for candidate in (revision, f"origin/{revision}"):
        result = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--verify", f"{candidate}^{{commit}}"],
            text=True,
            capture_output=True,
        )
        if result.returncode == 0:
            return candidate, result.stdout.strip()
    raise RuntimeError(f"找不到 Git 修订：{revision}")


def make_worktree(repo: Path, revision: str) -> tuple[Path, str]:
    ref, commit = resolve_revision(repo, revision)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", revision)[:48]
    path = Path(tempfile.mkdtemp(prefix=f"booknest-grade-{safe}-"))
    result = subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "--detach", str(path), ref],
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        shutil.rmtree(path, ignore_errors=True)
        raise RuntimeError(f"创建 worktree 失败：\n{result.stdout}\n{result.stderr}")
    return path, commit


def git_commit(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        text=True,
        capture_output=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def find_node(args: argparse.Namespace) -> tuple[str, list[str]]:
    node = (
        args.node_bin
        or os.environ.get("BOOKNEST_NODE_BIN")
        or shutil.which("node")
    )
    if not node:
        raise RuntimeError(
            "找不到 Node.js。请安装 Node.js 20+，或设置 --node-bin / BOOKNEST_NODE_BIN。"
        )
    pnpm_script = args.pnpm_script or os.environ.get("BOOKNEST_PNPM_SCRIPT")
    if pnpm_script:
        pnpm = [node, pnpm_script]
    else:
        executable = shutil.which("pnpm") or shutil.which("pnpm.cmd")
        if not executable:
            raise RuntimeError(
                "找不到 pnpm。请安装 pnpm，或设置 --pnpm-script / BOOKNEST_PNPM_SCRIPT。"
            )
        pnpm = [executable]
    return node, pnpm


def dependency_versions(python: str) -> dict[str, str]:
    script = (
        "import json\n"
        "import fastapi, pydantic, sqlalchemy, uvicorn, pytest, httpx, playwright\n"
        "print(json.dumps({\n"
        "  'python': __import__('sys').version.split()[0],\n"
        "  'fastapi': fastapi.__version__,\n"
        "  'pydantic': pydantic.__version__,\n"
        "  'sqlalchemy': sqlalchemy.__version__,\n"
        "  'uvicorn': uvicorn.__version__,\n"
        "  'pytest': pytest.__version__,\n"
        "  'httpx': httpx.__version__,\n"
        "  'playwright': playwright.__version__ if hasattr(playwright, '__version__') else '1.51.0',\n"
        "}))\n"
    )
    result = subprocess.run([python, "-c", script], text=True, capture_output=True)
    if result.returncode != 0:
        return {"error": result.stderr.strip()}
    return json.loads(result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", help="要验收的 Git 分支或 commit")
    parser.add_argument("--worktree", help="直接验收已有工作区")
    parser.add_argument("--result-json", help="把完整结果写入 JSON")
    parser.add_argument("--keep", action="store_true", help="保留临时 worktree")
    parser.add_argument("--skip-public", action="store_true", help="只运行构建与独立 verifier")
    parser.add_argument("--skip-install", action="store_true", help="跳过 pnpm install")
    parser.add_argument("--use-current-env", action="store_true", help="不创建隔离 Python 环境")
    parser.add_argument("--node-bin", help="Node.js 可执行文件")
    parser.add_argument("--pnpm-script", help="pnpm 的 JS 入口文件")
    args = parser.parse_args()

    if args.branch and args.worktree:
        parser.error("--branch 与 --worktree 只能选择一个")

    started = time.monotonic()
    result: dict[str, Any] = {
        "branch": args.branch,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "source_root": str(SOURCE_ROOT),
        "checks": {},
        "pass": False,
    }
    temporary_worktree: Optional[Path] = None
    worktree: Optional[Path] = None

    try:
        if args.branch:
            worktree, result["commit"] = make_worktree(SOURCE_ROOT, args.branch)
            temporary_worktree = worktree
        elif args.worktree:
            worktree = Path(args.worktree).resolve()
            result["commit"] = git_commit(worktree)
        else:
            worktree = SOURCE_ROOT
            result["commit"] = git_commit(worktree)
        result["worktree"] = str(worktree)
        result["branch"] = args.branch or (worktree.name if args.worktree else "current")

        if not (worktree / "backend" / "booknest" / "main.py").is_file():
            raise RuntimeError(f"工作区缺少 backend/booknest/main.py：{worktree}")

        python, python_info = ensure_python(worktree, args.use_current_env)
        result["python_environment"] = python_info
        result["dependency_versions"] = dependency_versions(python)

        node, pnpm = find_node(args)
        env = os.environ.copy()
        path_key = next((key for key in env if key.upper() == "PATH"), "PATH")
        env[path_key] = os.path.pathsep.join(
            [str(Path(node).resolve().parent), env.get(path_key, "")]
        )
        env["PYTHONPATH"] = os.pathsep.join(
            [str(worktree / "backend"), env.get("PYTHONPATH", "")]
        )
        env["BOOKNEST_WORKTREE"] = str(worktree)
        env["BOOKNEST_SEED"] = "0"
        env["BOOKNEST_DATABASE_URL"] = "sqlite:///" + (
            Path(tempfile.gettempdir()) / f"booknest-run-{os.getpid()}.db"
        ).as_posix()
        env["BOOKNEST_STATIC_DIR"] = str(worktree / "web" / "dist")
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        result["node_version"] = run_command(
            [node, "--version"], cwd=worktree, env=env
        )["stdout"].strip()
        result["pnpm_version"] = run_command(
            [*pnpm, "--version"], cwd=worktree, env=env
        )["stdout"].strip()

        if not args.skip_install:
            result["checks"]["pnpm_install"] = run_command(
                [*pnpm, "install", "--frozen-lockfile"],
                cwd=worktree / "web",
                env=env,
                timeout=900,
            )
            if result["checks"]["pnpm_install"]["exit_code"] != 0:
                raise RuntimeError("pnpm install 失败，停止后续检查。")

        if not args.skip_public:
            result["checks"]["public_backend"] = run_command(
                [python, "-m", "pytest", "-q", "backend/tests"],
                cwd=worktree,
                env=env,
                timeout=300,
            )
            public_backend_output = (
                result["checks"]["public_backend"]["stdout"]
                + "\n"
                + result["checks"]["public_backend"]["stderr"]
            )
            result["checks"]["public_backend"]["summary"] = count_pytest(
                public_backend_output
            )
            result["checks"]["public_frontend"] = run_command(
                [*pnpm, "test"],
                cwd=worktree / "web",
                env=env,
                timeout=600,
            )

        result["checks"]["web_build"] = run_command(
            [*pnpm, "build"],
            cwd=worktree / "web",
            env=env,
            timeout=600,
        )
        if result["checks"]["web_build"]["exit_code"] != 0:
            raise RuntimeError("前端构建失败，停止独立 verifier。")

        result["checks"]["verifier"] = run_command(
            [python, "-m", "pytest", "-q", str(VERIFIER_DIR)],
            cwd=SOURCE_ROOT,
            env=env,
            timeout=1800,
        )
        verifier_output = (
            result["checks"]["verifier"]["stdout"]
            + "\n"
            + result["checks"]["verifier"]["stderr"]
        )
        result["checks"]["verifier"]["summary"] = count_pytest(verifier_output)

        exit_codes = [
            check["exit_code"]
            for name, check in result["checks"].items()
            if name != "pnpm_install"
        ]
        result["pass"] = bool(exit_codes) and all(code == 0 for code in exit_codes)
    except Exception as exc:  # noqa: BLE001 - 将运行器失败写入结果
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["duration_s"] = round(time.monotonic() - started, 3)
        result["finished_at"] = datetime.now(timezone.utc).isoformat()
        if args.result_json:
            target = Path(args.result_json).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        if temporary_worktree is not None and not args.keep:
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(SOURCE_ROOT),
                    "worktree",
                    "remove",
                    "--force",
                    str(temporary_worktree),
                ],
                capture_output=True,
            )
            shutil.rmtree(temporary_worktree, ignore_errors=True)
            subprocess.run(
                ["git", "-C", str(SOURCE_ROOT), "worktree", "prune"],
                capture_output=True,
            )

    verifier = result.get("checks", {}).get("verifier", {})
    summary = verifier.get("summary", {})
    print(
        json.dumps(
            {
                "branch": result.get("branch"),
                "commit": result.get("commit"),
                "pass": result.get("pass"),
                "error": result.get("error"),
                "verifier_exit_code": verifier.get("exit_code"),
                "verifier_summary": summary,
                "duration_s": result.get("duration_s"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
