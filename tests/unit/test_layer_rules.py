"""ADR 0004 section 1 enforcement: reject direct forbidden calls per layer (static AST).

The check is static: it catches direct calls and ``from``-imports, not indirect routes.
Review remains the backstop. The allowlist holds ONLY remaining known violations, each tagged
with the PR that removes it; a stale entry (no longer violated) also fails.
"""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "vtrim"

L1_PKGS = ("device", "electrostatics", "ferroelectric", "compact", "calibration", "reliability",
           "analysis", "core")  # fmt: skip
L1_RULES = {
    "open", "path_io", "np.save/load", "os.environ", "os.getenv", "subprocess", "shutil.which",
    "time.time", "datetime.now", "os.urandom", "host",
}  # fmt: skip
L2_RULES = {"os.environ", "os.getenv", "shutil.which", "host"}

# (path relative to src/vtrim, rule) -> (max allowed occurrences, fixing PR).
# Remaining known violations only; a new occurrence in a listed file fails too.
ALLOWLIST: dict[tuple[str, str], tuple[int, str]] = {
    ("circuit/ngspice.py", "shutil.which"): (1, "Phase 3 PR 2 (SimulatorRuntime injection)"),
    ("core/config.py", "path_io"): (4, "Phase 3 PR 2 (schema/YAML/hash loading moves to L3)"),
    ("core/results.py", "datetime.now"): (1, "Phase 3 PR 2 (created_utc injected by the runner)"),
}

_PATH_IO = {"read_text", "write_text", "read_bytes", "write_bytes", "open"}
_DEFAULT_ALIASES = {"np": "numpy"}
_EXACT = {
    "os.environ": "os.environ", "os.environb": "os.environ", "os.putenv": "os.environ",
    "os.getenv": "os.getenv", "os.urandom": "os.urandom", "shutil.which": "shutil.which",
    "time.time": "time.time", "time.time_ns": "time.time",
    "datetime.datetime.now": "datetime.now", "datetime.datetime.utcnow": "datetime.now",
    "datetime.datetime.today": "datetime.now", "datetime.date.today": "datetime.now",
    "socket.gethostname": "host", "socket.getfqdn": "host", "platform.node": "host",
    "os.uname": "host", "numpy.load": "np.save/load", "numpy.loadtxt": "np.save/load",
    "numpy.genfromtxt": "np.save/load", "numpy.fromfile": "np.save/load",
    "numpy.memmap": "np.save/load",
}  # fmt: skip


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


def _rule(canonical: str | None) -> str | None:
    if canonical is None:
        return None
    if canonical == "subprocess" or canonical.startswith("subprocess."):
        return "subprocess"
    if canonical.startswith("numpy.save"):
        return "np.save/load"
    return _EXACT.get(canonical)


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Local name -> canonical dotted name, from every import in the module."""
    out = dict(_DEFAULT_ALIASES)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for a in node.names:
                out[a.asname or a.name] = f"{node.module}.{a.name}"
    return out


def _dotted(node: ast.AST, aliases: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value, aliases)
        return f"{base}.{node.attr}" if base else None
    return None


def violations(tree: ast.AST) -> Counter[str]:
    """Occurrences of each forbidden rule used directly in ``tree`` (aliases resolved)."""
    aliases = _aliases(tree)
    found: Counter[str] = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update("subprocess" for a in node.names if a.name.split(".")[0] == "subprocess")
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for a in node.names:  # `from x import forbidden` counts at the import
                r = _rule(f"{node.module}.{a.name}") or _rule(node.module)
                if r:
                    found[r] += 1
        elif isinstance(node, ast.Name) and node.id == "open" and isinstance(node.ctx, ast.Load):
            if "open" not in aliases:
                found["open"] += 1
        elif isinstance(node, ast.Attribute):
            if node.attr in _PATH_IO:
                found["path_io"] += 1
            r = _rule(_dotted(node, aliases))
            if r:
                found[r] += 1
    return found


def _check(layer: str, rules: set[str]) -> dict[tuple[str, str], int]:
    hits: dict[tuple[str, str], int] = {}
    for f in _layer_files()[layer]:
        rel = f.relative_to(SRC).as_posix()
        for rule, n in violations(ast.parse(f.read_text(encoding="utf-8"))).items():
            if rule in rules:
                hits[(rel, rule)] = n
    return hits


@pytest.mark.parametrize(("layer", "rules"), [("L1", L1_RULES), ("L2", L2_RULES)])
def test_no_unlisted_forbidden_calls(layer: str, rules: set[str]) -> None:
    hits = _check(layer, rules)
    over = sorted((k, n) for k, n in hits.items() if n > ALLOWLIST.get(k, (0, ""))[0])
    assert not over, f"{layer} forbidden calls (fix or tag in ALLOWLIST with a PR): {over}"


def test_allowlist_has_no_stale_entries() -> None:
    hits = _check("L1", L1_RULES) | _check("L2", L2_RULES)
    stale = sorted(k for k in ALLOWLIST if k not in hits)
    assert not stale, f"allowlist entries no longer violated, remove them: {stale}"
    loose = sorted(k for k, (n, _) in ALLOWLIST.items() if n > hits.get(k, 0))
    assert not loose, f"allowlist counts above actual occurrences, tighten them: {loose}"
    assert all(pr.startswith("Phase 3 PR") for _, pr in ALLOWLIST.values())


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
        ("import numpy as xp\nxp.save('a', 1)", "np.save/load"),
        ("import numpy as xp\nxp.savez_compressed('a')", "np.save/load"),
        ("from numpy import save", "np.save/load"),
        ("from numpy import load as ld", "np.save/load"),
        ("import os\nos.environ['A']", "os.environ"),
        ("import os as _os\n_os.environ['A']", "os.environ"),
        ("import os\nos.getenv('A')", "os.getenv"),
        ("import os as o\no.getenv('A')", "os.getenv"),
        ("from os import environ", "os.environ"),
        ("from os import getenv as g", "os.getenv"),
        ("import subprocess", "subprocess"),
        ("import subprocess as sp", "subprocess"),
        ("from subprocess import run", "subprocess"),
        ("import shutil\nshutil.which('x')", "shutil.which"),
        ("import shutil as sh\nsh.which('x')", "shutil.which"),
        ("from shutil import which", "shutil.which"),
        ("import time\ntime.time()", "time.time"),
        ("import time as t\nt.time()", "time.time"),
        ("from time import time as now", "time.time"),
        ("import datetime\ndatetime.datetime.now()", "datetime.now"),
        ("import datetime as d\nd.datetime.now()", "datetime.now"),
        ("from datetime import datetime\ndatetime.now()", "datetime.now"),
        ("from datetime import datetime as dt\ndt.now()", "datetime.now"),
        ("from datetime import date\ndate.today()", "datetime.now"),
        ("import os\nos.urandom(3)", "os.urandom"),
        ("import os as o\no.urandom(3)", "os.urandom"),
        ("import socket\nsocket.gethostname()", "host"),
        ("import socket as s\ns.gethostname()", "host"),
        ("import platform\nplatform.node()", "host"),
        ("import platform as pf\npf.node()", "host"),
        ("import os\nos.uname()", "host"),
        ("from os import uname", "host"),
    ],
)
def test_detector_catches_each_forbidden_call(src: str, rule: str) -> None:
    assert violations(ast.parse(src))[rule] >= 1


def test_detector_ignores_clean_code() -> None:
    clean = "import numpy as np\nimport os\nx = np.exp(1.0)\ny = os.path.join('a', 'b')\n"
    assert not violations(ast.parse(clean))
