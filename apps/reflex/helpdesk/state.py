"""Application state: one `rx.State` tree per browser tab.

`AppState` (the signed-in user, sidebar counts, top-bar search, live-update
watcher) is the parent of one substate per screen. The URL is the source of
truth for what a screen shows: event handlers change the state, then
`rx.redirect` pushes the new URL; each page's `on_load` reads the URL back
(also on Back/Forward and when a link is opened elsewhere).
"""

from __future__ import annotations

import asyncio
import csv
import dataclasses
import hashlib
import hmac
import io
import os
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import reflex as rx

from . import db, fmt, live

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")
MAX_UPLOAD = 5 * 1024 * 1024
PAGE = 50

# ── session tokens ─────────────────────────────────────────────────────────


def _secret() -> bytes:
    if env := os.environ.get("HELPDESK_SECRET"):
        return env.encode()
    path = db.APP_DIR / ".data" / "session.key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


SECRET = _secret()


def sign(uid: int) -> str:
    mac = hmac.new(SECRET, str(uid).encode(), hashlib.sha256).hexdigest()
    return f"{uid}.{mac}"


def verify(token: str) -> int | None:
    uid, _, mac = token.partition(".")
    if uid.isdigit() and hmac.compare_digest(sign(int(uid)), token):
        return int(uid)
    return None


# ── deleted tickets waiting for Undo (kept in memory, never in the DB) ────

TRASH: dict[int, tuple[float, db.Snapshot]] = {}
TRASH_TTL = 600


def _purge_trash() -> None:
    for tid, (at, _) in list(TRASH.items()):
        if time.monotonic() - at > TRASH_TTL:
            TRASH.pop(tid, None)


# ── typed rows sent to the browser ─────────────────────────────────────────


@dataclasses.dataclass
class Part:
    text: str = ""
    hit: bool = False


@dataclasses.dataclass
class Person:
    id: str = ""
    name: str = ""
    initials: str = ""
    color: str = "gray"


@dataclasses.dataclass
class Row:
    id: int = 0
    subject: list[Part] = dataclasses.field(default_factory=list)
    customer: list[Part] = dataclasses.field(default_factory=list)
    status: str = ""
    priority: str = ""
    assignee: Person = dataclasses.field(default_factory=Person)
    updated: str = ""
    updated_exact: str = ""


@dataclasses.dataclass
class Card:
    id: int = 0
    subject: str = ""
    customer: str = ""
    priority: str = ""
    assignee: Person = dataclasses.field(default_factory=Person)


@dataclasses.dataclass
class Column:
    status: str = ""
    total: str = "0"
    more: str = ""
    cards: list[Card] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Entry:
    """One line of the conversation timeline."""

    kind: str = ""  # description | comment | event
    author: Person = dataclasses.field(default_factory=Person)
    text: str = ""
    when: str = ""
    when_exact: str = ""


@dataclasses.dataclass
class FileLink:
    id: int = 0
    name: str = ""
    size: str = ""


@dataclasses.dataclass
class CustomerOption:
    id: int = 0
    name: str = ""
    email: str = ""
    company: str = ""


@dataclasses.dataclass
class TopCustomer:
    name: str = ""
    company: str = ""
    count: int = 0


def person(uid: int | None, name: str | None) -> Person:
    if uid is None or not name:
        return Person()
    return Person(id=str(uid), name=name, initials=fmt.initials(name), color=fmt.avatar_color(uid))


def customer_person(name: str) -> Person:
    return Person(id="", name=name, initials=fmt.initials(name), color="gray")


def size_label(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.1f} MB"


def split_param(value: str, allowed: list[str] | None = None) -> list[str]:
    items = [v for v in value.split(",") if v]
    return [v for v in items if allowed is None or v in allowed]


def int_param(value: str) -> int:
    return int(value) if value.isdigit() else 0


# ── the root of the tree: user, sidebar, search, live updates ─────────────


