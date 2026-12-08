"""E10 pipeline target: baseline comparison and overhead (F0 fixture, no pass/fail verdict).

E10 reuses E08 sample for sample: ``run`` delegates to :func:`vtrim.experiments.e08.run` with the
same per-sample seed, so every variant (B0, B1, B2, V1, V2, UB) sees E08's shared latent mismatch
draw and its per-(sample, variant) noise stream (paired; ``draw_sha256`` equals E08's). Labels are
inherited from E08/E07: ``unvalidated_mapping``, F1-informed F0, ``is_fixture`` true, readout
``f0_linear_surrogate``. Every input is assumed.

Reported (``aggregate``):

1. Post-trim offset per variant: median, p95, fraction within tolerance with Wilson CI (E08
   statistics, conditional and unconditional), and paired BCa differences of each variant vs B0
   and vs UB (``diff.<a>_vs_<b>.*``). The tolerance is E08's assumed ``TOL_FRAC * R``; it is an
   assumed scenario value, not an H-06 threshold. There is NO pass/fail verdict (H-06 open).
2. Iso-offset area (``iso_area.<v>.*``): the area factor A/A0 a B0 device needs for its p95 |post
   offset| to match the variant's, under the ASSUMED Pelgrom form of
   :data:`vtrim.experiments.baselines.PELGROM_FORM` (A-061). A factor <= 1 means B0 already
   matches the variant. Undefined (None) when the variant p95 is 0 (UB).
3. Overheads computable from what exists: programming pulses per device (mean, p95), exposure
   time of the simulated pulses, and programming time = pulses x ``pulse_width_s`` (explicit
   input, no default), optionally x ``devices_per_die`` (serial programming, assumed). Without
   ``pulse_width_s`` the time metrics are None with status "unavailable: pulse_width_s not
   supplied". Delay, energy, leakage, programming energy and area proxy are None with status
   "unavailable" (reasons in ``baselines.UNAVAILABLE_OVERHEADS`` and ``labels.overheads``).
   They are never estimated by hand.

E09 robustness per variant is not wired: E09's scenario machinery acts on V1 only (and E09 is
out of this change's file boundary), so it is reported unavailable.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from vtrim.analysis import statistics as st
from vtrim.execution.executor import TargetOutput
from vtrim.experiments import baselines, e08

OWN_INPUTS: dict[str, str] = {
    "pulse_width_s": "s",  # programming pulse width for the time overhead (assumed, no default)
    "devices_per_die": "1",  # trimmed devices per die, programmed serially (assumed, no default)
}
SWEEPABLE: dict[str, str] = {**e08.SWEEPABLE, **OWN_INPUTS}
VARIANTS = e08.VARIANTS
CALIBRATED = e08.CALIBRATED
VS_UB = tuple((v, "UB") for v in VARIANTS if v != "UB")
VS_B0 = tuple((v, "B0") for v in VARIANTS if v != "B0")
UNAVAILABLE_FIELDS = tuple(baselines.UNAVAILABLE_OVERHEADS)
LABELS = {
    **e08.LABELS,
    "experiment": "E10",
    "verdict": "none: H-06 thresholds are open; tolerance is E08's assumed TOL_FRAC * R, not a "
    "requirement",
    "pelgrom_form": baselines.PELGROM_FORM,
    "iso_area_note": "B0 offset incl. read noise is scaled as a whole (noise is small, 0.005 R "
    "vs mismatch 0.3 R); a factor <= 1 means B0 already matches the variant",
    "overheads": dict(baselines.UNAVAILABLE_OVERHEADS),
    "e09_per_variant": "unavailable: E09 scenarios act on V1 only",
    "paired": "E08 seed streams reused: same latent draw for every variant and for E08",
}


def _resolve(inputs: dict[str, Any]) -> tuple[dict[str, Any], dict[str, float]]:
    unknown = sorted(set(inputs) - set(SWEEPABLE))
    if unknown:
        raise ValueError(f"unknown input keys {unknown}; allowed {sorted(SWEEPABLE)}")
    own: dict[str, float] = {}
    for k in OWN_INPUTS:
        if k in inputs:
            v = inputs[k]
            if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
                raise ValueError(f"input {k!r} must be a finite number, got {v!r}")
            if v <= 0:
                raise ValueError(f"input {k!r} must be > 0, got {v}")
            own[k] = float(v)
    if "devices_per_die" in own and own["devices_per_die"] != int(own["devices_per_die"]):
        raise ValueError("devices_per_die must be an integer")
    rest = {k: v for k, v in inputs.items() if k not in OWN_INPUTS}
    return rest, own


def _metric_names() -> tuple[str, ...]:
    return tuple(
        f"{v}.{f}"
        for v in VARIANTS
        for f in ("programming_time_s", "programming_time_per_die_s", *UNAVAILABLE_FIELDS)
    )


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    """One paired sample: E08's sample plus programming-time and unavailable-overhead keys."""
    rest, own = _resolve(inputs)
    base = e08.run(rest, seed, runtime)
    extra: dict[str, float | None] = dict.fromkeys(_metric_names())
    width = own.get("pulse_width_s")
    n_dev = own.get("devices_per_die")
    refused = base.data.get("sample", {}).get("stop_reason") == "refused"
    if not refused:
        for v in VARIANTS:
            pulses = base.metrics.get(f"{v}.pulses")
            if v in ("B0", "B1"):
                t: float | None = 0.0  # no programming pulses by construction
            elif v == "UB":
                t = None  # oracle bound, not a physical programming flow
            else:
                t = baselines.programming_time_s(pulses, width)
            extra[f"{v}.programming_time_s"] = t
            extra[f"{v}.programming_time_per_die_s"] = (
                None if t is None or v == "UB" or n_dev is None else t * n_dev
            )
    labels = {
        **base.data.get("labels", {}),
        **LABELS,
        "pulse_width_s": width,
        "devices_per_die": n_dev,
        "programming_time_status": (
            "ok" if width is not None else "unavailable: pulse_width_s not supplied"
        ),
        "programming_time_per_die_status": (
            "ok"
            if width is not None and n_dev is not None
            else "unavailable: pulse_width_s and devices_per_die are both required (serial)"
        ),
        "input_classification": dict.fromkeys(sorted(inputs), "assumed"),
    }
    data = {**base.data, "labels": labels}
    return TargetOutput({**base.metrics, **extra}, base.text_artifacts, base.failed_cases, data)


