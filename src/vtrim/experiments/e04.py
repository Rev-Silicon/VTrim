"""E04 pipeline target: transistor I-V with a trim shift (F1 predictive-PDK card, relative only).

Two paths, chosen by the categorical input ``card``:

* ``asap7`` (default): the ASAP7 v107 RVT card on the BSIM-CMG 111 OSDI model
  (``vtrim.circuit.asap7``). The signed shift enters through ``DELVTRAND`` (assumption A-065) or,
  with ``mode=series_gate``, a series gate source ("DC-equivalent only"). F1 predictive-PDK card,
  FinFET not CFET, not calibrated: every number is relative only (R-09).
* ``level1``: the existing synthetic level-1 deck (F0), shift as a VTO change. Kept as the
  reference path; it has no subthreshold current, so its Ioff and its log Vth are not defined.

Per polarity and per signed shift t (``-trim_span_V .. +trim_span_V``, 5 points) the target reports
the constant-current Vth (|Vds| = 0.05 V, k = 100 nA * Weff/L, signed, Vth_p < 0), the extracted
shift ``dvth`` (relative to t = 0), ``Ion`` (|Id| at |Vgs| = |Vds| = VDD) and ``Ioff`` (Vgs = 0,
|Vds| = VDD) with their ratios to t = 0. Every metric has its own status in ``data.metric_status``
(``ok`` or the failure status); a missing value is None, never zero. Runs without the OSDI binary
or the cards (``tcad/compact/fetch_asap7_cards.sh``) raise ``JobUnavailable``.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from vtrim.circuit import asap7
from vtrim.circuit.netlist import MosSpec, build_dc_sweep_deck
from vtrim.circuit.ngspice import SimulatorRuntime, run_deck
from vtrim.core.interfaces import SimStatus
from vtrim.execution.executor import JobUnavailable, TargetOutput
from vtrim.experiments import _assets

CARDS = ("asap7", "level1")
SWEEPABLE: dict[str, str] = {
    "card": "enum:" + "|".join(CARDS),
    "mode": "enum:" + "|".join(asap7.MODES),
    "trim_span_V": "V",  # half-range of the signed shift sweep (assumed scenario)
    "vdd_V": "V",  # supply for Ion/Ioff (0.7 V sourced from Clark 2016, not in the cards)
    "corner": "enum:" + "|".join(asap7.CORNERS),  # ASAP7 card corner (asap7 path only)
}
N_POINTS = 5
DEFAULT_SPAN_V = 0.1
LABELS = {
    "experiment": "E04",
    "fidelity": "F1 predictive-PDK card, relative only",
    "is_fixture": True,
    "device": "ASAP7 RVT, 1 fin, corner per labels.corner (default TT), 25 C; FinFET predictive "
    "card, not CFET, not calibrated (R-09)",
    "injection": "DELVTRAND instance parameter (A-065); series_gate = DC-equivalent only",
    "vth_criterion": "constant current k=100 nA*Weff/L at |Vds|=0.05 V, signed (Vth_p < 0)",
}
L1_VDD_V = 1.0  # level-1 reference path only (synthetic card, F0)


def _label(t_V: float) -> str:
    mv = round(t_V * 1e3)
    return "0mV" if mv == 0 else (f"p{mv}mV" if mv > 0 else f"m{-mv}mV")


def _num(inputs: dict[str, Any], key: str, default: float) -> float:
    v = inputs.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v) or v <= 0:
        raise ValueError(f"input {key!r} must be a finite number > 0, got {v!r}")
    return float(v)


def _level1_vth(vg: np.ndarray, idr: np.ndarray, icrit: float) -> float | None:
    above = np.nonzero(idr >= icrit)[0]
    if above.size == 0 or above[0] == 0:
        return None
    k = int(above[0])
    return float(vg[k - 1] + (vg[k] - vg[k - 1]) * (icrit - idr[k - 1]) / (idr[k] - idr[k - 1]))


def _level1_curve(
    runtime: SimulatorRuntime, work: Path, pol: int, t_V: float, vds: float, stop: float, tag: str
) -> tuple[SimStatus, np.ndarray | None, np.ndarray | None]:
    mos = MosSpec(
        "X", "n" if pol > 0 else "p", "d", "g", "0", "0", 1e-6, 1e-7, 0.4 * pol, dvth_trim_V=t_V
    )
    deck = build_dc_sweep_deck(
        mos, vds_V=pol * vds, vg_start_V=0.0, vg_stop_V=pol * stop, vg_step_V=pol * 0.005
    )
    res = run_deck(deck, work / tag, runtime=runtime)
    if res.status is not SimStatus.OK or res.axis is None or "i(vds)" not in res.vectors:
        return res.status if res.status is not SimStatus.OK else SimStatus.FAILED, None, None
    return SimStatus.OK, np.abs(res.axis), np.abs(res.vectors["i(vds)"])


def run(inputs: dict[str, Any], seed: int, runtime: SimulatorRuntime | None = None) -> TargetOutput:
    """One deterministic characterization (``seed`` unused: no random inputs)."""
    del seed
    unknown = sorted(set(inputs) - set(SWEEPABLE))
    if unknown:
        raise ValueError(f"unknown input keys {unknown}; allowed {sorted(SWEEPABLE)}")
    card = str(inputs.get("card", "asap7"))
    mode = str(inputs.get("mode", "delvtrand"))
    if card not in CARDS or mode not in asap7.MODES:
        raise ValueError(f"card must be one of {CARDS} and mode one of {asap7.MODES}")
    corner = str(inputs.get("corner", "TT"))
    if corner not in asap7.CORNERS:
        raise ValueError(f"corner must be one of {asap7.CORNERS}")
    span = _num(inputs, "trim_span_V", DEFAULT_SPAN_V)
    vdd = _num(inputs, "vdd_V", asap7.VDD_V if card == "asap7" else L1_VDD_V)
    if runtime is None or runtime.executable is None:
        raise JobUnavailable("ngspice is not configured; E04 needs a DC simulator")
    assets = _assets.find(corner) if card == "asap7" else None
    if card == "asap7" and assets is None:
        raise JobUnavailable(
            "ASAP7 cards or bsimcmg.osdi missing (tcad/compact/fetch_asap7_cards.sh, "
            "docs/software/OPENVAF_BSIMCMG.md)"
        )
    shifts = [float(x) for x in np.linspace(-span, span, N_POINTS)]
    metrics: dict[str, float | None] = {}
    status: dict[str, str] = {}
    rows: dict[str, Any] = {}
    failed: list[str] = []
    sim_states: set[SimStatus] = set()
    with tempfile.TemporaryDirectory(prefix="vtrim_e04_") as tmp:
        work = Path(tmp)
        for pol, pn in ((1, "n"), (-1, "p")):
            base: dict[str, float | None] = {}
            for t in shifts:
                lbl = _label(t)
                key = f"{pn}.{lbl}"
                vth: float | None
                ion: float | None
                ioff: float | None
                if card == "asap7":
                    assert assets is not None
                    dev = asap7.Device(pol, dvth_V=t, nfin=1)
                    lin = asap7.id_vg(
                        runtime, assets, work, dev, mode, vds_V=asap7.VDS_LIN_V, corner=corner
                    )
                    sat = asap7.id_vg(
                        runtime, assets, work, dev, mode, vds_V=vdd, stop_V=vdd, corner=corner
                    )
                    vth = asap7.signed_vth(lin, dev)
                    s_lin, s_sat = lin.status, sat.status
                    ion = ioff = None
                    if sat.vg_V is not None and sat.id_A is not None:
                        ion = float(np.interp(vdd, sat.vg_V, sat.id_A))
                        ioff = float(np.interp(0.0, sat.vg_V, sat.id_A))
                else:
                    s_lin, v, i = _level1_curve(runtime, work, pol, t, 0.05, L1_VDD_V, f"{key}_l")
                    vth = None
                    if v is not None and i is not None:
                        x = _level1_vth(v, i, 100e-9 * 1e-6 / 1e-7)
                        vth = None if x is None else pol * x
                    s_sat, v2, i2 = _level1_curve(runtime, work, pol, t, vdd, vdd, f"{key}_s")
                    ion = None if v2 is None or i2 is None else float(np.interp(vdd, v2, i2))
                    ioff = None  # level 1 has no subthreshold current: not defined
                sim_states |= {s_lin, s_sat}
                vals = {"vth_V": vth, "ion_A": ion, "ioff_A": ioff}
                sims = {
                    "vth_V": s_lin,
                    "ion_A": s_sat,
                    "ioff_A": s_sat if card == "asap7" else SimStatus.UNAVAILABLE,
                }
                for name, val in vals.items():
                    if val is not None and name == "ioff_A" and val <= 0:
                        val = None  # log scale undefined; reported as not_positive below
                    metrics[f"{name}.{key}"] = val
                    status[f"{name}.{key}"] = (
                        "ok"
                        if val is not None
                        else "not_positive"
                        if vals[name] is not None
                        else "no_bracket"
                        if sims[name] is SimStatus.OK
                        else sims[name].value
                    )
                if t == 0.0:
                    base = dict(vals)
                rows[key] = {"requested_dvth_V": t, **vals}
            for t in shifts:
                key = f"{pn}.{_label(t)}"
                for name, rel, b in (("vth_V", "dvth_V", base.get("vth_V")),):
                    val_ = metrics[f"{name}.{key}"]
                    metrics[f"{rel}.{key}"] = None if val_ is None or b is None else val_ - b
                    status[f"{rel}.{key}"] = (
                        "ok" if metrics[f"{rel}.{key}"] is not None else "unavailable"
                    )
                for name, rel in (("ion_A", "ion_rel"), ("ioff_A", "ioff_rel")):
                    val_, b = metrics[f"{name}.{key}"], base.get(name)
                    metrics[f"{rel}.{key}"] = None if val_ is None or not b else val_ / b
                    status[f"{rel}.{key}"] = (
                        "ok" if metrics[f"{rel}.{key}"] is not None else "unavailable"
                    )
            pts = [(t, metrics[f"dvth_V.{pn}.{_label(t)}"]) for t in shifts]
            good = [(t, d) for t, d in pts if d is not None]
            if len(good) >= 3:
                xs = np.array([g[0] for g in good])
                ys = np.array([g[1] for g in good])
                slope, icpt = np.polyfit(xs, ys, 1)
                resid = ys - (slope * xs + icpt)
                metrics[f"dvth_slope.{pn}"] = float(slope)
                metrics[f"dvth_max_residual_V.{pn}"] = float(np.max(np.abs(resid)))
                status[f"dvth_slope.{pn}"] = status[f"dvth_max_residual_V.{pn}"] = "ok"
            else:
                for k in (f"dvth_slope.{pn}", f"dvth_max_residual_V.{pn}"):
                    metrics[k], status[k] = None, "unavailable"
        for k, s in status.items():
            if s not in ("ok", "unavailable") and not k.startswith("ioff_rel"):
                failed.append(f"{k}: {s}")
    if sim_states == {SimStatus.UNAVAILABLE}:
        raise JobUnavailable("ngspice could not be run (every simulation was unavailable)")
    data = {
        "labels": {
            **LABELS,
            "card": card,
            "corner": corner,
            "mode": mode,
            "vdd_V": vdd,
            "trim_span_V": span,
        },
        "metric_status": status,
        "rows": rows,
        "shifts_V": shifts,
    }
    # Level-1 Ioff is undefined by construction (no subthreshold current): not a failure.
    failed = [f for f in failed if not (card == "level1" and f.startswith("ioff_A"))]
    return TargetOutput(metrics, {}, tuple(failed), data)
