"""接口请求体模型。"""

from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class LoanCreate(BaseModel):
    book_id: int = Field(ge=1)
    member_id: int = Field(ge=1)
    borrowed_on: Optional[date] = None
    as_of: Optional[date] = None


class LoanRenew(BaseModel):
    version: int = Field(ge=1)
    as_of: Optional[date] = None


class LoanReturn(BaseModel):
    version: int = Field(ge=1)
    returned_on: Optional[date] = None
    as_of: Optional[date] = None
