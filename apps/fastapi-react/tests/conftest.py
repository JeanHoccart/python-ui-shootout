"""Seed a throwaway database before `helpdesk` is imported (it reads HELPDESK_DB at import time)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
DB = APP / ".scratch" / "test-helpdesk.db"


def pytest_configure() -> None:
    DB.parent.mkdir(exist_ok=True)
    subprocess.run([sys.executable, str(APP.parents[1] / "data" / "seed.py"), str(DB)], check=True,
                   capture_output=True)
    os.environ["HELPDESK_DB"] = str(DB)
    os.environ["HELPDESK_SECRET"] = "test-secret"
