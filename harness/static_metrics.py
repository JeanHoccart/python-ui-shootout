"""Static metrics of each implementation: code written by hand, dependencies, build.

    python3 harness/static_metrics.py > results/static.json

Counts the lines of code written for the app: not blank, not a comment, not a
Python docstring. Excluded:
virtualenvs, node_modules, build output, scratch, data, screenshots, lock
files, and vendored third-party files (paths containing 'vendor' or files
named *.min.*).
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPS = ["streamlit", "nicegui", "reflex", "fasthtml", "dash", "fastapi-htmx", "bretzel",
        "fastapi-react"]
SKIP_DIRS = {".venv", "node_modules", ".web", ".reflex", ".bretzel", ".scratch", ".data",
             "screenshots", "dist", "build", "__pycache__", ".pytest_cache", "tests",
             ".states", "assets_build"}
KINDS = {".py": "python", ".js": "js", ".jsx": "js", ".ts": "js", ".tsx": "js", ".mjs": "js",
         ".css": "css", ".html": "templates", ".jinja": "templates", ".j2": "templates"}
COMMENT = {"python": ("#",), "js": ("//", "/*", "*"), "css": ("/*", "*"), "templates": ("{#",)}


def docstring_lines(source: str) -> set[int]:
    """Line numbers (1-based) of the module, class and function docstrings."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                out.update(range(body[0].lineno, body[0].end_lineno + 1))
    return out


def counted_lines(path: Path, kind: str) -> set[int]:
    """The line numbers that count as code: not blank, not a comment, not
    a docstring. Explanations are not code, whichever app writes more."""
    source = path.read_text(errors="ignore")
    skip = docstring_lines(source) if kind == "python" else set()
    return {i for i, line in enumerate(source.splitlines(), 1)
            if (s := line.strip()) and not s.startswith(COMMENT[kind]) and i not in skip}


def count_lines(path: Path, kind: str) -> int:
    return len(counted_lines(path, kind))


def du(path: Path) -> int:
    if not path.exists():
        return 0
    out = subprocess.run(["du", "-sb", "--exclude=__pycache__", str(path)], capture_output=True, text=True).stdout
    return int(out.split()[0]) if out else 0


def source_files(app: Path) -> list[tuple[Path, str]]:
    """The files written for the app, with their kind: what is counted.

    The skipped directories are pruned, not filtered afterwards: walking
    into node_modules and .venv took seconds."""
    out = []
    for here, dirs, names in os.walk(app):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            p = Path(here) / name
            rel = p.relative_to(app)
            if "vendor" in str(rel).lower() or ".min." in p.name:
                continue
            kind = KINDS.get(p.suffix)
            if kind:
                out.append((p, kind))
    return sorted(out)


def main() -> None:
    result = {}
    for fw in APPS:
        app = ROOT / "apps" / fw
        lines = {"python": 0, "js": 0, "css": 0, "templates": 0}
        files = 0
        for p, kind in source_files(app):
            lines[kind] += count_lines(p, kind)
            files += 1
        site = next((app / ".venv" / "lib").glob("python*/site-packages"), None)
        py_packages = len(list(site.glob("*.dist-info"))) if site else 0
        result[fw] = {
            "lines": lines,
            "lines_total": sum(lines.values()),
            "files": files,
            "python_packages": py_packages,
            "venv_bytes": du(app / ".venv"),
            "node_modules_bytes": du(app / "node_modules") + du(app / "frontend" / "node_modules")
            + du(app / ".web" / "node_modules") + du(app / ".reflex"),
            "has_build_step": (app / "build.sh").exists(),
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
