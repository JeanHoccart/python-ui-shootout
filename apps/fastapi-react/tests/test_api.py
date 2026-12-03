"""API tests for the write rules the UI relies on. `uv run pytest` from apps/fastapi-react."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from helpdesk.main import app as helpdesk_app

from .conftest import DB


@pytest.fixture
def app():  # type: ignore[no-untyped-def]
    return helpdesk_app


def client_for(app, username: str) -> TestClient:  # type: ignore[no-untyped-def]
    client = TestClient(app)
    assert client.post("/api/login", json={"username": username, "password": username}).status_code == 200
    return client


@pytest.fixture
def admin(app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    yield client_for(app, "admin")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = sqlite3.connect(DB)
    yield c
    c.close()


def test_wrong_password_and_anonymous(app) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(app)
    assert client.post("/api/login", json={"username": "admin", "password": "x"}).json()["detail"] == \
        "Invalid username or password"
    assert client.get("/api/tickets").status_code == 401
    assert client.get("/tickets", follow_redirects=False).headers["location"] == "/login"


def test_list_filters_and_facets(admin: TestClient, conn: sqlite3.Connection) -> None:
    page = admin.get("/api/tickets", params={"priority": ["high", "urgent"], "assignee": ["unassigned", "3"]})
    expected = conn.execute("SELECT count(*) FROM tickets WHERE priority IN ('high', 'urgent') "
                            "AND (assignee_id IS NULL OR assignee_id = 3)").fetchone()[0]
    assert page.json()["total"] == expected
    facets = admin.get("/api/tickets/facets", params={"view": "urgent"}).json()["status"]
    assert facets["resolved"] == 0 and facets["open"] > 0


def test_patch_writes_one_event_per_changed_field(admin: TestClient, conn: sqlite3.Connection) -> None:
    before = conn.execute("SELECT status, assignee_id FROM tickets WHERE id = 42").fetchone()
    new_status = "pending" if before[0] != "pending" else "open"
    detail = admin.patch("/api/tickets/42", json={"status": new_status, "assignee_id": None}).json()
    assert detail["status"] == new_status
    events = conn.execute("SELECT field, old_value, new_value, user_id FROM ticket_events WHERE ticket_id = 42 "
                          "ORDER BY id DESC LIMIT 2").fetchall()
    fields = {e[0]: e for e in events}
    assert fields["status"][1:] == (before[0], new_status, 1)
    if before[1] is not None:
        assert fields["assignee_id"][1:] == (str(before[1]), "", 1)


def test_validation_saves_nothing(admin: TestClient, conn: sqlite3.Connection) -> None:
    before = conn.execute("SELECT subject, contact_email FROM tickets WHERE id = 7").fetchone()
    assert admin.patch("/api/tickets/7", json={"subject": " ab "}).status_code == 422
    assert admin.patch("/api/tickets/7", json={"contact_email": "nope"}).status_code == 422
    assert conn.execute("SELECT subject, contact_email FROM tickets WHERE id = 7").fetchone() == before


def test_agents_cannot_delete(app) -> None:  # type: ignore[no-untyped-def]
    assert client_for(app, "agent").delete("/api/tickets/5").status_code == 403


def test_delete_then_undo_restores_everything(admin: TestClient, conn: sqlite3.Connection) -> None:
    tid = conn.execute("SELECT ticket_id FROM attachments ORDER BY ticket_id DESC LIMIT 1").fetchone()[0]

    def snapshot() -> tuple:
        return tuple(conn.execute(f"SELECT * FROM {t} WHERE {c} = ? ORDER BY 1", (tid,)).fetchall()
                     for t, c in (("tickets", "id"), ("ticket_events", "ticket_id"),
                                  ("comments", "ticket_id"), ("attachments", "ticket_id")))

    before = snapshot()
    token = admin.delete(f"/api/tickets/{tid}").json()["undo_token"]
    assert conn.execute("SELECT count(*) FROM tickets WHERE id = ?", (tid,)).fetchone()[0] == 0
    assert admin.post(f"/api/trash/{token}/restore").json() == {"id": tid}
    assert snapshot() == before


def test_export_csv(admin: TestClient, conn: sqlite3.Connection) -> None:
    res = admin.get("/api/export.csv", params={"priority": "urgent"})
    lines = res.text.splitlines()
    assert lines[0] == "id,subject,customer,status,priority,assignee,created_at,updated_at"
    assert len(lines) - 1 == conn.execute("SELECT count(*) FROM tickets WHERE priority = 'urgent'").fetchone()[0]
    assert 'filename="tickets.csv"' in res.headers["content-disposition"]
