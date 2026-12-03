"""Runtime measurements of one implementation.

    cd acceptance && uv run --with psutil python ../harness/measure.py bretzel

The app runs on an internal port (88xx); a TCP proxy listens on its public
port (87xx, so URLs baked into a build keep working) and adds the network
profile's round-trip delay in both directions, for every protocol alike
(HTTP, SSE, WebSocket). The proxy also counts the bytes exchanged.

Writes results/measure/<fw>.json.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "acceptance"))

PUBLIC = {"streamlit": 8701, "nicegui": 8702, "reflex": 8703, "fasthtml": 8704, "dash": 8705,
          "fastapi-htmx": 8706, "bretzel": 8707, "fastapi-react": 8708}
PROFILES = {"local": 0, "wifi": 20, "4g": 150, "bad": 300}  # round-trip ms added
HOST = os.environ.get("SHOOTOUT_HOST", "127.0.0.1")  # the address a remote visitor (and Reflex's build) uses
REPEAT = int(os.environ.get("SHOOTOUT_REPEAT", "3"))  # 3 while iterating, more to publish
# One distinct set of terms per profile: a term is never searched twice in a run.
SEARCH_TERMS = [["printer", "vpn", "laptop"], ["monitor", "badge", "payroll"],
                ["firewall", "toner", "wi-fi"], ["docking", "invoice", "projector"]]


# ── delaying, counting TCP proxy ──────────────────────────────────────────

class Proxy:
    def __init__(self, listen: int, target: int):
        self.listen, self.target = listen, target
        self.delay = 0.0  # one-way seconds
        self.bytes_up = self.bytes_down = 0
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        server = self.loop.run_until_complete(
            asyncio.start_server(self._client, "0.0.0.0", self.listen, reuse_address=True))
        self.server = server
        self.loop.run_forever()

    async def _pipe(self, reader, writer, up: bool):
        queue: asyncio.Queue = asyncio.Queue()

        async def pump():
            while True:
                due, data = await queue.get()
                if data is None:
                    break
                wait = due - self.loop.time()
                if wait > 0:
                    await asyncio.sleep(wait)
                writer.write(data)
                try:
                    await writer.drain()
                except ConnectionError:
                    break
            try:
                writer.close()
            except Exception:
                pass

        task = asyncio.create_task(pump())
        try:
            while data := await reader.read(65536):
                if up:
                    self.bytes_up += len(data)
                else:
                    self.bytes_down += len(data)
                await queue.put((self.loop.time() + self.delay, data))
        except ConnectionError:
            pass
        await queue.put((0, None))
        await task

    async def _client(self, creader, cwriter):
        try:
            sreader, swriter = await asyncio.open_connection("127.0.0.1", self.target)
        except OSError:
            cwriter.close()
            return
        await asyncio.gather(self._pipe(creader, swriter, True), self._pipe(sreader, cwriter, False))

    def counted(self) -> int:
        return self.bytes_up + self.bytes_down


# ── server process ────────────────────────────────────────────────────────

def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def tree_rss(port: int) -> int:
    pid = next((c.pid for c in psutil.net_connections("tcp")
                if c.laddr and c.laddr.port == port and c.status == "LISTEN" and c.pid), None)
    if pid is None:
        return 0
    proc = psutil.Process(pid)
    # Climb to the process started by run.sh (uv/granian/gunicorn parents count too).
    while proc.parent() and "python-ui-shootout/apps" in " ".join(proc.parent().cmdline()):
        proc = proc.parent()
    procs = [proc] + proc.children(recursive=True)
    return sum(p.memory_info().rss for p in procs if p.is_running())


def start_server(fw: str, port: int, db: Path) -> tuple[subprocess.Popen, float]:
    env = dict(os.environ, PORT=str(port), HELPDESK_DB=str(db))
    t0 = time.monotonic()
    proc = subprocess.Popen(["./run.sh"], cwd=ROOT / "apps" / fw, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    while not port_open(port):
        if time.monotonic() - t0 > 180:
            raise RuntimeError(f"{fw} did not start")
        time.sleep(0.1)
    # Listening is not ready: wait for the login page to answer.
    import urllib.request
    while True:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/login", timeout=5)
            break
        except Exception:
            if time.monotonic() - t0 > 180:
                raise
            time.sleep(0.1)
    return proc, time.monotonic() - t0


# ── interactions ──────────────────────────────────────────────────────────
#
# End conditions are checked in the page on every animation frame
# (wait_for_function, polling="raf"), not with expect(): expect() retries
# after 100, 250, 500 and 1000 ms, which rounds every timing up to those steps.

def wait_text(page, pattern: str, count: int = 1, timeout: int = 60_000) -> None:
    """Wait until the page's text contains `pattern` (a JS regex) `count` times."""
    page.wait_for_function(
        """([src, n]) => {
            const re = new RegExp(src, "g");
            return (((document.body && document.body.textContent) || "").match(re) || []).length >= n;
        }""",
        arg=[pattern, count], polling="raf", timeout=timeout)


