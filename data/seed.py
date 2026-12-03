"""Create and fill the Helpdesk SQLite database.

Deterministic for a given --now: the same command always produces the same
rows, so every implementation is measured on identical data.

    python data/seed.py helpdesk.db            # now = current UTC minute
    python data/seed.py helpdesk.db --now 2026-10-21T12:00:00Z
"""

from __future__ import annotations

import argparse
import hashlib
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'agent')),
    password_sha256 TEXT NOT NULL
);
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    company TEXT NOT NULL
);
CREATE TABLE tickets (
    id INTEGER PRIMARY KEY,
    subject TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'pending', 'resolved', 'closed')),
    priority TEXT NOT NULL CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    assignee_id INTEGER REFERENCES users(id),
    contact_email TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE ticket_events (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    at TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    field TEXT NOT NULL,
    old_value TEXT NOT NULL,
    new_value TEXT NOT NULL
);
CREATE TABLE comments (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE attachments (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    size INTEGER NOT NULL,
    data BLOB NOT NULL,
    uploaded_at TEXT NOT NULL
);
CREATE INDEX tickets_created ON tickets(created_at);
CREATE INDEX tickets_updated ON tickets(updated_at);
CREATE INDEX tickets_status ON tickets(status);
CREATE INDEX tickets_priority ON tickets(priority);
CREATE INDEX tickets_assignee ON tickets(assignee_id);
CREATE INDEX tickets_customer ON tickets(customer_id);
CREATE INDEX events_ticket ON ticket_events(ticket_id);
CREATE INDEX attachments_ticket ON attachments(ticket_id);
CREATE INDEX comments_ticket ON comments(ticket_id);
"""

USERS = [
    ("admin", "Alice Martin", "admin"),
    ("agent", "Bob Nguyen", "agent"),
    ("carol", "Carol Diaz", "agent"),
    ("dave", "Dave Okafor", "agent"),
]

FIRST = ["Emma", "Liam", "Olivia", "Noah", "Ava", "Lucas", "Mia", "Hugo", "Lea", "Arthur",
         "Chloe", "Jules", "Ines", "Louis", "Zoe", "Adam", "Lina", "Paul", "Sara", "Victor",
         "Nora", "Ethan", "Jade", "Tom", "Alice"]
LAST = ["Bernard", "Dubois", "Laurent", "Moreau", "Simon", "Michel", "Lefebvre", "Leroy",
        "Roux", "David", "Bertrand", "Morel", "Fournier", "Girard", "Bonnet", "Dupont",
        "Lambert", "Fontaine", "Rousseau", "Vincent", "Muller", "Faure", "Andre", "Mercier",
        "Blanc"]
COMPANIES = ["Acme Logistics", "Northwind Foods", "Globex Energy", "Initech Software",
             "Umbrella Health", "Stark Industries", "Wayne Retail", "Hooli Media",
             "Vandelay Imports", "Soylent Farms"]

DEVICES = ["Printer", "Laptop", "VPN", "Email", "Badge reader", "Wi-Fi", "Phone",
           "Monitor", "Payroll app", "CRM", "Shared drive", "Projector", "Docking station",
           "Password reset", "Invoice portal"]
PROBLEMS = ["offline on floor {n}", "not working after update", "very slow since Monday",
            "keeps disconnecting", "shows error {code}", "cannot sign in",
            "needs replacement", "access request for new hire", "stuck at login screen",
            "missing from inventory", "out of toner", "license expired",
            "not syncing", "makes a strange noise", "blocked by firewall"]
DESCRIPTIONS = [
    "Reported by phone. The user already tried restarting.",
    "Happens every morning around 9:00. Several colleagues are affected.",
    "The user needs this fixed before the end of the week.",
    "Screenshot sent by email. No workaround so far.",
    "Started after the last maintenance window.",
    "Low impact, but the user asked twice already.",
]

REPLIES = [
    "On it, checking the network port.",
    "Can you send the exact error message?",
    "Restarted the service, please try again.",
    "Waiting for the vendor to answer.",
    "Replaced the part, it should work now.",
    "Escalated to the infrastructure team.",
]

STATUS_WEIGHTS = [("open", 22), ("pending", 13), ("resolved", 35), ("closed", 30)]
PRIORITY_WEIGHTS = [("low", 30), ("normal", 45), ("high", 18), ("urgent", 7)]


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def pick(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    values, weights = zip(*weighted)
    return rng.choices(values, weights=weights)[0]


def seed(path: Path, now: datetime, tickets: int = 10_000) -> None:
    rng = random.Random(42)
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.execute("PRAGMA journal_mode=WAL")

    for i, (username, name, role) in enumerate(USERS, start=1):
        digest = hashlib.sha256(username.encode()).hexdigest()
        db.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)", (i, username, name, role, digest))

    customers = []
    used = set()
    while len(customers) < 50:
        first, last = rng.choice(FIRST), rng.choice(LAST)
        if (first, last) in used:
            continue
        used.add((first, last))
        company = rng.choice(COMPANIES)
        domain = company.split()[0].lower() + ".example"
        email = f"{first.lower()}.{last.lower()}@{domain}"
        customers.append((len(customers) + 1, f"{first} {last}", email, company))
    db.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", customers)

    rows, events, attachments, comments = [], [], [], []
    for tid in range(1, tickets + 1):
        # A fixed share of tickets is created today so the dashboard has data.
        if tid > tickets - 15:
            created = now - timedelta(minutes=rng.randint(1, max(1, now.hour * 60 + now.minute)))
        else:
            created = now - timedelta(minutes=rng.randint(24 * 60, 365 * 24 * 60))
        status = pick(rng, STATUS_WEIGHTS)
        priority = pick(rng, PRIORITY_WEIGHTS)
        customer = rng.choice(customers)
        assignee = None if status == "open" and rng.random() < 0.4 else rng.randint(1, len(USERS))
        updated = created
        if status in ("resolved", "closed", "pending"):
            span = int((now - created).total_seconds() // 60)
            updated = created + timedelta(minutes=rng.randint(0, max(0, span - 1)))
            events.append((tid, iso(updated), assignee or 1, "status", "open", status))
        subject = f"{rng.choice(DEVICES)} " + rng.choice(PROBLEMS).format(
            n=rng.randint(1, 6), code=rng.randint(100, 999))
        rows.append((tid, subject, rng.choice(DESCRIPTIONS), status, priority, customer[0],
                     assignee, customer[2], iso(created), iso(updated)))
        if rng.random() < 0.25:
            span = max(1, int((now - created).total_seconds() // 60))
            for _ in range(rng.randint(1, 3)):
                at = created + timedelta(minutes=rng.randint(0, span - 1) if span > 1 else 0)
                comments.append((tid, assignee or rng.randint(1, len(USERS)), rng.choice(REPLIES), iso(at)))
        if tid % 100 == 0:
            body = f"Log excerpt for ticket {tid}\nERROR code={rng.randint(100, 999)}\n".encode()
            attachments.append((tid, f"log-{tid}.txt", "text/plain", len(body), body, iso(created)))

    db.executemany("INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    db.executemany("INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value)"
                   " VALUES (?, ?, ?, ?, ?, ?)", events)
    db.executemany("INSERT INTO comments (ticket_id, user_id, body, created_at)"
                   " VALUES (?, ?, ?, ?)", comments)
    db.executemany("INSERT INTO attachments (ticket_id, filename, content_type, size, data,"
                   " uploaded_at) VALUES (?, ?, ?, ?, ?, ?)", attachments)
    db.commit()
    db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument("--now", help="ISO 8601 UTC timestamp; default: current minute")
    args = parser.parse_args()
    if args.now:
        now = datetime.strptime(args.now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    else:
        now = datetime.now(UTC).replace(second=0, microsecond=0)
    seed(args.path, now)
    print(f"{args.path}: seeded at {iso(now)}")


if __name__ == "__main__":
    main()