class AppState(rx.State):
    session: str = rx.Cookie("", name="helpdesk_session", max_age=14 * 24 * 3600,
                             same_site="lax")
    user_id: int = 0
    username: str = ""
    display_name: str = ""
    role: str = ""
    users: list[Person] = []

    count_all: int = 0
    count_mine: int = 0
    count_unassigned: int = 0
    count_urgent: int = 0
    counts_loaded: bool = False

    search: str = ""
    menu_open: bool = False
    login_error: str = ""

    _watch_generation: int = 0

    @rx.var
    def is_admin(self) -> bool:
        return self.role == "admin"

    @rx.var
    def initials(self) -> str:
        return fmt.initials(self.display_name) if self.display_name else ""

    @rx.var
    def view_labels(self) -> dict[str, str]:
        return {"all": f"{self.count_all:,}", "mine": f"{self.count_mine:,}",
                "unassigned": f"{self.count_unassigned:,}", "urgent": f"{self.count_urgent:,}"}

    @rx.var
    def active_nav(self) -> str:
        """Which sidebar entry is the current screen."""
        path = self.router.url.path
        if path.startswith("/board"):
            return "board"
        if path.startswith("/dashboard"):
            return "dashboard"
        view = self.router.url.query_parameters.get("view", "all")
        return view if view in db.VIEWS else "all"

    # authentication ---------------------------------------------------------

    def _authenticate(self) -> bool:
        """Check the session cookie; load the user on the first call."""
        uid = verify(self.session) if self.session else None
        if uid is None:
            self.user_id = 0
            return False
        if uid != self.user_id:
            user = db.user_by_id(uid)
            if user is None:
                return False
            self.user_id, self.username = user["id"], user["username"]
            self.display_name, self.role = user["display_name"], user["role"]
            self.users = [person(u["id"], u["display_name"]) for u in db.users()]
        return True

    @rx.event
    def login(self, form: dict[str, Any]):
        user = db.user_by_username(str(form.get("username", "")).strip())
        digest = hashlib.sha256(str(form.get("password", "")).encode()).hexdigest()
        if user is None or not hmac.compare_digest(digest, user["password_sha256"]):
            self.login_error = "Invalid username or password"
            return
        self.login_error = ""
        self.session = sign(user["id"])
        self._authenticate()
        return rx.redirect("/tickets")

    @rx.event
    def login_page_load(self):
        if self._authenticate():
            return rx.redirect("/tickets")

    @rx.event
    def logout(self):
        self.session = ""
        self.user_id = 0
        self.counts_loaded = False
        self.display_name = ""
        self.menu_open = False
        return rx.redirect("/login")

    # shell -------------------------------------------------------------------

    def _refresh_counts(self) -> None:
        counts = db.view_counts(self.user_id)
        self.count_all, self.count_mine = counts["all"], counts["mine"]
        self.count_unassigned, self.count_urgent = counts["unassigned"], counts["urgent"]
        self.counts_loaded = True

    async def _enter(self, screen: type[AppState]) -> None:
        """Mark the other screens stale, so coming back never flashes old numbers."""
        for cls in (ListState, BoardState, DashboardState):
            if cls is not screen:
                other = await self.get_state(cls)
                if other.loaded:
                    other.loaded = False

    @rx.event
    def toggle_menu(self):
        self.menu_open = not self.menu_open

    @rx.event
    def close_menu(self):
        self.menu_open = False

    @rx.event
    async def set_search(self, value: str):
        """The top-bar search, applied as the user types (the input debounces)."""
        self.search = value
        if self.router.url.path.startswith("/board"):
            board = await self.get_state(BoardState)
            board._load()
            return rx.redirect(board._url())
        tickets = await self.get_state(ListState)
        tickets._reload()
        return rx.redirect(await tickets._url())

    # live updates ------------------------------------------------------------

    @rx.event(background=True)
    async def watch_changes(self):
        """Refresh this tab whenever the database changes (SPEC section 11).

        One watcher per tab, started when the app shell mounts. It sleeps on
        `live.wait_for_change`, so it costs nothing while nothing changes, and
        it stops when the tab disconnects or a newer watcher replaces it.
        """
        async with self:
            self._watch_generation += 1
            generation = self._watch_generation
            token = self.router.session.client_token
        seen = live.revision()
        while True:
            current = await live.wait_for_change(seen, timeout=20)
            if not live.is_connected(token):
                return
            if current == seen:
                async with self:
                    if self._watch_generation != generation:
                        return
                continue
            await asyncio.sleep(0.05)  # coalesce bursts (bulk edits, undo)
            seen = live.revision()
            async with self:
                if self._watch_generation != generation or not self.user_id:
                    return
                await self._refresh_screen()

    async def _refresh_screen(self) -> None:
        self._refresh_counts()
        path = self.router.url.path
        if path.startswith("/tickets"):
            (await self.get_state(ListState))._reload(keep=True)
        elif path.startswith("/board"):
            (await self.get_state(BoardState))._load()
        elif path.startswith("/dashboard"):
            (await self.get_state(DashboardState))._load()
        panel = await self.get_state(PanelState)
        if panel.ticket_id:
            panel._load(panel.ticket_id, keep_drafts=True)


