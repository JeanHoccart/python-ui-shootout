"""The two short tables of the article, from the same data as report_tables.py.

    python3 harness/article_tables.py
"""

from __future__ import annotations

import json

from report_tables import APPS, RESULTS, _kb, _load, _ms


def left_with() -> str:
    static = json.loads((RESULTS / "static.json").read_text())
    rows = []
    for key, label in APPS.items():
        s, m = static[key], _load(key)
        n = s["lines"]
        local = m["profiles"]["local"]
        rows.append((s["lines_total"], (
            f"| {label} | {s['lines_total']:,} ({n['python']:,} / {n['js']:,} / {n['css']:,} / "
            f"{n['templates']:,}) | {_kb(local['cold_open']['bytes'])} | "
            f"{_kb(local['idle_bytes_10s'])} | {m['rss_20_users_mb']} MB |")))
    head = ("| | Lines written (Python / JS / CSS / templates) | First visit | Traffic at rest "
            "(10 s) | Memory, 20 users |\n|---|---|---|---|---|")
    return "\n".join([head, *(row for _, row in sorted(rows))])


def feels() -> str:
    rows = []
    for key, label in APPS.items():
        p = _load(key)["profiles"]
        cells = " | ".join(f"{_ms(p['local'][s]['ms'])} / {_ms(p['bad'][s]['ms'])}"
                           for s in ("change_status", "open_ticket", "search", "cold_open"))
        rows.append((p["local"]["change_status"]["ms"], f"| {label} | {cells} |"))
    head = ("| | Change a status | Open a ticket | Search as you type | First visit |\n"
            "|---|---|---|---|---|")
    return "\n".join([head, *(row for _, row in sorted(rows))])


if __name__ == "__main__":
    print(left_with(), feels(), sep="\n\n")
