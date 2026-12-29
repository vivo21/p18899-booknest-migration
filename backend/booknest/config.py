"""数据库与静态目录配置。"""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_database_path() -> Path:
    return repo_root() / "data" / "booknest.db"


def resolve_database_url(database_url: str | None = None) -> str:
    configured = database_url or os.environ.get("BOOKNEST_DATABASE_URL")
    if configured:
        value = configured.strip()
        if not value.startswith("sqlite"):
            raise ValueError("BookNest 仅支持 SQLite 数据库 URL")
        return value
    return "sqlite:///" + default_database_path().as_posix()


def resolve_static_dir(static_dir: str | None = None) -> Path:
    configured = static_dir or os.environ.get("BOOKNEST_STATIC_DIR")
    if configured:
        return Path(configured)
    return repo_root() / "web" / "dist"