# ── ticket list ────────────────────────────────────────────────────────────


class ListState(AppState):
    view: str = "all"
    statuses: list[str] = []
    priorities: list[str] = []
    assignees: list[str] = []
    sort: str = "newest"

    rows: list[Row] = []
    total: int = 0
    status_counts: dict[str, str] = {s: "0" for s in db.STATUSES}
    loaded: bool = False

    selected: list[int] = []
    selection_epoch: int = 0

    exporting: bool = False
    export_progress: int = 0

    # The list URL ending with `ticket=`: each row's subject link appends its id.
    ticket_href: str = "/tickets?ticket="
    _key: str = ""

    @rx.var
    def total_label(self) -> str:
        return fmt.plural(self.total, "ticket")

    @rx.var
    def has_more(self) -> bool:
        return len(self.rows) < self.total

    @rx.var
    def has_filters(self) -> bool:
        return bool(self.search or self.statuses or self.priorities or self.assignees)

    @rx.var
    def selected_label(self) -> str:
        return f"{len(self.selected)} selected"

    @rx.var
    def view_title(self) -> str:
        return {"all": "All tickets", "mine": "My tickets", "unassigned": "Unassigned",
                "urgent": "Urgent"}.get(self.view, "All tickets")

    @rx.var
    def priority_summary(self) -> str:
        return ", ".join(p.capitalize() for p in db.PRIORITIES[::-1] if p in self.priorities)

    @rx.var
    def assignee_summary(self) -> str:
        names = {u.id: u.name.split()[0] for u in self.users}
        names["none"] = "Unassigned"
        return ", ".join(names.get(a, a) for a in self.assignees)


    def _filters(self) -> db.Filters:
        return db.Filters(view=self.view, q=self.search, statuses=self.statuses,
                          priorities=self.priorities, assignees=self.assignees, sort=self.sort)

    def _query_url(self) -> str:
        params = {}
        if self.view != "all":
            params["view"] = self.view
        if self.search:
            params["q"] = self.search
        if self.statuses:
            params["status"] = ",".join(self.statuses)
        if self.priorities:
            params["priority"] = ",".join(self.priorities)
        if self.assignees:
            params["assignee"] = ",".join(self.assignees)
        if self.sort != "newest":
            params["sort"] = self.sort
        return "/tickets" + ("?" + urlencode(params) if params else "")

    async def _url(self) -> str:
        url = self._query_url()
        panel = await self.get_state(PanelState)
        if panel.ticket_id:
            url += ("&" if "?" in url else "?") + f"ticket={panel.ticket_id}"
        return url

    def _row(self, r) -> Row:
        q = self.search
        return Row(
            id=r["id"],
            subject=[Part(t, h) for t, h in fmt.highlight(r["subject"], q)],
            customer=[Part(t, h) for t, h in fmt.highlight(r["customer"], q)],
            status=r["status"], priority=r["priority"],
            assignee=person(r["assignee_id"], r["assignee"]),
            updated=fmt.relative(r["updated_at"]), updated_exact=fmt.exact(r["updated_at"]),
        )

    def _reload(self, keep: bool = False) -> None:
        """Query the list again; `keep` keeps as many rows as are loaded (live refresh)."""
        f = self._filters()
        self._key = repr(f)
        url = self._query_url()
        self.ticket_href = url + ("&" if "?" in url else "?") + "ticket="
        limit = max(PAGE, len(self.rows)) if keep else PAGE
        self.rows = [self._row(r) for r in db.list_tickets(f, self.user_id, limit)]
        self.total = db.count_tickets(f, self.user_id)
        self.status_counts = {s: f"{n:,}" for s, n in db.status_counts(f, self.user_id).items()}
        if keep:
            present = {r.id for r in self.rows}
            self.selected = [i for i in self.selected if i in present]
        else:
            self._clear_selection()
        self.loaded = True

    def _clear_selection(self) -> None:
        if self.selected:
            self.selected = []
            self.selection_epoch += 1

    @rx.event
    async def on_load(self):
        if not self._authenticate():
            return rx.redirect("/login")
        self.menu_open = False
        await self._enter(ListState)
        params = self.router.url.query_parameters
        self.view = params.get("view", "all") if params.get("view") in db.VIEWS else "all"
        self.search = params.get("q", "")
        self.statuses = split_param(params.get("status", ""), db.STATUSES)
        self.priorities = split_param(params.get("priority", ""), db.PRIORITIES)
        self.assignees = split_param(params.get("assignee", ""))
        self.sort = params.get("sort", "newest") if params.get("sort") in db.SORTS else "newest"
        self._refresh_counts()
        if repr(self._filters()) != self._key or not self.loaded:
            self._reload()
        panel = await self.get_state(PanelState)
        panel._show(int_param(params.get("ticket", "")))

    async def _apply(self):
        self._reload()
        return rx.redirect(await self._url())

    @rx.event
    async def toggle_status(self, status: str):
        self.statuses = ([s for s in self.statuses if s != status] if status in self.statuses
                         else [s for s in db.STATUSES if s in [*self.statuses, status]])
        return await self._apply()

    @rx.event
    async def toggle_priority(self, priority: str):
        self.priorities = ([p for p in self.priorities if p != priority]
                           if priority in self.priorities
                           else [p for p in db.PRIORITIES if p in [*self.priorities, priority]])
        return await self._apply()

    @rx.event
    async def toggle_assignee(self, assignee: str):
        self.assignees = ([a for a in self.assignees if a != assignee] if assignee in self.assignees
                          else [*self.assignees, assignee])
        return await self._apply()

    @rx.event
    async def set_sort(self, sort: str):
        if sort in db.SORTS:
            self.sort = sort
        return await self._apply()

    @rx.event
    async def clear_filters(self):
        self.search, self.statuses, self.priorities, self.assignees = "", [], [], []
        return await self._apply()

    @rx.event(throttle=200)
    def scrolled(self, top: float, height: float, client: float):
        """Infinite scroll: load the next page when the end of the table is near."""
        if top + client < height - 600 or not self.has_more:
            return
        f = self._filters()
        more = db.list_tickets(f, self.user_id, PAGE, offset=len(self.rows))
        self.rows = self.rows + [self._row(r) for r in more]

    # selection and bulk action ---------------------------------------------------

    @rx.event
    def toggle_selected(self, tid: int, checked: bool):
        if checked and tid not in self.selected:
            self.selected = [*self.selected, tid]
        elif not checked:
            self.selected = [i for i in self.selected if i != tid]

    @rx.event
    def clear_selection(self):
        self._clear_selection()

    @rx.event
    def bulk_set_status(self, status: str):
        if status not in db.STATUSES or not self.selected:
            return
        n = db.bulk_status(self.selected, status, self.user_id)
        live.bump()
        self._clear_selection()
        self._reload(keep=True)
        self._refresh_counts()
        return rx.toast.success(f"{fmt.plural(n, 'ticket')} updated")

    # export ----------------------------------------------------------------------

    @rx.event(background=True)
    async def export_csv(self):
        """Export every matching ticket, in chunks of 500 with a 100 ms pause each."""
        async with self:
            if self.exporting:
                return
            self.exporting, self.export_progress = True, 0
            f, uid, total = self._filters(), self.user_id, self.total
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "subject", "customer", "status", "priority", "assignee",
                         "created_at", "updated_at"])
        done = 0
        try:
            while True:
                chunk = db.export_rows(f, uid, 500, done)
                writer.writerows(tuple(r) for r in chunk)
                done += len(chunk)
                await asyncio.sleep(0.1)
                async with self:
                    self.export_progress = min(100, round(100 * done / max(total, 1)))
                if len(chunk) < 500:
                    break
        finally:
            async with self:
                self.exporting = False
        yield rx.download(data=out.getvalue(), filename="tickets.csv",
                          mime_type="text/csv;charset=utf-8")


