"""vtrim.circuit.ngspice - batch ngspice runner and ASCII rawfile parser.

Runs ``ngspice -b`` in a run directory with a timeout and captures the deck,
stdout, stderr, return code and the ASCII rawfile. Nothing is fabricated: a
missing binary, timeout, nonconvergence or failure yields a status and no data.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from vtrim.core.interfaces import FloatArray, SimStatus

# Final-abort messages only. Intermediate "gmin stepping failed" lines that are followed by a
# successful source-stepping recovery are not failures.
_ABORTED = re.compile(
    r"simulation\(s\) aborted|transient analysis failed|timestep too small|convergence failed",
    re.IGNORECASE,
)
# Recoverable messages: nonconverged only if no success marker follows the last one.
_NO_CONVERGENCE = re.compile(r"no convergence|singular matrix|iteration limit", re.IGNORECASE)
_SUCCESS = re.compile(r"finished successfully|op finished|dc analysis finished", re.IGNORECASE)


def _nonconverged(text: str) -> bool:
    """True on a final abort, or a "no convergence" message with no success marker after it."""
    if _ABORTED.search(text):
        return True
    matches = list(_NO_CONVERGENCE.finditer(text))
    return bool(matches) and not _SUCCESS.search(text[matches[-1].end() :])


@dataclass(frozen=True)
class SimulatorRuntime:
    """How to run ngspice, injected by L3 (ADR 0004). ``None`` executable = unavailable."""

    executable: Path | None
    timeout_s: float


@dataclass(frozen=True)
class NgspiceRun:
    status: SimStatus
    vectors: dict[str, FloatArray] = field(default_factory=dict)  # lower-case names; axis first
    axis_name: str | None = None
    logs: dict[str, str] = field(default_factory=dict)  # deck, stdout, stderr, return_code, ...

    @property
    def axis(self) -> FloatArray | None:
        return self.vectors.get(self.axis_name) if self.axis_name else None


def parse_ascii_raw(text: str) -> tuple[str, dict[str, FloatArray]]:
    """Parse the first plot of an ngspice ASCII rawfile -> (axis name, vectors). Real data only."""
    head, sep, body = text.partition("Values:")
    if not sep:
        raise ValueError("rawfile has no 'Values:' section")
    nvars = npts = None
    names: list[str] = []
    in_vars = False
    for line in head.splitlines():
        s = line.strip()
        if s.startswith("Flags:") and "complex" in s.lower():
            raise ValueError("complex rawfiles are not supported")
        if s.startswith("No. Variables:"):
            nvars = int(s.split(":")[1])
        elif s.startswith("No. Points:"):
            npts = int(s.split(":")[1])
        elif s.startswith("Variables:"):
            in_vars = True
        elif in_vars and s:
            fields = s.split()
            if len(fields) < 2:
                raise ValueError("malformed rawfile variable declaration")
            names.append(fields[1].lower())
    if not nvars or not npts or len(names) != nvars:
        raise ValueError("malformed rawfile header")
    if len(set(names)) != nvars:
        raise ValueError("rawfile has duplicate variable names")
    tokens = body.split()
    if len(tokens) != npts * (nvars + 1):
        raise ValueError(f"rawfile has {len(tokens)} tokens, expected {npts * (nvars + 1)}")
    data = np.array([float(t) for t in tokens]).reshape(npts, nvars + 1)[:, 1:]
    return names[0], {n: data[:, i].copy() for i, n in enumerate(names)}


def _txt(x: str | bytes | None) -> str:
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")


def run_deck(
    deck: str,
    run_dir: Path,
    runtime: SimulatorRuntime,
    *,
    rawfile: str = "out.raw",
) -> NgspiceRun:
    """Run ``deck`` (which must write ``rawfile`` in ASCII from its .control block)."""
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "deck.cir").write_text(deck, encoding="utf-8")
    logs = {"deck": deck}
    for stale in (run_dir / rawfile, run_dir / "ngspice.log"):
        stale.unlink(missing_ok=True)  # never parse output from an earlier run
    if runtime.executable is None:
        return NgspiceRun(SimStatus.UNAVAILABLE, logs=logs | {"error": "ngspice not configured"})
    cmd = [str(runtime.executable), "-b", "-o", "ngspice.log", "deck.cir"]
    logs["command"] = " ".join(cmd)
    try:
        proc = subprocess.run(
            cmd, cwd=run_dir, capture_output=True, timeout=runtime.timeout_s, check=False
        )
    except subprocess.TimeoutExpired as exc:
        logs |= {"stdout": _txt(exc.stdout), "stderr": _txt(exc.stderr), "return_code": "timeout"}
        return NgspiceRun(SimStatus.TIMEOUT, logs=logs)
    except OSError as exc:
        return NgspiceRun(SimStatus.UNAVAILABLE, logs=logs | {"error": str(exc)})
    log_file = run_dir / "ngspice.log"
    logs |= {
        "stdout": _txt(proc.stdout),
        "stderr": _txt(proc.stderr),
        "return_code": str(proc.returncode),
        "log": log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else "",
    }
    (run_dir / "stdout.txt").write_text(logs["stdout"], encoding="utf-8")
    (run_dir / "stderr.txt").write_text(logs["stderr"], encoding="utf-8")
    if _nonconverged(logs["stdout"] + logs["stderr"] + logs["log"]):
        return NgspiceRun(SimStatus.NONCONVERGED, logs=logs)
    if proc.returncode != 0:
        return NgspiceRun(SimStatus.FAILED, logs=logs)
    raw = run_dir / rawfile
    if not raw.exists():
        return NgspiceRun(SimStatus.FAILED, logs=logs | {"error": "rawfile not written"})
    try:
        axis, vectors = parse_ascii_raw(raw.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return NgspiceRun(SimStatus.FAILED, logs=logs | {"error": f"rawfile: {exc}"})
    return NgspiceRun(SimStatus.OK, vectors, axis, logs)
