"""E10 circuit overhead: delay, energy and leakage vs a residual Vth offset (F1, relative only).

Label for every number: "F1 predictive-PDK card, relative only" (ASAP7 FinFET card on BSIM-CMG 111
OSDI; not CFET; not calibrated; R-09). Reference circuit (A-065, assumed): one ASAP7 RVT inverter,
2 fins per device, TT, 25 C, VDD = 0.7 V (Clark 2016), an explicit fixed load. A variant's
post-trim residual offset ``delta_V`` (E08, signed) is mapped onto the circuit as a signed threshold
shift of the pull-down NMOS (``DELVTRAND``, A-064), PMOS at nominal. That mapping is an assumption:
the E08 offset is a sense-amp input-referred offset at F0, not an inverter device shift.

A table is simulated once per (load, VDD, nfin) on a grid ``-span .. +span`` (9 points) and each
sample is evaluated by interpolation: linear for delays and energy, log-linear for leakage.
Offsets outside the grid are NOT extrapolated: they give None with status ``out_of_table_range``.
Delay is the mean of the 50%-50% tphl and tplh; energy is the supply energy over one full input
period; leakage is the mean static supply current of the two input states. capmod caveat
(docs/software/ASAP7_BSIMCMG.md): the cards set capmod = 0 (107 only), BSIM-CMG 111 includes the
accumulation charge, so transient delay and energy sizes are exposed; use them relative to the
zero-offset point of the same card only.
"""

from __future__ import annotations

import math
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from vtrim.circuit import asap7
from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.core.interfaces import FloatArray, SimStatus
from vtrim.experiments import _assets

SPAN_V = 0.12
N_GRID = 9
NFIN = 2
LABEL = asap7.LABEL
FIELDS = ("tphl_s", "tplh_s", "delay_s", "energy_J", "leakage_A")
REL = ("delay_rel", "energy_rel", "leakage_rel")
NOTE = (
    "inverter ASAP7 RVT 2 fin, offset mapped to a signed dVth of the NMOS only (A-065, assumed); "
    "capmod caveat applies to delay and energy; relative only"
)


@dataclass(frozen=True)
class Table:
    shifts_V: FloatArray
    values: dict[str, FloatArray]  # FIELDS -> value at each grid shift


_CACHE: dict[tuple[Any, ...], Table | str] = {}


def build_table(runtime: SimulatorRuntime | None, load_F: float, vdd_V: float) -> Table | str:
    """Simulate the grid. Returns the table, or a reason string (nothing is partially filled)."""
    if runtime is None or runtime.executable is None:
        return "unavailable: ngspice not configured"
    assets = _assets.find("TT")
    if assets is None:
        return "unavailable: bsimcmg.osdi or ASAP7 cards missing"
    key = (str(runtime.executable), str(assets.osdi), str(assets.cards_dir), load_F, vdd_V)
    if key in _CACHE:
        return _CACHE[key]
    grid = np.linspace(-SPAN_V, SPAN_V, N_GRID)
    cols: dict[str, list[float]] = {f: [] for f in FIELDS}
    out: Table | str
    with tempfile.TemporaryDirectory(prefix="vtrim_e10_inv_") as tmp:
        work = Path(tmp)
        for g in grid:
            n = asap7.Device(1, float(g), nfin=NFIN)
            p = asap7.Device(-1, 0.0, nfin=NFIN)
            dc = asap7.inverter_dc(runtime, assets, work, n, p, "delvtrand", vdd_V=vdd_V)
            tr = asap7.inverter_tran(
                runtime, assets, work, n, p, "delvtrand", load_F=load_F, vdd_V=vdd_V
            )
            bad = next((r for r in (dc, tr) if r.status is not SimStatus.OK), None)
            vals = (tr.tphl_s, tr.tplh_s, tr.energy_J, dc.leakage_A)
            if bad is not None or any(v is None or not math.isfinite(v) for v in vals):
                why = bad.status.value if bad is not None else "missing value"
                out = f"failed: inverter at dVth_n={g * 1e3:+.0f} mV: {why}"
                _CACHE[key] = out
                return out
            tphl, tplh, e, leak = (float(v) for v in vals if v is not None)
            for f, v in zip(FIELDS, (tphl, tplh, (tphl + tplh) / 2, e, leak), strict=True):
                cols[f].append(v)
    if min(cols["leakage_A"]) <= 0:
        out = "failed: non-positive leakage (log interpolation undefined)"
    else:
        out = Table(grid, {f: np.array(v) for f, v in cols.items()})
    _CACHE[key] = out
    return out


def evaluate(table: Table, delta_V: float | None) -> dict[str, float | None]:
    """Interpolated values at a residual offset; None (never extrapolated) outside the grid."""
    keys = (*FIELDS, *REL)
    if delta_V is None or not (table.shifts_V[0] <= delta_V <= table.shifts_V[-1]):
        return dict.fromkeys(keys)
    out: dict[str, float | None] = {}
    for f in FIELDS:
        y = table.values[f]
        if f == "leakage_A":
            out[f] = float(np.exp(np.interp(delta_V, table.shifts_V, np.log(y))))
        else:
            out[f] = float(np.interp(delta_V, table.shifts_V, y))
    zero = {f: float(np.interp(0.0, table.shifts_V, table.values[f])) for f in FIELDS}
    for r, f in (
        ("delay_rel", "delay_s"),
        ("energy_rel", "energy_J"),
        ("leakage_rel", "leakage_A"),
    ):
        v = out[f]
        out[r] = None if v is None else v / zero[f] - 1.0
    return out
