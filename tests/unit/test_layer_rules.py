"""ADR 0004 section 1 enforcement: reject direct forbidden calls per layer (static AST).

The check is static: it catches direct calls and ``from``-imports, not indirect routes.
Review remains the backstop. The allowlist holds ONLY remaining known violations, each tagged
with the PR that removes it; a stale entry (no longer violated) also fails.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "vtrim"

L1_PKGS = ("device", "electrostatics", "ferroelectric", "compact", "calibration", "reliability",
           "analysis", "core")  # fmt: skip
L1_RULES = {
    "open", "path_io", "np.save/load", "os.environ", "os.getenv", "subprocess", "shutil.which",
    "time.time", "datetime.now", "os.urandom",
}  # fmt: skip
L2_RULES = {"os.environ", "os.getenv", "shutil.which"}

# (path relative to src/vtrim, rule) -> fixing PR. Remaining known violations only.
ALLOWLIST: dict[tuple[str, str], str] = {
    ("circuit/ngspice.py", "shutil.which"): "Phase 3 PR 2 (SimulatorRuntime injection)",
    ("core/config.py", "path_io"): "Phase 3 PR 2 (schema/YAML/hash loading moves to L3)",
    ("core/results.py", "datetime.now"): "Phase 3 PR 2 (created_utc injected by the runner)",
}

_PATH_IO = {"read_text", "write_text", "read_bytes", "write_bytes", "open"}


def _layer_files() -> dict[str, list[Path]]:
    l1: list[Path] = []
    for pkg in L1_PKGS:
        for f in sorted((SRC / pkg).rglob("*.py")):
            if pkg == "electrostatics" and "backends" in f.relative_to(SRC / pkg).parts[:1]:
                continue
            l1.append(f)
    l2 = sorted((SRC / "circuit").rglob("*.py")) + sorted(
        (SRC / "electrostatics" / "backends").rglob("*.py")
    )
    return {"L1": l1, "L2": l2}


def violations(tree: ast.AST) -> set[str]:
    """Names of forbidden rules directly used in ``tree``."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name.split(".")[0] == "subprocess" for a in node.names):
                found.add("subprocess")
        elif isinstance(node, ast.ImportFrom) and node.module:
            mod = node.module.split(".")[0]
            names = {a.name for a in node.names}
            if mod == "subprocess":
                found.add("subprocess")
            if mod == "os":
                found |= {"os.environ" for n in names if n in {"environ", "environb"}}
                found |= {"os.getenv" for n in names if n == "getenv"}
                found |= {"os.urandom" for n in names if n == "urandom"}
            if mod == "shutil" and "which" in names:
                found.add("shutil.which")
            if mod == "time" and names & {"time", "time_ns"}:
                found.add("time.time")
        elif isinstance(node, ast.Name) and node.id == "open" and isinstance(node.ctx, ast.Load):
            found.add("open")
        elif isinstance(node, ast.Attribute):
            base = node.value.id if isinstance(node.value, ast.Name) else None
            tail = node.value.attr if isinstance(node.value, ast.Attribute) else None
            if node.attr in _PATH_IO:
                found.add("path_io")
            if base in {"np", "numpy"} and (node.attr.startswith("save") or node.attr in {
                "load", "loadtxt", "genfromtxt", "fromfile", "memmap"}):  # fmt: skip
                found.add("np.save/load")
            if base == "os" and node.attr in {"environ", "environb", "putenv"}:
                found.add("os.environ")
            if base == "os" and node.attr == "getenv":
                found.add("os.getenv")
            if base == "os" and node.attr == "urandom":
                found.add("os.urandom")
            if base == "subprocess":
                found.add("subprocess")
            if base == "shutil" and node.attr == "which":
                found.add("shutil.which")
            if base == "time" and node.attr in {"time", "time_ns"}:
                found.add("time.time")
            if node.attr in {"now", "utcnow"} and (base == "datetime" or tail == "datetime"):
                found.add("datetime.now")
    return found


def _check(layer: str, rules: set[str]) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    hits: set[tuple[str, str]] = set()
    for f in _layer_files()[layer]:
        rel = f.relative_to(SRC).as_posix()
        for rule in violations(ast.parse(f.read_text(encoding="utf-8"))) & rules:
            hits.add((rel, rule))
    return hits, set()


@pytest.mark.parametrize(("layer", "rules"), [("L1", L1_RULES), ("L2", L2_RULES)])
def test_no_unlisted_forbidden_calls(layer: str, rules: set[str]) -> None:
    hits, _ = _check(layer, rules)
    unlisted = sorted(h for h in hits if h not in ALLOWLIST)
    assert not unlisted, f"{layer} forbidden calls (fix or tag in ALLOWLIST with a PR): {unlisted}"


def test_allowlist_has_no_stale_entries() -> None:
    hits = _check("L1", L1_RULES)[0] | _check("L2", L2_RULES)[0]
    stale = sorted(k for k in ALLOWLIST if k not in hits)
    assert not stale, f"allowlist entries no longer violated, remove them: {stale}"
    assert all(v.startswith("Phase 3 PR") for v in ALLOWLIST.values())


def test_core_clean_except_tagged_entries() -> None:
    """core/results.py no longer does I/O; the only core entries are the tagged ones above."""
    core = {k for k in ALLOWLIST if k[0].startswith("core/")}
    assert core == {("core/config.py", "path_io"), ("core/results.py", "datetime.now")}


@pytest.mark.parametrize(
    ("src", "rule"),
    [
        ("open('f')", "open"),
        ("p.read_text()", "path_io"),
        ("p.write_bytes(b'')", "path_io"),
        ("np.save('a', x)", "np.save/load"),
        ("numpy.load('a')", "np.save/load"),
        ("import os\nos.environ['A']", "os.environ"),
        ("import os\nos.getenv('A')", "os.getenv"),
        ("from os import environ", "os.environ"),
        ("import subprocess", "subprocess"),
        ("import shutil\nshutil.which('x')", "shutil.which"),
        ("from shutil import which", "shutil.which"),
        ("import time\ntime.time()", "time.time"),
        ("import datetime\ndatetime.datetime.now()", "datetime.now"),
        ("from datetime import datetime\ndatetime.now()", "datetime.now"),
        ("import os\nos.urandom(3)", "os.urandom"),
    ],
)
def test_detector_catches_each_forbidden_call(src: str, rule: str) -> None:
    assert rule in violations(ast.parse(src))


def test_detector_ignores_clean_code() -> None:
    assert not violations(ast.parse("import numpy as np\nx = np.exp(1.0)\n"))
