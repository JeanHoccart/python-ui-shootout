"""Unit and HTTP-level tests (no browser). The acceptance suite lives in ../../acceptance."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / ".scratch" / "test-helpdesk.db"
DB.parent.mkdir(exist_ok=True)
subprocess.run([sys.executable, str(ROOT.parents[1] / "data" / "seed.py"), str(DB),
                "--now", "2026-10-21T12:00:00Z"], check=True, capture_output=True)
os.environ["HELPDESK_DB"] = str(DB)
os.environ["HELPDESK_SECRET"] = "test-secret"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(client):
    client.post("/login", data={"username": "admin", "password": "admin"})
    return client


@pytest.fixture
def agent(client):
    client.post("/login", data={"username": "agent", "password": "agent"})
    return client