def text_count(page, pattern: str) -> int:
    return page.evaluate("""(src) => (((document.body && document.body.textContent) || "")
        .match(new RegExp(src, "g")) || []).length""", pattern)


def wait_heading(page, tid: int, timeout: int = 60_000) -> None:
    page.wait_for_function(
        """(prefix) => [...document.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]')]
            .some(h => (h.textContent || "").trim().startsWith(prefix))""",
        arg=f"#{tid} ", polling="raf", timeout=timeout)


COUNT_RE = r"(^|[^\d,])[\d,]+\s+tickets?"


def count_re(n: int) -> str:
    return rf"(^|[^\d,]){n:,}\s+tickets?"

def timed(proxy: Proxy, action, done) -> dict:
    b0 = proxy.counted()
    t0 = time.perf_counter()
    action()
    done()
    ms = (time.perf_counter() - t0) * 1000
    return {"ms": round(ms), "bytes": proxy.counted() - b0}


def median(samples: list[dict]) -> dict:
    return {"ms": round(statistics.median(s["ms"] for s in samples)),
            "bytes": round(statistics.median(s["bytes"] for s in samples))}


def close_panel(page) -> None:
    import conftest as c
    from playwright.sync_api import expect
    heading = page.get_by_role("heading", name=c.TICKET_HEADING)
    if not heading.count():
        return
    page.keyboard.press("Escape")
    try:
        expect(heading).to_have_count(0, timeout=3_000)
    except AssertionError:
        c.control(page, "Close panel").click()
        expect(heading).to_have_count(0, timeout=10_000)


def commit_choice(scope, label: str, value: str) -> float:
    """Pick ``value`` and return the instant of the gesture that COMMITS it.

    A native ``<select>`` commits in one gesture; a custom one takes two —
    open the list, then click the option — and the first is only showing a
    menu. Timing from the first click charged the opening (and its
    animation, ~120 ms) to Bretzel, NiceGUI, Dash and Streamlit, and not to
    the others: a bias of the bench, not of the framework (noted
    2026-10-26, fixed 2026-11-11). The clock now starts at the commit, for
    all eight alike."""
    import conftest as c
    from playwright.sync_api import expect
    ctrl = c.labelled(scope, label)
    expect(ctrl).to_be_visible()
    if ctrl.evaluate("el => el.tagName.toLowerCase()") == "select":
        t0 = time.perf_counter()
        ctrl.select_option(label=value)
        return t0
    ctrl.click()
    option = c.option(c.page_of(scope), value)
    # A trial click waits for what a real one waits for — visible, stable
    # (the menu's animation over), enabled — and clicks nothing.
    option.click(trial=True)
    t0 = time.perf_counter()
    option.click()
    return t0


def row_link(page, tid: int):
    return page.get_by_role("row").filter(has_text=f"#{tid}").first.get_by_role("link").first