# ── ticket panel ───────────────────────────────────────────────────────────


class PanelState(AppState):
    ticket_id: int = 0
    found: bool = False
    subject: str = ""
    subject_draft: str = ""
    email: str = ""
    email_draft: str = ""
    status: str = "open"
    priority: str = "normal"
    assignee: str = "none"
    customer: str = ""
    company: str = ""
    created: str = ""
    created_exact: str = ""
    timeline: list[Entry] = []
    files: list[FileLink] = []
    reply: str = ""

    subject_error: str = ""
    email_error: str = ""
    saved: bool = False

    @rx.var
    def heading(self) -> str:
        return f"#{self.ticket_id} {self.subject}"

    @rx.var
    def subject_counter(self) -> str:
        return f"{len(self.subject_draft.strip())}/120"

    @rx.var
    def reply_counter(self) -> str:
        return f"{len(self.reply)}/2000"

    def _show(self, tid: int) -> None:
        """Open (or close, with 0) the panel on a ticket, as the URL says."""
        if tid == self.ticket_id:
            return
        self.subject_error = self.email_error = ""
        self.saved = False
        self.reply = ""
        self._load(tid)

    def _load(self, tid: int, keep_drafts: bool = False) -> None:
        self.ticket_id = tid
        t = db.ticket(tid) if tid else None
        self.found = t is not None
        if t is None:
            self.timeline, self.files = [], []
            return
        if not keep_drafts or self.subject_draft == self.subject:
            self.subject_draft = t["subject"]
        if not keep_drafts or self.email_draft == self.email:
            self.email_draft = t["contact_email"]
        self.subject, self.email = t["subject"], t["contact_email"]
        self.status, self.priority = t["status"], t["priority"]
        self.assignee = str(t["assignee_id"]) if t["assignee_id"] else "none"
        self.customer, self.company = t["customer"], t["company"]
        self.created, self.created_exact = fmt.relative(t["created_at"]), fmt.exact(t["created_at"])
        self.timeline = self._timeline(t)
        self.files = [FileLink(a["id"], a["filename"], size_label(a["size"]))
                      for a in db.attachments(tid)]

    def _display(self, field: str, value: str) -> str:
        if value == "":
            return "—"
        if field in ("status", "priority"):
            return value.capitalize()
        if field == "assignee_id":
            return next((u.name for u in self.users if u.id == value), value)
        return value

    def _timeline(self, t) -> list[Entry]:
        items: list[tuple[str, int, int, Entry]] = [(t["created_at"], 0, 0, Entry(
            kind="description", author=customer_person(t["customer"]), text=t["description"],
            when=fmt.relative(t["created_at"]), when_exact=fmt.exact(t["created_at"])))]
        for c in db.comments(t["id"]):
            items.append((c["created_at"], 1, c["id"], Entry(
                kind="comment", author=person(c["user_id"], c["display_name"]), text=c["body"],
                when=fmt.relative(c["created_at"]), when_exact=fmt.exact(c["created_at"]))))
        for e in db.events(t["id"]):
            field = e["field"].removesuffix("_id").replace("_", " ")
            text = (f"{e['display_name']} changed {field} from "
                    f"{self._display(e['field'], e['old_value'])} to "
                    f"{self._display(e['field'], e['new_value'])}")
            items.append((e["at"], 2, e["id"], Entry(
                kind="event", text=text, when=fmt.relative(e["at"]), when_exact=fmt.exact(e["at"]))))
        items.sort(key=lambda i: i[:3])
        return [i[3] for i in items]

    async def _saved(self, changed: list[str]):
        if changed:
            live.bump()
        self.saved = True
        self._load(self.ticket_id, keep_drafts=True)
        await self._refresh_lists()

    async def _refresh_lists(self) -> None:
        self._refresh_counts()
        path = self.router.url.path
        if path.startswith("/tickets"):
            (await self.get_state(ListState))._reload(keep=True)
        elif path.startswith("/board"):
            (await self.get_state(BoardState))._load()

    def _base_url(self) -> str:
        params = {k: v for k, v in self.router.url.query_parameters.items() if k != "ticket"}
        path = "/board" if self.router.url.path.startswith("/board") else "/tickets"
        return path + ("?" + urlencode(params) if params else "")

    # editing -----------------------------------------------------------------

    @rx.event
    def set_subject_draft(self, value: str):
        self.subject_draft = value
        self.saved = False
        if self.subject_error and 3 <= len(value.strip()) <= 120:
            self.subject_error = ""

    @rx.event
    def set_email_draft(self, value: str):
        self.email_draft = value
        self.saved = False
        if self.email_error and EMAIL_RE.match(value.strip()):
            self.email_error = ""

    @rx.event
    def set_reply(self, value: str):
        self.reply = value

    @rx.event
    async def save_subject(self, form: dict[str, Any] | str):
        value = (form.get("subject", "") if isinstance(form, dict) else form).strip()
        self.subject_draft = value
        if not 3 <= len(value) <= 120:
            self.subject_error = "Subject must be between 3 and 120 characters"
            return
        self.subject_error = ""
        await self._saved(db.update_ticket(self.ticket_id, self.user_id, {"subject": value}))

    @rx.event
    async def save_email(self, value: str):
        value = value.strip()
        self.email_draft = value
        if not EMAIL_RE.match(value):
            self.email_error = "Enter a valid email address"
            return
        self.email_error = ""
        await self._saved(db.update_ticket(self.ticket_id, self.user_id, {"contact_email": value}))

    @rx.event
    async def set_status(self, value: str):
        if value in db.STATUSES:
            await self._saved(db.update_ticket(self.ticket_id, self.user_id, {"status": value}))

    @rx.event
    async def set_priority(self, value: str):
        if value in db.PRIORITIES:
            await self._saved(db.update_ticket(self.ticket_id, self.user_id, {"priority": value}))

    @rx.event
    async def set_assignee(self, value: str):
        assignee = None if value == "none" else int_param(value) or None
        await self._saved(db.update_ticket(self.ticket_id, self.user_id, {"assignee_id": assignee}))

    @rx.event
    async def send_reply(self, form: dict[str, Any]):
        body = str(form.get("reply", "")).strip()[:2000]
        if not body or not self.ticket_id:
            return
        db.add_comment(self.ticket_id, self.user_id, body)
        live.bump()
        self.reply = ""
        self._load(self.ticket_id, keep_drafts=True)
        await self._refresh_lists()

    # closing, deleting ------------------------------------------------------------

    @rx.event
    def close(self):
        self.ticket_id = 0
        return rx.redirect(self._base_url())

    @rx.event
    async def delete(self):
        user = db.user_by_id(self.user_id)
        if user is None or user["role"] != "admin" or not self.ticket_id:
            return rx.toast.error("Only admins can delete tickets")
        tid = self.ticket_id
        snap = db.delete_ticket(tid)
        if snap is None:
            return
        _purge_trash()
        TRASH[tid] = (time.monotonic(), snap)
        live.bump()
        self.ticket_id = 0
        await self._refresh_lists()
        return [
            rx.redirect(self._base_url()),
            rx.toast(f"Ticket #{tid} deleted", duration=10_000,
                     action={"label": "Undo", "on_click": PanelState.undo_delete(tid)}),
        ]

    @rx.event
    async def undo_delete(self, tid: int):
        entry = TRASH.pop(tid, None)
        if entry is None:
            return rx.toast.error(f"Ticket #{tid} can no longer be restored")
        db.restore_ticket(entry[1])
        live.bump()
        await self._refresh_lists()
        return rx.toast.success(f"Ticket #{tid} restored")


