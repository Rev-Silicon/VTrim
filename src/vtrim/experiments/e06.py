"""E06 pipeline target: StrongARM reference transient and offset-search validation.

Fidelity F0 and a fixture: synthetic level-1 cards, assumed topology and sizing (A-059, pending
H-08). Nothing here is experiment evidence. The target returns plain data; ``vtrim run`` records
``_metrics`` in the manifest and writes ``_text_artifacts`` as run-directory outputs.

Metric names (SI suffix last): ``offset_V.<case>``, ``uncertainty_V.<case>`` and
``reference_split_V`` (V(outp) - V(outn) at the sample time). A case whose search status is not OK
has ``None`` metrics and its status in ``cases``; it is also listed in ``_failed_cases``.
"""

from __future__ import annotations

import csv
import io
import tempfile
from pathlib import Path
from typing import Any

from vtrim.circuit.netlist import CLOCK_EDGE_FRAC, build_strongarm_deck
from vtrim.circuit.ngspice import SimulatorRuntime, run_deck
from vtrim.circuit.strongarm import default_devices, measure_offset, read_decision
from vtrim.core.interfaces import CircuitConfig, SimStatus
from vtrim.core.results import Fidelity
from vtrim.execution.executor import JobUnavailable

VDD_V = 1.0
VCM_V = 0.6
LOAD_F = 5e-15
CLOCK_PERIOD_S = 2e-9
REFERENCE_DVIN_V = 0.01  # reference transient input: V(inp) - V(inn)
REFERENCE_CYCLES = 2
CASES: tuple[tuple[str, dict[str, float]], ...] = (
    ("sym", {}),
    ("MN1_p10mV", {"MN1": 0.01}),
    ("MN1_p20mV", {"MN1": 0.02}),
    ("MN2_p10mV", {"MN2": 0.01}),
    ("MN2_p20mV", {"MN2": 0.02}),
)
WAVE_VECTORS = ("v(clk)", "v(inp)", "v(inn)", "v(outp)", "v(outn)", "v(n1)", "v(n2)")
LABEL = (
    "F0 fixture: synthetic level-1 cards, assumed StrongARM topology (pending H-08) and assumed "
    "sizing, load and internal capacitance (A-059); not experiment evidence"
)


def _waveform_csv(t: Any, vectors: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["time_s", *(v.replace("v(", "").rstrip(")") + "_V" for v in WAVE_VECTORS)])
    for i in range(len(t)):
        w.writerow([f"{float(t[i]):.9g}", *(f"{float(vectors[v][i]):.9g}" for v in WAVE_VECTORS)])
    return buf.getvalue()


def run(
    inputs: dict[str, Any], seed: int, runtime: SimulatorRuntime | None = None
) -> dict[str, Any]:
    if runtime is None or runtime.executable is None:
        raise JobUnavailable("ngspice is not configured; E06 needs a transient simulator")
    cfg = CircuitConfig("sense_amp", VDD_V, VCM_V, LOAD_F, 300.15, {})
    T = CLOCK_PERIOD_S
    metrics: dict[str, float | None] = {}
    cases: dict[str, dict[str, Any]] = {}
    artifacts: dict[str, str] = {}
    failed: list[str] = []

    with tempfile.TemporaryDirectory(prefix="vtrim_e06_") as tmp:
        work = Path(tmp)
        deck = build_strongarm_deck(
            default_devices(), vdd_V=VDD_V, vcm_V=VCM_V, dvin_V=REFERENCE_DVIN_V,
            load_F=LOAD_F, clock_period_s=T, n_cycles=REFERENCE_CYCLES,
        )  # fmt: skip
        artifacts["reference_deck.cir"] = deck
        ref = run_deck(deck, work / "reference", runtime=runtime)
        t_end = REFERENCE_CYCLES * T
        edge = T * CLOCK_EDGE_FRAC
        dec = read_decision(
            ref, vdd_V=VDD_V, reset_time_s=t_end - T / 2 - 2 * edge, sample_time_s=t_end - 3 * edge
        )
        metrics["reference_split_V"] = dec.split_V if dec.status is SimStatus.OK else None
        cases["reference"] = {"status": dec.status.value, "high": dec.high}
        if dec.status is SimStatus.OK and ref.axis is not None:
            artifacts["reference_waveforms.csv"] = _waveform_csv(ref.axis, ref.vectors)
        else:
            failed.append(f"reference: {dec.status.value}")

        for name, dv in CASES:
            r = measure_offset(
                cfg, default_devices(dv), T, work / name, runtime=runtime, range_V=0.1, tol_V=2e-4
            )
            ok = r.status is SimStatus.OK
            metrics[f"offset_V.{name}"] = r.offset_V if ok else None
            metrics[f"uncertainty_V.{name}"] = r.uncertainty_V if ok else None
            cases[name] = {
                "status": r.status.value,
                "n_evals": r.n_evals,
                "bracket_V": list(r.bracket_V) if r.bracket_V else None,
                "injected_dVth_V": dv,
            }
            if not ok:
                failed.append(f"{name}: {r.status.value}")

    return {
        "model_fidelity": Fidelity.F0_SURROGATE.value,
        "is_fixture": True,
        "label": LABEL,
        "reference_dVin_V": REFERENCE_DVIN_V,
        "cases": cases,
        "_metrics": metrics,
        "_text_artifacts": artifacts,
        "_failed_cases": failed,
    }
