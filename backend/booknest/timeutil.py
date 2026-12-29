"""日期、金额与整数的规范化工具。"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

ISO_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLASH_PATTERN = re.compile(r"^\d{4}/\d{2}/\d{2}$")


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def parse_source_date(value, field: str = "date") -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if text == "":
        return None
    if ISO_PATTERN.match(text):
        return datetime.strptime(text, "%Y-%m-%d").date()
    if SLASH_PATTERN.match(text):
        return datetime.strptime(text, "%Y/%m/%d").date()
    raise ValueError(f"{field} 的日期格式非法：{value!r}")


def require_source_date(value, field: str) -> date:
    parsed = parse_source_date(value, field)
    if parsed is None:
        raise ValueError(f"{field} 不能为空")
    return parsed


def parse_source_int(value, field: str = "int") -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} 不能是布尔值")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not text or not text.lstrip("-").isdigit():
        raise ValueError(f"{field} 必须是整数：{value!r}")
    return int(text)


def parse_source_money(value, field: str = "money") -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} 不能是布尔值")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not text:
        raise ValueError(f"{field} 不能为空")
    cleaned = (
        text.replace(" ", "")
        .replace("$", "")
        .replace("¥", "")
        .replace(",", "")
    )
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field} 金额格式非法：{value!r}") from exc
    if "." in cleaned:
        cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError(f"{field} 金额精度不足一分：{value!r}")
        return int(cents)
    if amount != amount.to_integral_value():
        raise ValueError(f"{field} 金额格式非法：{value!r}")
    return int(amount)


def parse_source_text(value, field: str, *, required: bool = True) -> str:
    text = "" if value is None else str(value).strip()
    if required and not text:
        raise ValueError(f"{field} 不能为空")
    return text