# ── new ticket dialog ──────────────────────────────────────────────────────


class NewTicketState(AppState):
    open: bool = False
    subject: str = ""
    description: str = ""
    customer_query: str = ""
    customer_id: int = 0
    contact_email: str = ""
    priority: str = "normal"
    customers: list[CustomerOption] = []
    show_options: bool = False
    active_option: int = 0

    subject_error: str = ""
    email_error: str = ""
    customer_error: str = ""
    file_error: str = ""
    creating: bool = False
    epoch: int = 0

    @rx.var
    def subject_counter(self) -> str:
        return f"{len(self.subject.strip())}/120"

    @rx.var
    def matches(self) -> list[CustomerOption]:
        q = self.customer_query.strip().lower()
        return [c for c in self.customers if q in c.name.lower()] if q else self.customers

    @rx.event
    def open_dialog(self):
        self._reset_form()
        self.customers = [CustomerOption(c["id"], c["name"], c["email"], c["company"])
                          for c in db.customers()]
        self.open = True
        return rx.clear_selected_files("new-ticket")

    def _reset_form(self) -> None:
        self.subject = self.description = self.customer_query = self.contact_email = ""
        self.customer_id, self.priority, self.show_options = 0, "normal", False
        self.subject_error = self.email_error = self.customer_error = self.file_error = ""
        self.creating = False
        self.epoch += 1

    @rx.event
    def set_open(self, value: bool):
        self.open = value
        if not value:
            self._reset_form()

    @rx.event
    def set_subject(self, value: str):
        self.subject = value
        if self.subject_error and 3 <= len(value.strip()) <= 120:
            self.subject_error = ""

    @rx.event
    def set_description(self, value: str):
        self.description = value

    @rx.event
    def set_contact_email(self, value: str):
        self.contact_email = value
        if self.email_error and EMAIL_RE.match(value.strip()):
            self.email_error = ""

    @rx.event
    def set_priority(self, value: str):
        if value in db.PRIORITIES:
            self.priority = value

    # customer combobox -------------------------------------------------------

    @rx.event
    def set_customer_query(self, value: str):
        self.customer_query = value
        self.show_options = True
        self.active_option = 0
        if self.customer_id and value != self._customer_name():
            self.customer_id = 0

    def _customer_name(self) -> str:
        return next((c.name for c in self.customers if c.id == self.customer_id), "")

    @rx.event
    def show_customer_options(self):
        self.show_options = True

    @rx.event
    def hide_customer_options(self):
        self.show_options = False

    @rx.event
    def choose_customer(self, cid: int):
        c = next((c for c in self.customers if c.id == cid), None)
        if c is None:
            return
        self.customer_id, self.customer_query, self.contact_email = c.id, c.name, c.email
        self.show_options = False
        self.customer_error = self.email_error = ""

    @rx.event
    def customer_key(self, key: str, _info: dict):
        matches = self.matches
        if key == "ArrowDown":
            self.show_options = True
            self.active_option = min(self.active_option + 1, max(len(matches) - 1, 0))
        elif key == "ArrowUp":
            self.active_option = max(self.active_option - 1, 0)
        elif key == "Enter" and self.show_options and matches:
            return NewTicketState.choose_customer(matches[min(self.active_option, len(matches) - 1)].id)

    # attachments ---------------------------------------------------------------

    @rx.event
    def files_rejected(self, count: int):
        """The drop zone refused files: only size is restricted, so they are too large."""
        if count:
            self.file_error = "File is too large (max 5 MB)"

    @rx.event
    def clear_file_error(self):
        self.file_error = ""

    # create --------------------------------------------------------------------

    def _validate(self) -> bool:
        subject, email = self.subject.strip(), self.contact_email.strip()
        self.subject_error = ("" if 3 <= len(subject) <= 120
                              else "Subject must be between 3 and 120 characters")
        self.email_error = "" if EMAIL_RE.match(email) else "Enter a valid email address"
        self.customer_error = "" if self.customer_id else "Choose a customer"
        return not (self.subject_error or self.email_error or self.customer_error or self.file_error)

    @rx.event
    def start_creating(self):
        """Shows the button spinner while the files upload."""
        self.creating = True

    @rx.event
    async def create(self, files: list[rx.UploadFile]):
        """Upload handler: the form fields are already in the state, the files arrive here."""
        self.creating = False
        if not self._authenticate() or not self._validate():
            return
        attachments = []
        for f in files:
            data = await f.read()
            if len(data) > MAX_UPLOAD:
                self.file_error = "File is too large (max 5 MB)"
                return
            name = os.path.basename(f.filename or f.name or "file")
            attachments.append((name, f.content_type or "application/octet-stream", data))
        _purge_trash()
        tid = db.create_ticket(self.subject.strip(), self.description.strip(), self.customer_id,
                               self.contact_email.strip(), self.priority, attachments,
                               reserved=set(TRASH))
        live.bump()
        self.open = False
        self._reset_form()
        if self.router.url.path.startswith("/board"):
            params = {"q": self.search} if self.search else {}
            target = "/board?" + urlencode({**params, "ticket": tid})
        else:
            tickets = await self.get_state(ListState)
            tickets._reload(keep=True)
            target = tickets._query_url()
            target += ("&" if "?" in target else "?") + f"ticket={tid}"
        return [rx.clear_selected_files("new-ticket"), rx.redirect(target),
                rx.toast.success("Ticket created")]


