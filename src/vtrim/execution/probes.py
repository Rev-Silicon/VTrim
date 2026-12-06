"""Functional backend probes for ``vtrim doctor --functional`` (L3).

``find_spec`` only proves a package is installed. These probes run a tiny real job in a
subprocess with a timeout, so a wheel that imports but cannot solve (or, on Windows, raises at
import because no BLAS/LAPACK is found) is reported as ``broken`` with the reason, never as ``ok``.

Status vocabulary: ``ok`` (works), ``unavailable`` (not installed or not configured),
``broken`` (installed but fails). Nothing here is a physics result.
"""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime, run_deck
from vtrim.core.interfaces import SimStatus

PROBE_TIMEOUT_S = 60.0
_MARK = "VTRIM_PROBE_JSON "

Runner = Callable[..., "subprocess.CompletedProcess[str]"]
SpecFinder = Callable[[str], object | None]
DeckRunner = Callable[[str, Path, SimulatorRuntime], NgspiceRun]


@dataclass(frozen=True)
class ProbeResult:
    name: str
    status: str  # "ok" | "unavailable" | "broken"
    detail: str

    def line(self) -> str:
        return f"  [{self.status}] {self.name} functional: {self.detail}"


_DEVSIM_SCRIPT = r"""
import json
import devsim as d
m, dev, reg = "p_mesh", "p_dev", "R"
d.create_1d_mesh(mesh=m)
d.add_1d_mesh_line(mesh=m, pos=0.0, ps=0.25, tag="c1")
d.add_1d_mesh_line(mesh=m, pos=1.0, ps=0.25, tag="c2")
d.add_1d_contact(mesh=m, name="c1", tag="c1", material="metal")
d.add_1d_contact(mesh=m, name="c2", tag="c2", material="metal")
d.add_1d_region(mesh=m, material="Si", region=reg, tag1="c1", tag2="c2")
d.finalize_mesh(mesh=m)
d.create_device(mesh=m, device=dev)
eps = 3.9 * 8.85e-14
d.set_parameter(device=dev, region=reg, name="Permittivity", value=eps)
d.node_solution(device=dev, region=reg, name="Potential")
d.edge_from_node_model(device=dev, region=reg, node_model="Potential")
def em(n, e):
    d.edge_model(device=dev, region=reg, name=n, equation=e)
em("ElectricField", "(Potential@n0 - Potential@n1)*EdgeInverseLength")
em("ElectricField:Potential@n0", "EdgeInverseLength")
em("ElectricField:Potential@n1", "-EdgeInverseLength")
em("DField", "Permittivity*ElectricField")
em("DField:Potential@n0", "diff(Permittivity*ElectricField, Potential@n0)")
em("DField:Potential@n1", "-DField:Potential@n0")
d.equation(device=dev, region=reg, name="PotentialEquation", variable_name="Potential",
           edge_model="DField", variable_update="default")
for c in ("c1", "c2"):
    d.contact_node_model(device=dev, contact=c, name=c + "_bc",
                         equation="Potential - " + c + "_bias")
    d.contact_node_model(device=dev, contact=c, name=c + "_bc:Potential", equation="1")
    d.contact_equation(device=dev, contact=c, name="PotentialEquation", node_model=c + "_bc",
                       edge_charge_model="DField")
d.set_parameter(device=dev, region=reg, name="c1_bias", value=1.0)
d.set_parameter(device=dev, region=reg, name="c2_bias", value=0.0)
d.solve(type="dc", absolute_error=1.0, relative_error=1e-10, maximum_iterations=30)
q = d.get_contact_charge(device=dev, contact="c1", equation="PotentialEquation")
print("VTRIM_PROBE_JSON " + json.dumps(
    {"version": str(d.__version__), "c_sim": abs(q), "c_analytic": eps}))
"""

_GMSH_SCRIPT = r"""
import json
import gmsh
gmsh.initialize()
try:
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("probe")
    gmsh.model.occ.addRectangle(0.0, 0.0, 0.0, 1.0, 1.0)
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", 0.5)
    gmsh.model.mesh.generate(2)
    nodes = len(gmsh.model.mesh.getNodes()[0])
    version = gmsh.__version__
finally:
    gmsh.finalize()
print("VTRIM_PROBE_JSON " + json.dumps({"version": str(version), "nodes": nodes}))
"""

# pre_osdi names a relative file: run_deck runs ngspice with cwd set to a fresh, empty
# per-probe temp dir, so the file cannot exist and no real OSDI module can be loaded.
_NGSPICE_DECK = """vtrim doctor probe
V1 1 0 1
R1 1 0 1k
.control
set filetype=ascii
pre_osdi vtrim-probe-absent.osdi
op
write out.raw v(1)
.endc
.end
"""


