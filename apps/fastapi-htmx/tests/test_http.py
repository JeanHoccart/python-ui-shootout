import sqlite3

from tests.conftest import DB


def db():
    return sqlite3.connect(DB)


def test_anonymous_is_redirected(client):
    r = client.get("/tickets", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/tickets", headers={"HX-Request": "true"}).headers["HX-Redirect"] == "/login"


def test_wrong_password(client):
    r = client.post("/login", data={"username": "admin", "password": "x"})
    assert "Invalid username or password" in r.text


def test_filter_fragment_pushes_url(admin):
    r = admin.get("/tickets?status=pending&q=vpn", headers={"HX-Request": "true",
                                                            "HX-Current-URL": "http://x/tickets?ticket=7"})
    assert r.headers["HX-Push-Url"] == "/tickets?q=vpn&status=pending&ticket=7"
    assert 'id="result-count"' in r.text and "<html" not in r.text


def test_invalid_subject_is_not_saved(admin):
    before = db().execute("SELECT subject FROM tickets WHERE id = 10").fetchone()[0]
    r = admin.post("/tickets/10/fields", data={"subject": "ab", "contact_email": "a@b.co"},
                   headers={"HX-Request": "true", "HX-Trigger-Name": "subject"})
    assert r.status_code == 422 and "Subject must be between 3 and 120 characters" in r.text
    assert db().execute("SELECT subject FROM tickets WHERE id = 10").fetchone()[0] == before


def test_status_change_writes_one_event(admin):
    conn = db()
    old = conn.execute("SELECT status FROM tickets WHERE id = 11").fetchone()[0]
    new = "pending" if old != "pending" else "open"
    for _ in range(2):  # the second, identical save is a no-op
        admin.post("/tickets/11/fields", data={"status": new}, headers={"HX-Trigger-Name": "status"})
    assert conn.execute("SELECT count(*) FROM ticket_events WHERE ticket_id = 11 AND field = 'status'"
                        " AND new_value = ?", (new,)).fetchone()[0] == 1


def test_agent_cannot_delete(agent):
    assert agent.post("/tickets/12/delete").status_code == 403


def test_delete_and_undo_restore_everything(admin):
    conn = db()
    tid = conn.execute("SELECT ticket_id FROM attachments LIMIT 1").fetchone()[0]
    tables = {"tickets": "id", "ticket_events": "ticket_id", "comments": "ticket_id", "attachments": "ticket_id"}

    def snapshot():
        return [conn.execute(f"SELECT * FROM {t} WHERE {col} = ?", (tid,)).fetchall() for t, col in tables.items()]

    before = snapshot()
    r = admin.post(f"/tickets/{tid}/delete", headers={"HX-Request": "true"})
    assert f"Ticket #{tid} deleted" in r.text
    assert conn.execute("SELECT count(*) FROM tickets WHERE id = ?", (tid,)).fetchone()[0] == 0
    token = r.text.split("/undo/")[1].split('"')[0]
    admin.post(f"/undo/{token}")
    assert snapshot() == before
