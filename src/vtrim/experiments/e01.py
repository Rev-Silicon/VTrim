"""E01 pipeline target: V1 cross-section electrostatics, field and gate capacitance mesh study.

F1 finite-volume solve on the V1 mesh at three refinement levels (``LEVELS``, ratio 2) with 1 V
on ``logic_gate`` and every other terminal grounded, no polarization. Geometry follows H-10 where
it exists and permittivities are assumed (configs/materials), so this is a fixture-labelled
sensitivity result, not experiment evidence. Labels (F1, fixture, notes) come from the registry.

Metrics (SI suffix last): ``gate_capacitance_F_per_m.n<level>`` (Q_gate / 1 V per metre of
extrusion), ``gate_capacitance_F_per_m`` (finest level), its Richardson value and relative fine
GCI (None unless the last three levels are monotone and asymptotic), ``gci_limit`` and
``capacitance_converged`` (1.0/0.0), ``charge_balance_relative_max``, and ``e_max_V_per_m.n<level>``
(a corner-singularity diagnostic, expected NOT to converge, never gated). A non-converged study
makes the job FAILED with metrics kept; solver failure gives None for that level.
Not implemented here: capacitance beyond the gate terminal (``electrostatics.capacitance`` is a
stub), so no full capacitance matrix is reported.
"""

from __future__ import annotations

import csv
import io
from typing import Any

import numpy as np

from vtrim.core.interfaces import Bias, SimStatus
from vtrim.electrostatics.backends.f1_fv import F1FiniteVolumeBackend
from vtrim.electrostatics.coupling import grid_convergence
from vtrim.execution.executor import TargetOutput
from vtrim.experiments._electrostatics import (
    EPS0,
    EPS_KEYS,
    GCI_LIMIT,
    LEVELS,
    REFINEMENT_RATIO,
    build_mesh,
    eps_r_table,
)
from vtrim.experiments.sweep import resolve_inputs

GATE = "logic_gate"
GATE_BIAS_V = 1.0
SWEEPABLE: dict[str, str] = dict.fromkeys(EPS_KEYS, "1")  # relative permittivities (assumed)
LABELS = {
    "fidelity": "F1",
    "is_fixture": True,
    "e_max": "corner-singular diagnostic, ungated",
    "capacitance_matrix": "unavailable (stub)",
    "parameters": "H-10 geometry; relative permittivities assumed; not experiment evidence",
}


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    from vtrim.experiments._electrostatics import EPS_R

    p = resolve_inputs(
        inputs,
        {k: EPS_R[m] for k, m in EPS_KEYS.items()},
        positive=tuple(EPS_KEYS),
        bounds=dict.fromkeys(EPS_KEYS, (1.0, 1e4)),  # eps_r >= 1
    )
    table = eps_r_table(p)
    metrics: dict[str, float | None] = {}
    caps: list[float] = []
    balance = 0.0
    failed: list[str] = []
    artifacts: dict[str, str] = {}
    for sub in LEVELS:
        mesh, _ = build_mesh(sub, table)
        backend = F1FiniteVolumeBackend(
            {m: table.get(m, 3.9) * EPS0 for m in mesh.geometry.materials.values()}
        )
        bias = dict.fromkeys(mesh.geometry.terminals, 0.0)
        bias[GATE] = GATE_BIAS_V
        res = backend.solve(mesh.geometry, Bias(bias, 300.0), ())
        if res.status is not SimStatus.OK or res.E_V_per_m is None or res.phi_V is None:
            metrics[f"gate_capacitance_F_per_m.n{sub}"] = None
            metrics[f"e_max_V_per_m.n{sub}"] = None
            failed.append(f"n{sub}: solve status {res.status.value}")
            continue
        cap = res.terminal_charge_C_per_m[GATE] / GATE_BIAS_V
        caps.append(cap)
        balance = max(balance, res.residuals["charge_balance_relative"])
        metrics[f"gate_capacitance_F_per_m.n{sub}"] = cap
        metrics[f"e_max_V_per_m.n{sub}"] = float(np.abs(res.E_V_per_m).max())
        if sub == LEVELS[-1]:
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(["x_m", "y_m", "phi_V"])
            for (x, y), v in zip(mesh.geometry.coords_m, res.phi_V, strict=True):
                w.writerow([f"{x:.9g}", f"{y:.9g}", f"{v:.9g}"])
            artifacts["field_fine.csv"] = buf.getvalue()
    study: dict[str, Any] = {"levels": list(LEVELS), "converged": False}
    # accepted value only after the GCI gate below; per-level values stay as diagnostics
    metrics["gate_capacitance_F_per_m"] = None
    metrics["gate_capacitance_richardson_F_per_m"] = None
    metrics["gci_fine_gate_capacitance"] = None
    metrics["capacitance_converged"] = 0.0
    metrics["gci_limit"] = GCI_LIMIT
    metrics["charge_balance_relative_max"] = balance if caps else None
    if len(caps) == len(LEVELS):
        g = grid_convergence(caps[0], caps[1], caps[2], REFINEMENT_RATIO)
        ok = g.asymptotic and bool(np.isfinite(g.gci_fine)) and g.gci_fine <= GCI_LIMIT
        study |= {
            "monotone": g.monotone,
            "asymptotic": g.asymptotic,
            "observed_order": (
                g.observed_order
                if g.observed_order is None or np.isfinite(g.observed_order)
                else None
            ),
        }
        if g.asymptotic:
            metrics["gate_capacitance_richardson_F_per_m"] = g.richardson
            metrics["gci_fine_gate_capacitance"] = g.gci_fine
        metrics["capacitance_converged"] = 1.0 if ok else 0.0
        if ok:
            metrics["gate_capacitance_F_per_m"] = caps[-1]
        study["converged"] = ok
        if not ok:
            failed.append("nonconverged: gate capacitance mesh study failed the GCI gate")
    return TargetOutput(
        metrics,
        artifacts,
        tuple(failed),
        {
            "labels": LABELS,
            "inputs": p,
            "mesh_study": study,
            "diagnostics": {
                "per_level_values": "gate_capacitance_F_per_m.n<level> are diagnostics until the "
                "GCI gate passes",
                "e_max_V_per_m": "corner-singular diagnostic, ungated",
            },
            "capacitance_matrix": {
                "status": "unavailable",
                "reason": "electrostatics.capacitance is not implemented",
                "value": None,
            },
        },
    )