# ── board ──────────────────────────────────────────────────────────────────


class BoardState(AppState):
    columns: list[Column] = []
    dragging: int = 0
    drop_target: str = ""
    loaded: bool = False
    ticket_href: str = "/board?ticket="

    def _url(self) -> str:
        params = {"q": self.search} if self.search else {}
        panel_id = self.router.url.query_parameters.get("ticket", "")
        if panel_id:
            params["ticket"] = panel_id
        return "/board" + ("?" + urlencode(params) if params else "")

    def _load(self) -> None:
        columns = []
        for status in db.STATUSES:
            total, rows = db.board_column(status, self.search)
            columns.append(Column(
                status=status, total=f"{total:,}",
                more=f"+{total - len(rows):,} more" if total > len(rows) else "",
                cards=[Card(r["id"], r["subject"], r["customer"], r["priority"],
                            person(r["assignee_id"], r["assignee"])) for r in rows]))
        self.columns = columns
        self.ticket_href = "/board?" + (urlencode({"q": self.search}) + "&" if self.search else "") + "ticket="
        self.loaded = True

    @rx.event
    async def on_load(self):
        if not self._authenticate():
            return rx.redirect("/login")
        self.menu_open = False
        await self._enter(BoardState)
        params = self.router.url.query_parameters
        self.search = params.get("q", "")
        self._refresh_counts()
        self._load()
        (await self.get_state(PanelState))._show(int_param(params.get("ticket", "")))

    @rx.event
    def start_drag(self, tid: int):
        self.dragging = tid

    @rx.event
    def drag_enter(self, status: str):
        self.drop_target = status

    @rx.event
    def drag_end(self):
        self.dragging, self.drop_target = 0, ""

    @rx.event
    async def drop(self, status: str):
        tid, self.dragging, self.drop_target = self.dragging, 0, ""
        if tid:
            await self._move(tid, status)

    @rx.event
    async def move(self, tid: int, status: str):
        await self._move(tid, status)

    async def _move(self, tid: int, status: str) -> None:
        if status not in db.STATUSES:
            return
        if db.update_ticket(tid, self.user_id, {"status": status}):
            live.bump()
        self._load()
        self._refresh_counts()
        panel = await self.get_state(PanelState)
        if panel.ticket_id == tid:
            panel._load(tid, keep_drafts=True)