def measure_search(page, proxy: Proxy, db, out: dict) -> None:
    import conftest as c
    # 2. Search as you type: a new term each time, so no client cache can answer.
    samples = []
    for term in SEARCH_TERMS[profile_index(proxy)]:
        expected = c.db_count(db, f"lower(t.subject) LIKE '%{term}%' OR lower(c.name) LIKE '%{term}%'")
        c.search(page, "")
        c.expect_count(page, c.db_count(db))
        samples.append(timed(proxy, lambda term=term: c.search(page, term),
                             lambda expected=expected: wait_text(page, count_re(expected))))
    c.search(page, "")
    c.expect_count(page, c.db_count(db))
    out["search"] = median(samples)



def profile_index(proxy: Proxy) -> int:
    return sorted(PROFILES.values()).index(round(proxy.delay * 2000))


def measure_profile(page, proxy: Proxy, db, only: set[str] | None = None) -> dict:
    import conftest as c
    from playwright.sync_api import expect

    out = {}
    if only == {"search"}:
        page.goto(f"{c.BASE_URL}/tickets")
        expect(c.result_count_locator(page)).to_be_visible(timeout=60_000)
        measure_search(page, proxy, db, out)
        return out
    # 0. A new visitor: empty cache, sign in, see the list. If the click on
    # "Sign in" changes nothing for 5 s (a page that ignores input until its
    # socket is up, seen with NiceGUI on 4G), click again, as a person
    # would, and count it: the time keeps the wait.
    samples, retries = [], 0
    for _ in range(REPEAT):
        ctx = page.context.browser.new_context(viewport={"width": 1440, "height": 900})
        fresh = ctx.new_page()

        def signed_in(fresh=fresh) -> None:
            nonlocal retries
            for attempt in range(3):
                try:
                    fresh.wait_for_url(lambda u: "/login" not in u, wait_until="commit",
                                       timeout=5_000 if attempt < 2 else 60_000)
                    break
                except Exception:
                    retries += 1
                    fresh.get_by_role("button", name="Sign in").click()
            wait_text(fresh, COUNT_RE)

        samples.append(timed(proxy, lambda fresh=fresh: c.login(fresh, "agent"), signed_in))
        ctx.close()
    out["cold_open"] = median(samples)
    if retries:
        out["cold_open"]["sign_in_retries"] = retries

    # 1. Load the list again (signed in, browser cache warm).
    samples = []
    for _ in range(REPEAT):
        samples.append(timed(proxy, lambda: page.goto(f"{c.BASE_URL}/tickets", wait_until="commit"),
                             lambda: wait_text(page, COUNT_RE)))
        page.wait_for_timeout(500)
    out["load_list"] = median(samples)

    measure_search(page, proxy, db, out)

    # 3. Open a ticket in the panel.
    ids = [c.row_id(page, i) for i in range(REPEAT)]  # read while the list is full width
    samples = []
    for tid in ids:
        close_panel(page)
        samples.append(timed(proxy, row_link(page, tid).click, lambda tid=tid: wait_heading(page, tid)))
        page.wait_for_timeout(300)
    out["open_ticket"] = median(samples)

    # 4. Live counter while typing (a purely visual interaction).
    box = c.labelled(c.panel(page), "Subject")
    original = box.input_value()
    box.fill("")
    page.wait_for_timeout(800)
    samples = []
    for n in range(1, REPEAT + 1):
        samples.append(timed(proxy, lambda: box.press("x"),
                             lambda n=n: wait_text(page, rf"(^|[^\d]){n}/120")))
        page.wait_for_timeout(300)
    out["typing_counter"] = median(samples)
    box.fill(original)
    page.wait_for_timeout(500)
    close_panel(page)

    # 5. Change a status from the panel (a write). Timed until the change shows in
    # the panel's conversation; if it never shows there, until the database has it
    # (flagged as "db_only").
    samples, db_only, failed = [], 0, 0
    for tid in ids:
        close_panel(page)
        row_link(page, tid).click()
        expect(page.get_by_role("heading", name=re.compile(rf"^#{tid} "))).to_be_visible(timeout=60_000)
        old = db.execute("SELECT status FROM tickets WHERE id = ?", (tid,)).fetchone()[0]
        new = "pending" if old != "pending" else "open"
        p = c.panel(page)
        phrase = rf"changed status from {old.capitalize()} to {new.capitalize()}"
        before = text_count(page, phrase)
        b0 = proxy.counted()
        t0 = commit_choice(p, "Status", new.capitalize())
        t_db = t_ui = None
        while time.perf_counter() - t0 < 60:
            now = time.perf_counter()
            if t_db is None and db.execute("SELECT status FROM tickets WHERE id = ?",
                                           (tid,)).fetchone()[0] == new:
                t_db = now
            if text_count(page, phrase) > before:
                t_ui = now
                break
            if t_db is not None and now - t_db > 10:
                break
            page.wait_for_timeout(5)
        end = t_ui or t_db
        if end is None:  # the app never saved the change: record it, keep measuring
            failed += 1
            page.wait_for_timeout(300)
            continue
        if t_ui is None:
            db_only += 1
        samples.append({"ms": round((end - t0) * 1000), "bytes": proxy.counted() - b0})
        page.wait_for_timeout(300)
    close_panel(page)
    out["change_status"] = median(samples) if samples else {"ms": None, "bytes": None}
    if failed:
        out["change_status"]["failed"] = failed
    if db_only:
        out["change_status"]["db_only"] = db_only

    # 6. Idle traffic: what the page exchanges by itself in 10 s.
    b0 = proxy.counted()
    page.wait_for_timeout(10_000)
    out["idle_bytes_10s"] = proxy.counted() - b0
    return out


