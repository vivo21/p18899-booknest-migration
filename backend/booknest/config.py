"""旧原型的路径配置：数据保存在一个 JSON 文件里。"""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _legacy_json_path(url_or_path: str) -> Path:
    value = url_or_path.strip().strip('"')
    if value.startswith("sqlite:////"):
        value = value[len("sqlite:////") :]
        path = Path("/" + value)
    elif value.startswith("sqlite:///"):
        path = Path(value[len("sqlite:///") :])
    else:
        path = Path(value)
    return path.with_suffix(".json")


def resolve_store_path(database_url: str | None = None) -> Path:
    configured = database_url or os.environ.get("BOOKNEST_DATABASE_URL")
    if configured:
        return _legacy_json_path(configured)
    return repo_root() / "data" / "booknest.json"


def resolve_static_dir(static_dir: str | None = None) -> Path:
    configured = static_dir or os.environ.get("BOOKNEST_STATIC_DIR")
    if configured:
        return Path(configured)
    return repo_root() / "web" / "dist"
