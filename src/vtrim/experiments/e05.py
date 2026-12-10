"""E05 pipeline target: ASAP7 inverter with per-device Vth offsets (F1 card, relative only).

Reference circuit: one CMOS inverter, ASAP7 RVT, 2 fins per device, corner TT/FF/SS (default TT),
25 C, VDD sourced from the ASAP7 paper (Clark 2016) and a fixed explicit load (assumed). A signed
shift (ADR 0005, Vth_p < 0) is applied per device through ``DELVTRAND`` (assumption A-065) or,
with ``mode=series_gate``, a series gate source (DC-equivalent only).

Cases: ``n`` shifts only the NMOS, ``p`` only the PMOS, ``both`` shifts both by the same signed
value (a skew: ``+t`` raises Vth_n and lowers |Vth_p|). For each shift t in
``-offset_span_V .. +offset_span_V`` (5 points) and each case the target reports the switching point
``vm_V`` (Vin at Vout = VDD/2) and its shift from t = 0, and the 50%-50% delays ``tphl_s``,
``tplh_s``
at the fixed load. Each metric has its own status in ``data.metric_status``; a missing value is
None, never zero.

CAVEAT (capmod): the cards set capmod = 0, which BSIM-CMG 111 does not have (107 only; 111 always
includes the accumulation capacitance for BULKMOD = 1). So DC results (vm_V) are less exposed than
the transient delays, whose size error is NOT quantified (docs/software/ASAP7_BSIMCMG.md). Delays
are labelled accordingly and are relative to t = 0 on the same card.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from vtrim.circuit import asap7
from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.core.interfaces import SimStatus
from vtrim.execution.executor import JobUnavailable, TargetOutput
from vtrim.experiments import _assets

CASES = ("n", "p", "both")
SWEEPABLE: dict[str, str] = {
    "mode": "enum:" + "|".join(asap7.MODES),
    "offset_span_V": "V",  # half-range of the signed per-device shift (assumed scenario)
    "load_F": "F",  # fixed inverter load (assumed; required for delays, no default)
    "vdd_V": "V",  # 0.7 V sourced from Clark 2016
    "nfin": "1",
    "corner": "enum:" + "|".join(asap7.CORNERS),  # ASAP7 card corner
}
N_POINTS = 5
DEFAULT_SPAN_V = 0.05
DEFAULT_NFIN = 2
LABELS = {
    "experiment": "E05",
    "fidelity": "F1 predictive-PDK card, relative only",
    "is_fixture": True,
    "device": "ASAP7 RVT, corner per labels.corner (default TT), 25 C; FinFET predictive card, "
    "not CFET, not calibrated (R-09)",
    "injection": "DELVTRAND instance parameter (A-065); series_gate = DC-equivalent only",
    "capmod_caveat": "cards set capmod=0 (107 only); BSIM-CMG 111 includes accumulation charge; "
    "delay size error not quantified, label delays as relative to the same-card t=0 point",
    "vm": "switching point = Vin where Vout = VDD/2 on a 5 mV Vin grid, linear interpolation",
}


def _label(t_V: float) -> str:
    mv = round(t_V * 1e3)
    return "0mV" if mv == 0 else (f"p{mv}mV" if mv > 0 else f"m{-mv}mV")


def _pos(inputs: dict[str, Any], key: str, default: float | None) -> float | None:
    v = inputs.get(key, default)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v) or v <= 0:
        raise ValueError(f"input {key!r} must be a finite number > 0, got {v!r}")
    return float(v)


def run(inputs: dict[str, Any], seed: int, runtime: SimulatorRuntime | None = None) -> TargetOutput:
    del seed
    unknown = sorted(set(inputs) - set(SWEEPABLE))
    if unknown:
        raise ValueError(f"unknown input keys {unknown}; allowed {sorted(SWEEPABLE)}")
    mode = str(inputs.get("mode", "delvtrand"))
    corner = str(inputs.get("corner", "TT"))
    if corner not in asap7.CORNERS:
        raise ValueError(f"corner must be one of {asap7.CORNERS}")
    if mode not in asap7.MODES:
        raise ValueError(f"mode must be one of {asap7.MODES}")
    span = _pos(inputs, "offset_span_V", DEFAULT_SPAN_V)
    vdd = _pos(inputs, "vdd_V", asap7.VDD_V)
    load = _pos(inputs, "load_F", None)
    nfin = int(_pos(inputs, "nfin", DEFAULT_NFIN) or DEFAULT_NFIN)
    assert span is not None and vdd is not None
    if runtime is None or runtime.executable is None:
        raise JobUnavailable("ngspice is not configured; E05 needs a simulator")
    assets = _assets.find(corner)
    if assets is None:
        raise JobUnavailable(
            "ASAP7 cards or bsimcmg.osdi missing (tcad/compact/fetch_asap7_cards.sh, "
            "docs/software/OPENVAF_BSIMCMG.md)"
        )
    shifts = [float(x) for x in np.linspace(-span, span, N_POINTS)]
    metrics: dict[str, float | None] = {}
    status: dict[str, str] = {}
    rows: dict[str, Any] = {}
    failed: list[str] = []
    dc_states: set[SimStatus] = set()
    with tempfile.TemporaryDirectory(prefix="vtrim_e05_") as tmp:
        work = Path(tmp)
        base: dict[str, asap7.InverterResult] = {}
        for case in CASES:
            for t in shifts:
                key = f"{case}.{_label(t)}"
                dn = t if case in ("n", "both") else 0.0
                dp = t if case in ("p", "both") else 0.0
                n = asap7.Device(1, dn, nfin=nfin)
                p = asap7.Device(-1, dp, nfin=nfin)
                dc = asap7.inverter_dc(runtime, assets, work, n, p, mode, vdd_V=vdd, corner=corner)
                dc_states.add(dc.status)
                if load is not None:
                    tr = asap7.inverter_tran(
                        runtime, assets, work, n, p, mode, load_F=load, vdd_V=vdd, corner=corner
                    )
                else:
                    tr = asap7.InverterResult(SimStatus.UNAVAILABLE, "load_F not supplied")
                res = {
                    "vm_V": (dc.vm_V, dc.status.value, dc.reason),
                    "tphl_s": (tr.tphl_s, tr.status.value, tr.reason),
                    "tplh_s": (tr.tplh_s, tr.status.value, tr.reason),
                }
                if t == 0.0 and case == "n":
                    base = {"dc": dc, "tr": tr}  # t = 0 is the same circuit in every case
                rows[key] = {"dn_V": dn, "dp_V": dp, **{k: v[0] for k, v in res.items()}}
                for name, (val, st, reason) in res.items():
                    metrics[f"{name}.{key}"] = val
                    status[f"{name}.{key}"] = (
                        "ok" if val is not None else (reason and f"{st}: {reason}" or st)
                    )
        b_dc, b_tr = base.get("dc"), base.get("tr")
        for case in CASES:
            for t in shifts:
                key = f"{case}.{_label(t)}"
                for name, b in (
                    ("vm_V", b_dc.vm_V if b_dc else None),
                    ("tphl_s", b_tr.tphl_s if b_tr else None),
                    ("tplh_s", b_tr.tplh_s if b_tr else None),
                ):
                    v = metrics[f"{name}.{key}"]
                    kind = "dvm_V" if name == "vm_V" else f"{name[:-2]}_rel"
                    if name == "vm_V":
                        d = None if v is None or b is None else v - b
                    else:
                        d = None if v is None or not b else v / b - 1.0
                    metrics[f"{kind}.{key}"] = d
                    status[f"{kind}.{key}"] = "ok" if d is not None else "unavailable"
        for k, st in status.items():
            if st != "ok" and not st.startswith("unavailable"):
                failed.append(f"{k}: {st}")  # unavailable = load not supplied or derived value
        # slope of the switching point vs the shift, per case (V/V)
        for case in CASES:
            pts: list[tuple[float, float]] = []
            for t in shifts:
                dv = metrics[f"dvm_V.{case}.{_label(t)}"]
                if dv is not None:
                    pts.append((t, dv))
            if len(pts) >= 3:
                x = np.array([a for a, _ in pts])
                y = np.array([b for _, b in pts])
                metrics[f"dvm_slope.{case}"] = float(np.polyfit(x, y, 1)[0])
                status[f"dvm_slope.{case}"] = "ok"
            else:
                metrics[f"dvm_slope.{case}"], status[f"dvm_slope.{case}"] = None, "unavailable"
    if dc_states == {SimStatus.UNAVAILABLE}:
        raise JobUnavailable("ngspice could not be run (every simulation was unavailable)")
    data = {
        "labels": {
            **LABELS,
            "mode": mode,
            "corner": corner,
            "vdd_V": vdd,
            "nfin": nfin,
            "load_F": load,
            "offset_span_V": span,
        },
        "metric_status": status,
        "rows": rows,
        "shifts_V": shifts,
    }
    return TargetOutput(metrics, {}, tuple(sorted(set(failed))), data)