# ── dashboard ──────────────────────────────────────────────────────────────


class DashboardState(AppState):
    days: int = 30
    open_count: str = "0"
    urgent_count: str = "0"
    today_count: str = "0"
    today_trend: str = ""
    resolved_count: str = "0"
    resolved_trend: str = ""
    by_status: list[dict[str, Any]] = []
    per_day: list[dict[str, Any]] = []
    top: list[TopCustomer] = []
    loaded: bool = False

    @rx.var
    def per_day_title(self) -> str:
        return f"Tickets created per day (last {self.days} days)"

    @staticmethod
    def _trend(now: int, before: int) -> str:
        if before == 0:
            return ""
        pct = round(100 * (now - before) / before)
        return f"{pct:+d}%"

    def _load(self) -> None:
        d = db.dashboard(self.days)
        t = d["tiles"]
        self.open_count, self.urgent_count = f"{t['open']:,}", f"{t['urgent']:,}"
        self.today_count = f"{t['today']:,}"
        self.today_trend = self._trend(t["today"], t["yesterday"])
        self.resolved_count = f"{t['resolved_week']:,}"
        self.resolved_trend = self._trend(t["resolved_week"], t["resolved_prev_week"])
        self.by_status = [{"status": s.capitalize(), "tickets": n, "fill": f"var(--{fmt.STATUS_COLOR[s]}-9)"}
                          for s, n in d["by_status"].items()]
        self.per_day = d["series"]
        self.top = [TopCustomer(r["name"], r["company"], r["n"]) for r in d["top"]]
        self.loaded = True

    @rx.event
    async def on_load(self):
        if not self._authenticate():
            return rx.redirect("/login")
        self.menu_open = False
        await self._enter(DashboardState)
        self._refresh_counts()
        self._load()

    @rx.event
    def set_days(self, days: int):
        self.days = days if days in (7, 30, 90) else 30
        self._load()
