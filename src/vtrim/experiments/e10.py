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
2. Iso-offset area factor (``iso_offset_area_factor_assumed_inputs.<v>.*``): the area factor
   A/A0 B0 would need for its p95 |post offset| to match the variant's, under the ASSUMED Pelgrom
   form of :data:`vtrim.experiments.baselines.PELGROM_FORM` (A-061). CAVEAT (``labels.iso_area_
   caveat``): it is approximately (1.96 sigma_mm / tol)^2, the ratio of two ASSUMED constants
   (E08 SIGMA_MM_FRAC and the trim stop tolerance TOL_FRAC), squared. It is not a physical area
   saving and must not be quoted. The ``assumption_only_expectation`` and the observed/expectation
   ratio are reported next to it, and the un-squared p95 ratio too. Suppressed (None,
   ``suppressed_insufficient_n`` = 1) below ``MIN_N_FACTOR`` complete pairs. CIs cover sampling
   noise only. Nonconverged samples' residuals feed the factor (they are not dropped).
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
from vtrim.circuit import asap7
from vtrim.execution.executor import TargetOutput
from vtrim.experiments import baselines, e07, e08, overhead

OWN_INPUTS: dict[str, str] = {
    # Must equal e07.PULSE_S (the simulated pulse duration); no default, no other value accepted.
    "pulse_width_s": "s",
    "devices_per_die": "1",  # trimmed devices per die, programmed serially (assumed, no default)
    # Circuit overhead (A-065): reference inverter on the ASAP7 card. The load has no default;
    # without it delay, energy and leakage stay None ("unavailable"). VDD is sourced (Clark 2016).
    "inv_load_F": "F",
    "inv_vdd_V": "V",
}
SWEEPABLE: dict[str, str] = {**e08.SWEEPABLE, **OWN_INPUTS}
VARIANTS = e08.VARIANTS
CALIBRATED = e08.CALIBRATED
VS_UB = tuple((v, "UB") for v in VARIANTS if v != "UB")
VS_B0 = tuple((v, "B0") for v in VARIANTS if v != "B0")
UNAVAILABLE_FIELDS = tuple(baselines.UNAVAILABLE_OVERHEADS)
MIN_N_FACTOR = 30  # below this many complete pairs the iso-area factor is suppressed
ISO = "iso_offset_area_factor_assumed_inputs"
NO_PROG = "not_applicable: no programming flow"
ISO_CAVEAT = (
    "ratio of the assumed mismatch sigma to the assumed trim stop tolerance, squared; not a "
    "physical area saving; do not quote"
)
LABELS = {
    **e08.LABELS,
    "experiment": "E10",
    "verdict": "none: H-06 thresholds are open; tolerance is E08's assumed TOL_FRAC * R, not a "
    "requirement",
    "pelgrom_form": baselines.PELGROM_FORM,
    "iso_area_caveat": ISO_CAVEAT,
    "iso_area_note": "B0 offset incl. read noise is scaled as a whole (noise is small, 0.005 R "
    "vs mismatch 0.3 R); a factor <= 1 means B0 already matches the variant; CIs cover sampling "
    "noise only (A-039), not the assumed inputs; residuals of nonconverged samples feed the "
    "factor; suppressed below n = 30 complete pairs",
    "iso_area_expectation": "assumption_only_expectation = (1.96 sigma_mm_frac / tol_frac)^2 "
    "(B2, V1, V2 only); the observed/expectation ratio shows how little the factor adds",
    "iso_area_b1": "B1 equal to B0 by construction at F0 (gate-control loss not modelled); its "
    "factor differs from 1 only through independent read-noise draws",
    "iso_area_b2": "B2 is sensitive to sigma_mm_frac: it saturates and keeps most of the "
    "mismatch once the mismatch exceeds its reach, so its factor moves with the assumed sigma",
    "iso_area_review_table": "review computation (not a run of this target, n=60): factor vs "
    "tol_frac 0.02/0.04/0.08 = 437/147/46; vs sigma_mm_frac 0.15/0.6 = 26/563",
    "vs_ub_note": "when UB's residual is ~0, diff.<v>_vs_UB equals the marginal statistic of v; "
    "it is not independent paired evidence",
    "pulses_note": "pulses = programming pulses applied (plant.n_pulses); read-backs after each "
    "pulse and the final verify read are not counted; programming time excludes reads",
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
            if k == "pulse_width_s" and not math.isclose(v, e07.PULSE_S, rel_tol=1e-9):
                raise ValueError(
                    f"pulse_width_s must equal the simulated pulse duration e07.PULSE_S "
                    f"({e07.PULSE_S} s), got {v}; the trim loop was run with that width"
                )
            own[k] = float(v)
    if "devices_per_die" in own and own["devices_per_die"] != int(own["devices_per_die"]):
        raise ValueError("devices_per_die must be an integer")
    rest = {k: v for k, v in inputs.items() if k not in OWN_INPUTS}
    return rest, own


CIRCUIT_EXTRA = tuple(f for f in (*overhead.FIELDS, *overhead.REL) if f not in UNAVAILABLE_FIELDS)
CIRCUIT_STATUS = "unavailable: inv_load_F not supplied"


def _metric_names() -> tuple[str, ...]:
    return tuple(
        f"{v}.{f}"
        for v in VARIANTS
        for f in ("programming_time_s", "programming_time_per_die_s", *UNAVAILABLE_FIELDS)
        + CIRCUIT_EXTRA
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
            if v in ("B0", "B1", "UB"):
                t: float | None = None  # no programming flow (UB is an oracle bound)
            else:
                t = baselines.programming_time_s(pulses, width)
            extra[f"{v}.programming_time_s"] = t
            extra[f"{v}.programming_time_per_die_s"] = (
                None if t is None or v == "UB" or n_dev is None else t * n_dev
            )
    circuit_status = CIRCUIT_STATUS
    load = own.get("inv_load_F")
    if load is not None and not refused:
        table = overhead.build_table(runtime, load, own.get("inv_vdd_V", asap7.VDD_V))
        if isinstance(table, str):
            circuit_status = table
        else:
            circuit_status = "ok"
            for v in VARIANTS:
                post = base.metrics.get(f"{v}.post_offset_V")
                vals = overhead.evaluate(table, post)
                for f, x in vals.items():
                    extra[f"{v}.{f}"] = x
            # the per-sample status for out-of-range offsets is the None itself (see aggregate)
    elif load is not None:
        circuit_status = "unavailable: sample refused"
    labels = {
        **base.data.get("labels", {}),
        **LABELS,
        "overhead_circuit_status": circuit_status,
        "overhead_circuit": {
            "label": overhead.LABEL,
            "note": overhead.NOTE,
            "inv_load_F": load,
            "inv_vdd_V": own.get("inv_vdd_V", asap7.VDD_V) if load is not None else None,
            "table_span_V": overhead.SPAN_V,
        },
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
        "programming_time_status_by_variant": {
            v: NO_PROG if v in ("B0", "B1", "UB") else "per pulse_width_s above" for v in VARIANTS
        },
        "input_classification": {
            k: "choice" if k == "mapping" else "assumed" for k in sorted(inputs)
        },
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
    sig = [
        s["scenario_sigma_mismatch_V"] / s["trim_range_V"]
        for s in samples
        if s is not None and "scenario_sigma_mismatch_V" in s and "trim_range_V" in s
    ]
    sig_frac = float(sig[0]) if sig else None
    for v in VARIANTS:
        ok = [i for i in range(n) if posts[v][i] is not None and posts["B0"][i] is not None]
        xv = np.array([posts[v][i] for i in ok], dtype=float)
        xb = np.array([posts["B0"][i] for i in ok], dtype=float)
        key = f"{ISO}.{v}"
        out[f"{key}.n_pairs"] = float(len(ok))
        small = len(ok) < MIN_N_FACTOR
        out[f"{key}.suppressed_insufficient_n"] = 1.0 if small else 0.0
        exp = None
        if v in ("B2", "V1", "V2") and sig_frac is not None and out["tolerance_over_R"]:
            exp = (1.96 * sig_frac / out["tolerance_over_R"]) ** 2
        out[f"{key}.assumption_only_expectation"] = exp
        if small:
            for suffix in ("est", "lo", "hi"):
                out[f"{key}.factor.{suffix}"] = None
                out[f"{key}.p95_ratio.{suffix}"] = None
            out[f"{key}.observed_over_expectation"] = None
        else:
            ci = st.paired_bootstrap(xv, xb, baselines.iso_area_statistic)
            e08._put_ci(out, f"{key}.factor", ci)
            e08._put_ci(out, f"{key}.p95_ratio", st.paired_bootstrap(xv, xb, baselines.p95_ratio))
            out[f"{key}.observed_over_expectation"] = (
                None if exp is None or ci.estimate is None else ci.estimate / exp
            )
        for f in UNAVAILABLE_FIELDS:
            vals_f = [x for x in _col(samples, v, f) if x is not None]
            out[f"{v}.{f}"] = float(np.mean(vals_f)) if vals_f else None  # None unless computed
        n_in = len([x for x in _col(samples, v, "delay_s") if x is not None])
        out[f"{v}.overhead_circuit.n_in_table_range"] = float(n_in)
        for f in overhead.REL:
            rel = [x for x in _col(samples, v, f) if x is not None]
            out[f"{v}.{f}.mean"] = float(np.mean(rel)) if rel else None
            out[f"{v}.{f}.p95_abs"] = float(np.quantile(np.abs(rel), 0.95)) if rel else None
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