def _subprocess_probe(
    name: str,
    module: str,
    script: str,
    interpret: Callable[[dict[str, Any]], tuple[str, str]],
    runner: Runner,
    find_spec: SpecFinder,
    timeout_s: float,
) -> ProbeResult:
    if find_spec(module) is None:
        return ProbeResult(name, "unavailable", "not installed")
    try:
        proc = runner(
            [sys.executable, "-I", "-c", script],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ProbeResult(name, "broken", f"timed out after {timeout_s:g} s")
    except OSError as exc:
        return ProbeResult(name, "broken", f"could not start probe: {exc}")
    out = proc.stdout or ""
    if proc.returncode != 0:
        tail = (proc.stderr or out).strip().splitlines()[-1:] or ["no output"]
        return ProbeResult(name, "broken", f"exit code {proc.returncode}: {tail[0][:200]}")
    for ln in reversed(out.splitlines()):
        if ln.startswith(_MARK):
            try:
                data = json.loads(ln[len(_MARK) :])
                status, detail = interpret(data)
            except (ValueError, KeyError, TypeError) as exc:
                return ProbeResult(name, "broken", f"unreadable probe output: {exc}")
            return ProbeResult(name, status, detail)
    return ProbeResult(name, "broken", "probe produced no result")


def _interpret_devsim(data: dict[str, Any]) -> tuple[str, str]:
    c_sim, c_an = float(data["c_sim"]), float(data["c_analytic"])
    if not (math.isfinite(c_sim) and math.isfinite(c_an) and c_an > 0.0):
        return (
            "broken",
            f"non-finite or non-positive capacitance (sim {c_sim!r}, analytic {c_an!r})",
        )
    rel = abs(c_sim - c_an) / c_an
    detail = f"devsim {data['version']}, 1D capacitor C rel. error vs analytic {rel:.2e}"
    return ("ok" if rel < 1e-6 else "broken"), detail


def _interpret_gmsh(data: dict[str, Any]) -> tuple[str, str]:
    nodes = int(data["nodes"])
    detail = f"gmsh {data['version']}, 2D mesh with {nodes} nodes"
    return ("ok" if nodes > 4 else "broken"), detail


def probe_devsim(
    runner: Runner = subprocess.run,
    find_spec: SpecFinder = importlib.util.find_spec,
    timeout_s: float = PROBE_TIMEOUT_S,
) -> ProbeResult:
    return _subprocess_probe(
        "devsim", "devsim", _DEVSIM_SCRIPT, _interpret_devsim, runner, find_spec, timeout_s
    )


def probe_gmsh(
    runner: Runner = subprocess.run,
    find_spec: SpecFinder = importlib.util.find_spec,
    timeout_s: float = PROBE_TIMEOUT_S,
) -> ProbeResult:
    return _subprocess_probe(
        "gmsh", "gmsh", _GMSH_SCRIPT, _interpret_gmsh, runner, find_spec, timeout_s
    )


def probe_ngspice(
    executable: Path | None,
    timeout_s: float = 30.0,
    deck_runner: DeckRunner | None = None,
) -> ProbeResult:
    """Run a one-resistor ``.op`` through the normal runner; report whether OSDI is compiled in."""
    if executable is None:
        return ProbeResult("ngspice", "unavailable", "not configured")
    run_it = deck_runner or (lambda deck, d, rt: run_deck(deck, d, rt))
    runtime = SimulatorRuntime(executable=executable, timeout_s=timeout_s)
    try:
        with tempfile.TemporaryDirectory(prefix="vtrim-probe-") as tmp:
            run = run_it(_NGSPICE_DECK, Path(tmp), runtime)
    except Exception as exc:  # noqa: BLE001 - a probe must report, never raise
        return ProbeResult("ngspice", "broken", f"probe raised {type(exc).__name__}: {exc}")
    if run.status is SimStatus.UNAVAILABLE:
        return ProbeResult("ngspice", "unavailable", run.logs.get("error", "cannot start"))
    if run.status is not SimStatus.OK:
        err = run.logs.get("error") or run.logs.get("stderr", "").strip()[-200:]
        return ProbeResult("ngspice", "broken", f"status {run.status.value}: {err}")
    v = run.vectors.get("v(1)")
    if v is None or len(v) != 1 or not math.isfinite(float(v[0])) or abs(float(v[0]) - 1.0) > 1e-9:
        return ProbeResult("ngspice", "broken", "operating point of a 1 V source is wrong")
    text = run.logs.get("stdout", "") + run.logs.get("log", "") + run.logs.get("stderr", "")
    if "Error opening osdi lib" in text:
        osdi = "pre_osdi command present (OSDI loading compiled in; no model tested)"
    elif "no such command" in text:
        osdi = "OSDI NOT available (pre_osdi command missing)"
    else:
        osdi = "OSDI status undetermined"
    return ProbeResult("ngspice", "ok", f".op solved; {osdi}")


def run_probes(ngspice: Path | None) -> list[ProbeResult]:
    return [probe_devsim(), probe_gmsh(), probe_ngspice(ngspice)]
