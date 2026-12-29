"""旧原型的 JSON 文件存储。

每次读写都重新加载整个文件；并发写入时后写者会覆盖先写者。
这是现存实现的事实，也是本次迁移要解决的问题之一。
"""

from __future__ import annotations

import json
import copy
from pathlib import Path
from typing import Any, Optional

from .demo_data import DEMO_SNAPSHOT


EMPTY: dict[str, list[dict[str, Any]]] = {"books": [], "members": [], "loans": []}


class LegacyStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> dict[str, list[dict[str, Any]]]:
        if not self.path.is_file():
            return copy.deepcopy(EMPTY)
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return {
            "books": list(raw.get("books", [])),
            "members": list(raw.get("members", [])),
            "loans": list(raw.get("loans", [])),
        }

    def save(self, data: dict[str, list[dict[str, Any]]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def is_empty(self, data: dict[str, list[dict[str, Any]]]) -> bool:
        return not data["books"] and not data["members"] and not data["loans"]

    def seed_if_empty(self) -> None:
        data = self.load()
        if self.is_empty(data):
            self.reseed()

    def reseed(self) -> None:
        self.save(copy.deepcopy(DEMO_SNAPSHOT))

    @staticmethod
    def next_id(rows: list[dict[str, Any]]) -> int:
        return max((int(row["id"]) for row in rows), default=0) + 1

    @staticmethod
    def find(rows: list[dict[str, Any]], row_id: int) -> Optional[dict[str, Any]]:
        for row in rows:
            if int(row["id"]) == int(row_id):
                return row
        return None
