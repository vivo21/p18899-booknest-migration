from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from booknest.main import create_app  # noqa: E402


@pytest.fixture
def app(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'public.db').as_posix()}"
    return create_app(database_url=database_url, seed=True)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield test_client