def main() -> None:
    import sqlite3

    import conftest as c
    from playwright.sync_api import sync_playwright

    fw = sys.argv[1]
    only = {"search"} if "--only=search" in sys.argv else None
    public = PUBLIC[fw]
    internal = public + 100
    db_path = ROOT / "apps" / fw / ".scratch" / "measure.db"
    subprocess.run([sys.executable, str(ROOT / "data" / "seed.py"), str(db_path)], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run(["fuser", "-k", f"{public}/tcp", f"{internal}/tcp"], capture_output=True)
    time.sleep(1)

    server, startup = start_server(fw, internal, db_path)
    proxy = Proxy(public, internal)
    time.sleep(0.5)
    c.BASE_URL = f"http://{HOST}:{public}"
    db = sqlite3.connect(db_path, timeout=10)
    result = {"framework": fw, "startup_s": round(startup, 2)}
    try:
        time.sleep(3)
        result["rss_idle_mb"] = round(tree_rss(internal) / 1e6)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            c.login(page, "admin")
            c.wait_list(page)
            result["rss_1_user_mb"] = round(tree_rss(internal) / 1e6)
            result["profiles"] = {}
            for name, rtt in PROFILES.items():
                proxy.delay = rtt / 2000
                result["profiles"][name] = measure_profile(page, proxy, db, only)
                print(fw, name, result["profiles"][name], flush=True)
            print(fw, "starting 20 users", flush=True)
            proxy.delay = 0
            if only:
                browser.close()
                raise SystemExit
            # Memory with 20 signed-in users on the list.
            # A user that cannot sign in is counted, not fatal: the
            # memory is read with whoever got in, and the count says so.
            extra, refused = [], 0
            for i in range(19):
                cx = browser.new_context()
                pg = cx.new_page()
                try:
                    c.login(pg, ["agent", "carol", "dave", "admin"][i % 4])
                    c.wait_list(pg)
                    extra.append(cx)
                except Exception:
                    refused += 1
                    cx.close()
            time.sleep(3)
            result["rss_20_users_mb"] = round(tree_rss(internal) / 1e6)
            result["users_signed_in"] = 1 + len(extra)
            if refused:
                result["users_refused"] = refused
            browser.close()
    except SystemExit:
        pass
    finally:
        db.close()
        try:
            os.killpg(server.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        subprocess.run(["fuser", "-k", f"{internal}/tcp"], capture_output=True)
    out = ROOT / "results" / "measure" / f"{fw}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if only and out.exists():  # merge the re-measured steps into the full result
        full = json.loads(out.read_text())
        for name, steps in result["profiles"].items():
            full["profiles"][name].update(steps)
        result = full
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2), flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