def _col(samples: Sequence[dict[str, Any] | None], v: str, field: str) -> list[float | None]:
    return e08._col(samples, v, field)


def aggregate(samples: Sequence[dict[str, Any] | None]) -> dict[str, float | None]:
    """E08's paired statistics, plus vs-UB differences, iso-offset area and overheads."""
    out = e08.aggregate(samples)
    n = len(samples)
    posts = {v: _col(samples, v, "post_offset_V") for v in VARIANTS}
    for a, b in VS_UB:
        e08._pair_stats(out, f"diff.{a}_vs_{b}", posts[a], posts[b])
    for v in VARIANTS:
        ok = [i for i in range(n) if posts[v][i] is not None and posts["B0"][i] is not None]
        xv = np.array([posts[v][i] for i in ok], dtype=float)
        xb = np.array([posts["B0"][i] for i in ok], dtype=float)
        ci = st.paired_bootstrap(xv, xb, baselines.iso_area_statistic)
        e08._put_ci(out, f"iso_area.{v}.factor_vs_B0", ci)
        out[f"iso_area.{v}.n_pairs"] = float(len(ok))
        for f in UNAVAILABLE_FIELDS:
            out[f"{v}.{f}"] = None
        for f in ("programming_time_s", "programming_time_per_die_s"):
            vals = [x for x in _col(samples, v, f) if x is not None]
            d = st.describe(vals)
            out[f"{v}.{f}.n_valid"] = float(len(vals))
            out[f"{v}.{f}.mean"] = d["mean"]
            out[f"{v}.{f}.p95"] = d["p95"]
        pul = [x for x in _col(samples, v, "pulses") if x is not None]
        out[f"{v}.pulses.p95"] = float(np.quantile(pul, 0.95)) if pul and v in CALIBRATED else None
        ex = [x for x in _col(samples, v, "exposure_s") if x is not None]
        out[f"{v}.exposure_s.mean"] = float(np.mean(ex)) if ex and v in CALIBRATED else None
    if any(isinstance(x, float) and math.isnan(x) for x in out.values()):
        raise ValueError("NaN in aggregate metrics")
    return out
