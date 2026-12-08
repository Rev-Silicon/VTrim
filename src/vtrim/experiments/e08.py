"""E08 pipeline target: paired Monte Carlo of the trim offset across variants (F0 / F1-informed).

One job is one Monte Carlo sample index. Inside it the SAME latent mismatch draw (common random
numbers, VALIDATION 9.2) goes through every variant in ``VARIANTS``, so differences between
variants are paired. Labels are inherited from E07 (``vtrim.experiments.e07.LABELS``):
``mapping_status = unvalidated_mapping``, fidelity F1-informed F0, ``is_fixture`` true, offset
readout ``f0_linear_surrogate`` (no ngspice, the E06 offset search is not wired here). The
mismatch scale is an ASSUMED A_VT scenario (A-036, Q-DEV-01), not a measured value.

Variant models (all F0 surrogates on the E07 plant; every parameter assumed):

* B0, B1: no trim. Offset = latent mismatch + one read noise draw. B1's gate-control loss is NOT
  modelled (no evidence), so B0 and B1 differ only by their independent noise draws.
* B2: nonpolar bias trim, volatile and memoryless: P = P_MAX * clip(v / V_HI, -1, 1) set by the
  last pulse, same CF-ISPP controller, K from the n-tier row, trim_n column.
* V1: E07's segmented hysteron plant, K[n, trim_n].
* V2: shared electrode; both trim electrodes at the same P, so k_eff = sum of the n-tier row of
  K_Vth (cannot trim the two tiers independently). If |k_eff| is small the trim saturates and
  the failure is counted.
* Mapping (``mapping`` input, declared in ``SWEEPABLE``, default ``auto``, see E07): V1 and B2
  use the n-tier trim law of ``e07.resolve_mapping`` (K-map, or the M1 lookup when forced with
  ``m1_table``; both are wall variants, so ``auto`` keeps the K-map). V2's shared electrode has no
  M1 analogue (cross-tier coupling), so V2 keeps the K-map ratio ``k_shared / k_n`` and is scaled
  to the same trim range. The labels name the mapping each run used.
* UB: labelled oracle bound (uses the hidden mismatch): residual = max(|m| - reach, 0), signed
  like m. It is the E07 oracle, not a physical implementation.

The calibration controller sees observations only (A7). A missing result is ``None`` with a
status, never zero. Gate: refused (null metrics) unless E07's mapping allows downstream use.

Per-sample metric names ``<variant>.<field>``: ``pre_offset_V`` (first read), ``post_offset_V``
(independent verify read or the final read), ``converged``, ``pulses``, ``exposure_s``. Samples
also carry ``variants`` (status, stop reason) and ``draw_sha256`` (hash of the shared draw).
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from vtrim.analysis import statistics as st
from vtrim.calibration.controller import CFISPPConfig, CFISPPController
from vtrim.core.interfaces import Pulse, SimStatus
from vtrim.execution.executor import TargetOutput
from vtrim.experiments import e07

# Declared inputs (key -> unit); ``mapping`` is categorical, see the E07 docstring.
SWEEPABLE: dict[str, str] = {"mapping": e07.SWEEPABLE["mapping"]}
VARIANTS = ("B0", "B1", "B2", "V1", "V2", "UB")
CALIBRATED = ("B2", "V1", "V2")
# (a, b): paired difference a - b on shared sample indices. First entry is the primary (P).
PAIRS = (
    ("V1", "B0"), ("B1", "B0"), ("B2", "B0"), ("V2", "B0"), ("UB", "B0"),
    ("V2", "V1"), ("B2", "V1"),
)  # fmt: skip
CHANNEL_AREA_M2 = 16e-9 * 16e-9  # W*L of configs/devices V1 (assumed) for the implied A_VT
LABELS = {
    **e07.LABELS,
    "experiment": "E08",
    "rerun": "re-run when the M1 large-signal K map lands (#56); V1/V2 inherit the small-signal "
    "K-map error (about 13% at +1 uC/cm2, single-sided, #52), which rescales reach and tolerance",
    "ub_note": "UB is trivially 0 / 100% (|m| > R is a 3.3 sigma event; no read noise on UB post); "
    "not a result",
    "a_vt": "assumed scenario (A-036, Q-DEV-01); sigma_mismatch = SIGMA_MM_FRAC * trim range, "
    "never a measured value",
    "paired": "same latent mismatch draw for every variant; noise keyed by (sample, variant)",
}


class VolatileBiasPlant(e07.TrimPlant):
    """B2: P follows the last applied bias, no memory (volatile, no hysteresis)."""

    def __init__(self, k: float, mismatch_V: float, sigma_V: float, seed: int, **kw: Any) -> None:
        super().__init__(k, mismatch_V, sigma_V, seed, **kw)
        self._p = 0.0

    @property
    def P_C_per_m2(self) -> float:
        return self._p

    def apply(self, pulse: Pulse) -> None:
        self._p = self._p_max * float(np.clip(pulse.voltage_V / e07.V_HI, -1.0, 1.0))
        self.exposure_s += pulse.duration_s
        self.n_pulses += 1


def _vseed(seed: int, variant: str) -> int:
    ss = np.random.SeedSequence([seed, 3, VARIANTS.index(variant)])
    return int(ss.generate_state(1, dtype=np.uint64)[0])


def _entry(
    status: str, stop: str, pre: float | None, post: float | None, conv: bool,
    pulses: int, exposure_s: float,
) -> dict[str, Any]:  # fmt: skip
    return {
        "status": status, "stop_reason": stop, "pre_offset_V": pre, "post_offset_V": post,
        "converged": conv, "pulses": pulses, "exposure_s": exposure_s,
    }  # fmt: skip


def run_variants(
    mismatch_V: float, k_n: float, k_shared: float, seed: int, tol_V: float, reach_V: float,
    *, m1: e07.PlantModel | None = None,
) -> dict[str, dict[str, Any]]:  # fmt: skip
    """All variants on one shared latent mismatch. ``mismatch_V`` never reaches a controller.

    ``m1`` (a :class:`e07.PlantModel` from the M1 table) replaces the linear K-map plant of V1 and
    B2. V2 stays linear with ``k_shared`` (the caller passes it already scaled by the M1/K-map
    leverage ratio, so V2's own reach is |k_shared| P_max, about R) and the same clamped P_max.
    """
    sigma = e07.NOISE_FRAC * reach_V
    out: dict[str, dict[str, Any]] = {}
    for v in VARIANTS:
        vs = _vseed(seed, v)
        if v in ("B0", "B1"):
            r = float(np.random.default_rng([vs, 2]).normal(0.0, sigma))
            o = mismatch_V + r
            out[v] = _entry("ok", "no_trim", o, o, False, 0, 0.0)
        elif v == "UB":
            read = mismatch_V + float(np.random.default_rng([vs, 2]).normal(0.0, sigma))
            res = math.copysign(max(abs(mismatch_V) - reach_V, 0.0), mismatch_V)
            out[v] = _entry("ok", "oracle", read, res, abs(res) <= tol_V, 0, 0.0)
        else:
            plant_cls = VolatileBiasPlant if v == "B2" else e07.TrimPlant
            kw: dict[str, Any] = {}
            if m1 is not None and v in ("V1", "B2"):
                kw = {
                    "dvth_fn": m1.dvth_fn, "p_max_C_per_m2": m1.p_max_C_per_m2, "reach_V": reach_V,
                }  # fmt: skip
            elif m1 is not None:  # V2 under M1: scaled linear plant, its own actual reach
                kw = {"p_max_C_per_m2": m1.p_max_C_per_m2}
            plant = plant_cls(k_shared if v == "V2" else k_n, mismatch_V, sigma, vs, **kw)
            cfg = CFISPPConfig(
                e07.ELECTRODE, tol_V, e07.V_START, e07.DV_COARSE, e07.SHRINK, e07.DV_MIN,
                e07.V_MAX, e07.PULSE_S, sigma, sens_sign_prior=None,
            )  # fmt: skip
            res_c = e07.calibrate(plant, CFISPPController(cfg), e07.BUDGET, tol_V)
            pre = res_c.history.observations[0].offset_V
            out[v] = _entry(
                "ok" if res_c.final_offset_V is not None else SimStatus.FAILED.value,
                res_c.stop_reason, pre, res_c.final_offset_V, res_c.converged,
                res_c.pulses, res_c.exposure_s,
            )  # fmt: skip
    return out


def _metric_names() -> tuple[str, ...]:
    fields = (
        "pre_offset_V",
        "post_offset_V",
        "post_offset_over_R",
        "converged",
        "pulses",
        "exposure_s",
    )
    return tuple(f"{v}.{f}" for v in VARIANTS for f in fields)


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    """One paired Monte Carlo sample; ``seed`` is ``sample_seed(master, index)``."""
    unknown = sorted(set(inputs) - set(SWEEPABLE))
    if unknown:
        raise ValueError(f"unknown input keys {unknown}; allowed {sorted(SWEEPABLE)}")
    option = str(inputs.get("mapping", e07.MAPPING_DEFAULT))
    choices = {v: e07.resolve_mapping(option, v) for v in ("V1", "V2", "B2")}
    ch = choices["V1"]  # V1 and B2 share a geometry class; V2 follows V1's choice below
    v2_status = (
        "m1_scaled_k_map_ratio_wall_unvalidated" if ch.used == "m1_table" else ch.mapping_status
    )
    labels = {
        **LABELS,
        "mapping_status": ch.mapping_status,
        "mapping_status_by_variant": {
            "V1": ch.mapping_status,
            "B2": ch.mapping_status,
            "V2": v2_status,
        },
        "mapping_used": ch.used,
        "mapping_option": option,
        "mapping_by_variant": {
            "V1": ch.used,
            "B2": ch.used,
            "V2": "k_map" if ch.used == "m1_table" else ch.used,  # V2: K-map ratio, see docstring
        },
    }
    base: dict[str, Any] = {
        "labels": labels,
        "mapping_choice": {v: c.record() for v, c in choices.items()},
    }
    if ch.used == "refused":
        return TargetOutput(
            dict.fromkeys(_metric_names()), {}, (ch.reason,),
            {**base, "sample": {"stop_reason": "refused"}},
        )  # fmt: skip
    bundle = e07.build_mapping()  # V2 and the K-map path need the K-map
    m = bundle.mapping
    base["mapping"] = {
        "status": m.status.value,
        "mapping_status": m.mapping_status,
        "downstream_use_allowed": m.downstream_use_allowed,
        "provenance_detail": m.provenance_detail,
        "gci_fine_max": bundle.gci_fine_max,
        "gci_limit": e07.GCI_LIMIT,
    }
    if not m.downstream_use_allowed or m.K_Vth_V_m2_per_C is None:
        why = f"refused: downstream_use_not_allowed ({m.status.value}: {m.provenance_detail})"
        return TargetOutput(
            dict.fromkeys(_metric_names()), {}, (why,),
            {**base, "sample": {"stop_reason": "refused"}},
        )  # fmt: skip
    k_row = np.asarray(m.K_Vth_V_m2_per_C, dtype=float)[0]
    k_n, k_shared = float(k_row[0]), float(k_row.sum())
    k_n_kmap = k_n
    model = None
    if ch.used == "m1_table":
        assert ch.table is not None
        model = e07.m1_model(ch.table)
        k_n = model.k_eff_V_m2_per_C
        k_shared = k_shared * (k_n / k_n_kmap)  # V2 keeps the K-map ratio k_shared / k_n
    else:
        model = e07.k_map_model(k_n, e07.P_MAX_C_PER_M2)
    base["mapping_choice"] = {**base["mapping_choice"], "plant": model.record()}
    if model.clamped:
        base["labels"] = {**base["labels"], "p_max_clamp": model.record()["note"]}
    reach = model.reach_V
    sigma_mm = e07.SIGMA_MM_FRAC * reach
    mismatch = float(np.random.default_rng([seed, 1]).normal(0.0, sigma_mm))  # shared draw
    tol = e07.TOL_FRAC * reach
    res = run_variants(
        mismatch, k_n, k_shared, seed, tol, reach, m1=model if ch.used == "m1_table" else None
    )
    metrics: dict[str, float | None] = {}
    for v, r in res.items():
        metrics[f"{v}.pre_offset_V"] = r["pre_offset_V"]
        metrics[f"{v}.post_offset_V"] = r["post_offset_V"]
        metrics[f"{v}.post_offset_over_R"] = (
            None if r["post_offset_V"] is None else r["post_offset_V"] / reach
        )
        metrics[f"{v}.converged"] = 1.0 if r["converged"] else 0.0
        metrics[f"{v}.pulses"] = float(r["pulses"])
        metrics[f"{v}.exposure_s"] = r["exposure_s"]
    sample = {
        "stop_reason": "ok",
        "mapping_used": ch.used,
        "variants": {v: {k: r[k] for k in ("status", "stop_reason")} for v, r in res.items()},
        "draw_sha256": hashlib.sha256(repr(mismatch).encode()).hexdigest(),
        "trim_range_V": reach,
        "tolerance_V": tol,
        "tolerance_over_R": tol / reach,
        "v2_actual_reach_V": abs(k_shared) * model.p_max_C_per_m2,
        "scenario_sigma_mismatch_V": sigma_mm,
        "scenario_implied_A_VT_V_m_if_pelgrom": sigma_mm * math.sqrt(CHANNEL_AREA_M2),
        "k_n_V_m2_per_C": k_n,
        "k_shared_V_m2_per_C": k_shared,
        "latent_mismatch_V_post_hoc_oracle_only": mismatch,
    }
    failed = tuple(
        f"{v}: nonconverged: {res[v]['stop_reason']}" for v in CALIBRATED if not res[v]["converged"]
    )
    return TargetOutput(metrics, {}, failed, {**base, "sample": sample})


# ----------------------------------------------------------------------------- aggregate


def _col(samples: Sequence[dict[str, Any] | None], v: str, field: str) -> list[float | None]:
    """Per requested sample: the value, or None for a crashed, refused or invalid sample."""
    return [None if s is None else s.get("metrics", {}).get(f"{v}.{field}") for s in samples]


def _p95_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.quantile(np.abs(a), 0.95) - np.quantile(np.abs(b), 0.95))


def _sigma_ratio(a: np.ndarray, b: np.ndarray) -> float:
    return float(a.std(ddof=1) / b.std(ddof=1))


def _mean_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean(np.abs(a)) - np.mean(np.abs(b)))


def _put_ci(out: dict[str, float | None], key: str, ci: st.PairedCI) -> None:
    out[f"{key}.est"], out[f"{key}.lo"], out[f"{key}.hi"] = ci.estimate, ci.low, ci.high
    out[f"{key}.ci_is_bca"] = 1.0 if ci.method == "bca" else 0.0


def _pair_stats(
    out: dict[str, float | None], name: str, a: list[float | None], b: list[float | None]
) -> None:
    n = len(a)
    ok = [i for i in range(n) if a[i] is not None and b[i] is not None]
    xa = np.array([a[i] for i in ok], dtype=float)
    xb = np.array([b[i] for i in ok], dtype=float)
    out[f"{name}.n_pairs"] = float(len(ok))
    out[f"{name}.n_pairs_lost"] = float(n - len(ok))  # per-config split: see <variant>.n_invalid
    _put_ci(out, f"{name}.p95_abs_diff_V", st.paired_bootstrap(xa, xb, _p95_diff))
    _put_ci(out, f"{name}.sigma_ratio", st.paired_bootstrap(xa, xb, _sigma_ratio))
    _put_ci(out, f"{name}.mean_abs_diff_V", st.paired_bootstrap(xa, xb, _mean_abs_diff))
    rho = None
    if len(ok) > 2 and xa.std() > 0 and xb.std() > 0:
        rho = float(np.corrcoef(xa, xb)[0, 1])
    out[f"{name}.rho_post"] = rho
    # Unconditional (worst-case imputed): an invalid sample is |O| = +inf; None if undefined.
    qa = st.abs_quantile_unconditional([None if v is None else abs(v) for v in a], 0.95)
    qb = st.abs_quantile_unconditional([None if v is None else abs(v) for v in b], 0.95)
    out[f"{name}.p95_abs_diff_unconditional_V"] = None if qa is None or qb is None else qa - qb


def aggregate(samples: Sequence[dict[str, Any] | None]) -> dict[str, float | None]:
    """Run-level paired statistics over ALL requested samples (``None`` = crashed job).

    Failures stay in every denominator: success rate = successes / n_requested (Wilson CI); a
    sample without a valid final read is "invalid" and counts as |O| = +inf in unconditional
    quantiles. Conditional stats use valid samples only and are labelled by ``n_valid``. Paired
    CIs use complete pairs (both variants valid); the lost pairs are counted. Pre/post paired
    differences are reported for the calibrated variants.
    """
    n = len(samples)
    out: dict[str, float | None] = {
        "n_samples": float(n),
        "n_crashed": float(sum(1 for s in samples if s is None)),
        "n_refused": float(
            sum(1 for s in samples if s is not None and s.get("stop_reason") == "refused")
        ),
    }
    tol = [s["tolerance_V"] for s in samples if s is not None and "tolerance_V" in s]
    out["tolerance_V"] = float(tol[0]) if tol else None
    rr = [s["trim_range_V"] for s in samples if s is not None and "trim_range_V" in s]
    out["trim_range_V"] = float(rr[0]) if rr else None
    out["tolerance_over_R"] = float(tol[0]) / float(rr[0]) if rr and tol else None
    posts: dict[str, list[float | None]] = {}
    pres: dict[str, list[float | None]] = {}
    for v in VARIANTS:
        post, pre = _col(samples, v, "post_offset_V"), _col(samples, v, "pre_offset_V")
        posts[v], pres[v] = post, pre
        valid = [x for x in post if x is not None]
        n_succ = sum(
            1 for x in valid if out["tolerance_V"] is not None and abs(x) <= out["tolerance_V"]
        )
        out[f"{v}.n_valid"] = float(len(valid))
        out[f"{v}.n_invalid"] = float(n - len(valid))
        out[f"{v}.n_success"] = float(n_succ)
        out[f"{v}.success_rate"] = n_succ / n if n else None
        w = st.wilson_interval(n_succ, n)
        out[f"{v}.success_wilson_lo"], out[f"{v}.success_wilson_hi"] = (
            (None, None) if w is None else w
        )
        for tag, col in (("post", post), ("pre", pre)):
            d = st.describe([abs(x) for x in col if x is not None])
            for k in ("mean", "std", "median", "p95"):
                out[f"{v}.{tag}_abs_V.{k}_conditional"] = d[k]
            out[f"{v}.{tag}_abs_V.n_valid"] = d["n"]
            absc = [None if x is None else abs(x) for x in col]
            out[f"{v}.{tag}_abs_V.median_unconditional"] = st.abs_quantile_unconditional(absc, 0.5)
            out[f"{v}.{tag}_abs_V.p95_unconditional"] = st.abs_quantile_unconditional(absc, 0.95)
        pn = [x for x in _col(samples, v, "post_offset_over_R") if x is not None]
        dn = st.describe([abs(x) for x in pn])
        for k in ("median", "p95"):
            out[f"{v}.post_abs_over_R.{k}_conditional"] = dn[k]
        out[f"{v}.post_signed_V.std_conditional"] = st.describe(valid)["std"]
        pulses = [x for x in _col(samples, v, "pulses") if x is not None]
        out[f"{v}.pulses.mean"] = float(np.mean(pulses)) if pulses and v in CALIBRATED else None
        recs = [s for s in samples if s is not None and "variants" in s]
        if v in CALIBRATED:
            out[f"{v}.n_converged"] = float(
                sum(1 for x in _col(samples, v, "converged") if x == 1.0)
            )
            for reason in sorted({r["variants"][v]["stop_reason"] for r in recs}):
                out[f"{v}.n_stop.{reason}"] = float(
                    sum(1 for r in recs if r["variants"][v]["stop_reason"] == reason)
                )
    for a, b in PAIRS:
        _pair_stats(out, f"diff.{a}_vs_{b}", posts[a], posts[b])
    for v in CALIBRATED:
        _pair_stats(out, f"diff.{v}_post_vs_pre", posts[v], pres[v])
    if any(isinstance(x, float) and math.isnan(x) for x in out.values()):
        raise ValueError("NaN in aggregate metrics")
    return out
