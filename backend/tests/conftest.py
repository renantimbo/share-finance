import os
import tempfile
from datetime import date
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.as_posix()}"
os.environ["DEV_LOGIN"] = "1"
os.environ["ALLOWED_EMAILS"] = "a@x.com,b@x.com"

from fastapi.testclient import TestClient  # noqa: E402

from app import create_app, months  # noqa: E402
from app.db import Base, engine  # noqa: E402

TODAY = date(2026, 12, 8)


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    Base.metadata.create_all(engine)
    monkeypatch.setattr(months, "today", lambda: TODAY)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def anon():
    return TestClient(create_app())


@pytest.fixture
def client(anon):
    r = anon.post("/api/auth/dev-login", json={"email": "a@x.com", "name": "A"})
    assert r.status_code == 200
    return anon
