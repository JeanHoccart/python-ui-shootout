"""The result tables of RESULTS.md, generated from results/ — never typed by hand.

    python3 harness/report_tables.py > results/tables.md
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

#: One entry per framework, in the order of the tables.
APPS = {
    "bretzel": "Bretzel",
    "fasthtml": "FastHTML",
    "fastapi-htmx": "FastAPI + HTMX",
    "fastapi-react": "FastAPI + React",
    "nicegui": "NiceGUI",
    "reflex": "Reflex",
    "dash": "Dash",
    "streamlit": "Streamlit",
}

STEPS = [
    ("cold_open", "First visit (sign in → list)"),
    ("load_list", "Reload the list"),
    ("search", "Search as you type"),
    ("open_ticket", "Open a ticket"),
    ("change_status", "Change a status"),
    ("typing_counter", "Live character counter"),
]
PROFILES = [("local", "same machine"), ("wifi", "good Wi-Fi, 20 ms"),
            ("4g", "4G, 150 ms"), ("bad", "bad network, 300 ms")]




def _load(name: str) -> dict:
    return json.loads((RESULTS / "measure" / f"{name}.json").read_text())


def _tests(name: str) -> str:
    lines = (RESULTS / "verify" / f"{name}.txt").read_text().strip().splitlines()
    last = lines[-1]
    passed = int(last.split(" passed")[0].split()[-1])
    failed = int(last.split(" failed")[0].split()[-1]) if " failed" in last else 0
    return f"{passed}/{passed + failed}"


def _kb(n: float) -> str:
    return f"{n / 1000:,.1f} KB" if n < 1_000_000 else f"{n / 1e6:,.2f} MB"


def _ms(n: float) -> str:
    return f"{n / 1000:.2f} s" if n >= 1000 else f"{n:,.0f} ms"


def overview() -> str:
    static = json.loads((RESULTS / "static.json").read_text())
    rows = ["| | Tests passed | Lines (Python / JS / CSS / templates) | Files | Packages "
            "| Installed size | Build step | Start-up | Memory idle | Memory, 20 users |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for key, label in APPS.items():
        s, m = static[key], _load(key)
        lines = s["lines"]
        size = s["venv_bytes"] + s["node_modules_bytes"]
        rows.append(
            f"| {label} | {_tests(key)} | {s['lines_total']:,} ({lines['python']:,} / {lines['js']:,}"
            f" / {lines['css']:,} / {lines['templates']:,}) | {s['files']} | {s['python_packages']}"
            f" | {size / 1e6:,.0f} MB | {'yes' if s['has_build_step'] else 'no'}"
            f" | {m['startup_s']:.1f} s | {m['rss_idle_mb']} MB | {m['rss_20_users_mb']} MB |")
    return "\n".join(rows)


def interactions(profile: str) -> str:
    head = "| | " + " | ".join(label for _, label in STEPS) + " | Traffic at rest (10 s) |"
    rows = [head, "|---" * (len(STEPS) + 2) + "|"]
    for key, label in APPS.items():
        p = _load(key)["profiles"][profile]
        cells = [f"{_ms(p[s]['ms'])} · {_kb(p[s]['bytes'])}" for s, _ in STEPS]
        rows.append(f"| {label} | " + " | ".join(cells) + f" | {_kb(p['idle_bytes_10s'])} |")
    return "\n".join(rows)


def main() -> None:
    print("### At a glance\n")
    print(overview())
    for profile, label in PROFILES:
        print(f"\n### Interactions — {label}\n")
        print("Median time until the result is on screen · bytes exchanged.\n")
        print(interactions(profile))


if __name__ == "__main__":
    main()
