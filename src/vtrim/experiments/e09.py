"""E09 pipeline target: reliability SCENARIOS on the E08 V1 post-trim state (F0 fixture).

Per sample: the E08 V1 trim (same shared mismatch draw, same V1 seed stream, so ``pre`` equals
E08's V1 post offset exactly: V-E09-3), then explicit scenarios applied in this fixed order to the
post-trim relay state, then an independent read, then a re-trim (bidirectional CF-ISPP, observations
only) and a final read:

1. retention: lose ``retention_loss_frac`` of the retained polarization (needs ``elapsed_time_s``
   too; elapsed time is a label, there is no kinetic law);
2. imprint: shift both switching thresholds by ``imprint_shift_V`` and relax at zero bias;
3. quasi-static read disturb at ``read_bias_V`` (A-030); the time-dependent part is "unavailable"
   unless ``read_pulse_s``, ``n_reads`` and ``kinetics_set`` are all given (see below), never zero;
4. additive offset drift ``drift_frac * R`` (R = trim range).

Time-dependent read disturb (A-062, ``reliability/kinetics.py``): after the quasi-static read, the
relays still opposing the read polarity are exposed to cumulative time ``n_reads * read_pulse_s``
under set A (Merz/KAI) and/or set B (inferred-form NLS, no distribution width) from
``configs/materials/hzo.yaml``, field E = V/t_FE (uniform; no depolarization or dielectric
division). ``kinetics_set = both`` runs two separate branches from the same state and reports
prefixed ``kin.<set>.`` keys: flips, true and measured offset change, within-tolerance share after
the disturb, re-trim recovery, and the ``extrapolated`` flag. Delta = kinetic-disturbed minus
post-scenario state. The write path stays quasi-static (A-020).

Every scenario input is an assumed sensitivity value (A-018): no defaults, no lifetime claim. A
scenario whose input is absent is NOT applied (status "not_applied"); at least one is required and
retention needs both of its inputs, otherwise the job raises. Labels are inherited from E07/E08:
``unvalidated_mapping``, F1-informed F0, ``is_fixture`` true, ``f0_linear_surrogate`` readout.

Per-sample metrics: ``pre_offset_V``, ``scn_offset_V`` (read after scenarios), ``retrim_offset_V``,
``pre_converged``, ``retrim_converged``, ``retrim_pulses``, ``retrim_exposure_s``, and relay flip
counts per scenario (None when the scenario is not applied). A missing read is None, never 0.

Two views (both reported, clearly named). MEASURED: the noisy reads above, what a controller or a
test bench would see. TRUE (``*_true_offset_V``): the noise-free state offset
``mismatch + k P + drift``, ORACLE-ONLY (post-hoc, uses the hidden mismatch, never visible to a
controller). Scenario effects (paired deltas, the degraded set, recovery) are computed on the TRUE
view; a sample is "true-degraded" if it is within tolerance at pre and out of tolerance after the
scenario. Read-noise floor: sigma = NOISE_FRAC * R = tol / 8, about 0.5 mV at the current
tolerance (4.1 mV), so MEASURED within-tolerance counts can change between two reads of an
identical state (e.g. a 0-loss scenario); that is noise, not a scenario effect.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from vtrim.analysis import statistics as st
from vtrim.calibration.controller import CFISPPConfig, CFISPPController
from vtrim.core.config import REPO_ROOT
from vtrim.core.interfaces import Observation, SimStatus
from vtrim.execution.executor import TargetOutput
from vtrim.execution.loading import load_yaml
from vtrim.experiments import e07, e08
from vtrim.reliability import kinetics, retention, scenarios

SWEEPABLE: dict[str, str] = {
    "retention_loss_frac": "1",  # fraction of retained trim polarization lost, in [0, 1]
    "elapsed_time_s": "s",  # label for the retention scenario (not mapped to the loss)
    "imprint_shift_V": "V",  # shift of both relay thresholds (signed; > 0 favours s = -1)
    "read_bias_V": "V",  # quasi-static read bias on the trim terminal (signed)
    "drift_frac": "1",  # additive offset drift as a signed fraction of the trim range R
    # time-dependent read disturb (A-062): all three plus read_bias_V, or none
    "read_pulse_s": "s",  # duration of one read pulse
    "n_reads": "1",  # number of reads (integer >= 0); cumulative time = n_reads * read_pulse_s
    "kinetics_set": "enum:" + "|".join((*kinetics.SETS, "both")),
}
KINETICS_KEYS = ("read_pulse_s", "n_reads", "kinetics_set")
HZO_YAML = REPO_ROOT / "configs" / "materials" / "hzo.yaml"
RETENTION_KEYS = ("retention_loss_frac", "elapsed_time_s")
LABELS = {
    **e08.LABELS,
    "experiment": "E09",
    "scenario_classification": "assumed",
    "scenario_note": "sensitivity scenarios (A-018), not fitted models; no lifetime claim; "
    "elapsed time is a label, there is no kinetic law (Q-FE-07)",
    "order": "retention, imprint (+ zero-bias relaxation), read disturb, drift; then re-trim",
    "read_disturb_time_dependent": scenarios.TIME_DEPENDENT_DISTURB["status"],  # unless kinetics
    "paired": "pre state is E08's V1 state for the same sample seed; noise keyed (seed, 6)",
}
_METRICS = (
    "pre_offset_V", "scn_offset_V", "retrim_offset_V", "pre_converged", "retrim_converged",
    "retrim_pulses", "retrim_exposure_s", "retention_flips", "imprint_flips", "disturb_flips",
    "pre_true_offset_V", "scn_true_offset_V", "retrim_true_offset_V", "retrim_controller_limited",
)  # fmt: skip


def resolve_scenario(inputs: dict[str, Any]) -> dict[str, Any]:
    # Deliberately duplicates sweep.resolve_inputs validation because imprint, read bias and drift
    # are signed; replace with a `signed=` option after PR #60 merges.
    """Validate scenario inputs: known keys, finite numbers, no defaults, >= 1 scenario."""
    unknown = sorted(set(inputs) - set(SWEEPABLE))
    if unknown:
        raise ValueError(f"unknown input keys {unknown}; allowed {sorted(SWEEPABLE)}")
    out: dict[str, Any] = {}
    for k, v in inputs.items():
        if k == "kinetics_set":
            if v not in (*kinetics.SETS, "both"):
                raise ValueError(f"kinetics_set must be {(*kinetics.SETS, 'both')}, got {v!r}")
            out[k] = v
            continue
        if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
            raise ValueError(f"input {k!r} must be a finite number, got {v!r}")
        out[k] = float(v)
    has = [k in out for k in RETENTION_KEYS]
    if any(has) and not all(has):
        raise ValueError("retention needs both retention_loss_frac and elapsed_time_s (no default)")
    if all(has) and not 0.0 <= out["retention_loss_frac"] <= 1.0:
        raise ValueError("retention_loss_frac must be in [0, 1]")
    if all(has) and out["elapsed_time_s"] <= 0.0:
        raise ValueError("elapsed_time_s must be > 0")
    hk = [k in out for k in KINETICS_KEYS]
    if any(hk) and not all(hk):
        raise ValueError(f"time-dependent disturb needs all of {KINETICS_KEYS} (no defaults)")
    if all(hk):
        if "read_bias_V" not in out:
            raise ValueError("time-dependent disturb needs read_bias_V (the read field)")
        if not out["read_pulse_s"] > 0.0:
            raise ValueError("read_pulse_s must be > 0")
        n = out["n_reads"]
        if n < 0.0 or n != round(n):
            raise ValueError("n_reads must be a non-negative integer")
    if not out:
        raise ValueError(
            "E09 needs at least one explicit scenario input (--set / --sweep): "
            f"{sorted(SWEEPABLE)}; there are no defaults (A-018)"
        )
    return out


class ScenarioPlant(e07.TrimPlant):
    """The post-trim plant after scenarios: same mismatch and K, new relay state/thresholds,
    additive drift and a fresh noise stream."""

    def __init__(
        self, base: e07.TrimPlant, s: Any, up: Any, down: Any, drift_V: float, seed: int
    ) -> None:
        super().__init__(base._k, base._mismatch_V, base._sigma_V, seed, base._p_max)
        self._s, self._up, self._down = s.copy(), up.copy(), down.copy()
        self._drift_V = drift_V
        self._noise = np.random.default_rng([seed, 6])

    def measure(self, pulse_id: int | None) -> Observation:
        e = (
            self._mismatch_V + self.dVth_trim_V + self._drift_V
            + float(self._noise.normal(0.0, self._sigma_V))
        )  # fmt: skip
        return Observation(pulse_id, self.exposure_s, e, self._sigma_V, SimStatus.OK)


CONTROLLER_LIMITED_REASON = "saturation"
CONTROLLER_LIMITED_NOTE = (
    "re-trim stop reason 'saturation' is classified controller_limited: the known CF-ISPP "
    "one-polarity probing limitation (with sens_sign_prior=None and every relay at +1 it probes "
    "positive pulses only and never tries negative ones); not 'not recovered', excluded from the "
    "recovery fraction"
)


def is_controller_limited(stop_reason: str) -> bool:
    """True when a re-trim stopped on the CF-ISPP one-polarity saturation limitation."""
    return stop_reason == CONTROLLER_LIMITED_REASON


def _true_offset_V(plant: e07.TrimPlant, drift_V: float = 0.0) -> float:
    """ORACLE-ONLY noise-free state offset (post-hoc; uses the hidden mismatch)."""
    return plant._mismatch_V + plant.dVth_trim_V + drift_V


def load_kinetics(set_name: str) -> tuple[kinetics.Law, float]:
    """One kinetics set and the FE thickness (m) from configs/materials/hzo.yaml (no defaults)."""
    doc = load_yaml(HZO_YAML)
    vals = {r["parameter_id"]: r for r in doc["parameters"]}
    pre = f"hzo.switching_kinetics.{set_name}."
    members = {k: r["value"] for k, r in vals.items() if k.startswith(pre)}
    law = kinetics.law_from_params(set_name, members)
    t = vals["hzo.thickness_nominal"]
    if t["value"] is None or t["unit"] != "m":
        raise ValueError("hzo.thickness_nominal must be resolved, in m")
    return law, float(t["value"])


def _kinetic_branch(
    law: kinetics.Law, t_FE: float, plant: e07.TrimPlant, s: Any, up: Any, down: Any,
    drift_V: float, p: dict[str, Any], seed: int, tol: float, sigma: float,
    scn_true: float, scn_meas: float | None,
) -> tuple[dict[str, float | None], dict[str, Any]]:  # fmt: skip
    """Apply the time-dependent disturb for one set to the post-scenario state, read, re-trim.

    The set's state starts from the same post-scenario relay state (so ``both`` is two paired
    branches, never a mixture). Returns (prefixed metrics, record)."""
    v = p["read_bias_V"]
    pos = v >= 0.0
    sus = (s == -1) if pos else (s == 1)
    cum_t = p["n_reads"] * p["read_pulse_s"]
    u = np.random.default_rng([seed, 8]).random(s.shape[0])  # common across sets and inputs
    flips, rec = kinetics.kinetic_disturb(
        law,
        s,
        susceptible=sus,
        read_bias_V=v,
        t_FE_m=t_FE,
        cumulative_time_s=cum_t,
        read_pulse_s=p["read_pulse_s"],
        u=u,
    )
    s2 = np.where(flips, -s, s).astype(np.int8)
    pl = ScenarioPlant(plant, s2, up, down, drift_V, seed)
    pl._noise = np.random.default_rng([seed, 7, kinetics.SETS.index(law.name)])
    time_flag = law.extrapolation(abs(v) / t_FE, p["read_pulse_s"])
    rec["extrapolated_read_pulse"] = time_flag.time
    rec["extrapolated"] = bool(rec["extrapolated"] or time_flag.time)
    k = f"kin.{law.name}."
    m: dict[str, float | None] = {}
    m[k + "flips"] = float(flips.sum())
    m[k + "scn_true_offset_V"] = _true_offset_V(pl, drift_V)
    m[k + "scn_offset_V"] = pl.measure(None).offset_V
    m[k + "delta_true_V"] = _true_offset_V(pl, drift_V) - scn_true
    kin_meas = m[k + "scn_offset_V"]
    m[k + "delta_measured_V"] = (
        None if kin_meas is None or scn_meas is None else kin_meas - scn_meas
    )
    rt = e07.calibrate(pl, _controller(tol, sigma), e07.BUDGET, tol)
    m[k + "retrim_offset_V"] = rt.final_offset_V
    m[k + "retrim_true_offset_V"] = _true_offset_V(pl, drift_V)
    m[k + "retrim_converged"] = 1.0 if rt.converged else 0.0
    m[k + "retrim_controller_limited"] = 1.0 if is_controller_limited(rt.stop_reason) else 0.0
    m[k + "extrapolated"] = 1.0 if rec["extrapolated"] else 0.0
    rec["retrim_stop_reason"] = rt.stop_reason
    rec["retrim_controller_limited"] = is_controller_limited(rt.stop_reason)
    return m, rec


def _controller(tol: float, sigma: float) -> CFISPPController:
    return CFISPPController(
        CFISPPConfig(
            e07.ELECTRODE,
            tol,
            e07.V_START,
            e07.DV_COARSE,
            e07.SHRINK,
            e07.DV_MIN,
            e07.V_MAX,
            e07.PULSE_S,
            sigma,
            sens_sign_prior=None,
        )  # fmt: skip
    )


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    """One sample; ``seed`` is ``sample_seed(master, index)`` (same as E08)."""
    p = resolve_scenario(inputs)
    bundle = e07.build_mapping()
    m = bundle.mapping
    base: dict[str, Any] = {
        "labels": {
            **LABELS,
            **(
                {
                    "read_disturb_time_dependent": "scenario_applied (A-062): "
                    + str(p["kinetics_set"]),
                    "kinetics_note": "assumed literature scenario sets, never mixed; set B form "
                    "inferred, no distribution width; uniform field E = V/t_FE; F0 voltage-domain "
                    "relays; relay coupling is an unsourced F0 assumption (A-062: every at-risk "
                    "relay sees E_read, spread only through shared draws u); severe stress "
                    "scenario at 1.5 V on 10 nm (above the configured coercive fields), not a "
                    "realistic read; A-030 stays open; " + CONTROLLER_LIMITED_NOTE + "; "
                    "no lifetime claim",
                }
                if "kinetics_set" in p
                else {}
            ),
        },
        "inputs": p,
        "scenario_classification": "assumed",
        "mapping": {
            "status": m.status.value,
            "mapping_status": m.mapping_status,
            "downstream_use_allowed": m.downstream_use_allowed,
            "provenance_detail": m.provenance_detail,
            "gci_fine_max": bundle.gci_fine_max,
            "gci_limit": e07.GCI_LIMIT,
        },
    }
    if not m.downstream_use_allowed or m.K_Vth_V_m2_per_C is None:
        why = f"refused: downstream_use_not_allowed ({m.status.value}: {m.provenance_detail})"
        return TargetOutput(
            dict.fromkeys(_METRICS), {}, (why,), {**base, "sample": {"stop_reason": "refused"}}
        )  # fmt: skip
    k_n = float(np.asarray(m.K_Vth_V_m2_per_C, dtype=float)[0][0])
    reach = abs(k_n) * e07.P_MAX_C_PER_M2
    mismatch = float(np.random.default_rng([seed, 1]).normal(0.0, e07.SIGMA_MM_FRAC * reach))
    tol = e07.TOL_FRAC * reach
    sigma = e07.NOISE_FRAC * reach
    # E08's V1 trim, reproduced with its seed stream (pairing; tested against e08.run_variants)
    plant = e07.TrimPlant(k_n, mismatch, sigma, e08._vseed(seed, "V1"))
    res = e07.calibrate(plant, _controller(tol, sigma), e07.BUDGET, tol)
    metrics: dict[str, float | None] = dict.fromkeys(_METRICS)
    metrics["pre_offset_V"] = res.final_offset_V
    metrics["pre_true_offset_V"] = _true_offset_V(plant)
    metrics["pre_converged"] = 1.0 if res.converged else 0.0
    sample: dict[str, Any] = {
        "stop_reason": "ok",
        "pre_stop_reason": res.stop_reason,
        "trim_range_V": reach,
        "tolerance_V": tol,
        "draw_sha256": hashlib.sha256(repr(mismatch).encode()).hexdigest(),
        "scenario_status": {},
        "read_disturb_time_dependent": scenarios.TIME_DEPENDENT_DISTURB,
        "retrim_controller_limited_note": CONTROLLER_LIMITED_NOTE,
        "P_post_trim_C_per_m2": plant.P_C_per_m2,
        "latent_mismatch_V_post_hoc_oracle_only": mismatch,
    }
    s, up, down = plant._s.copy(), plant._up.copy(), plant._down.copy()
    status = sample["scenario_status"]
    if "retention_loss_frac" in p:
        r = retention.apply_retention_loss(
            s, elapsed_time_s=p["elapsed_time_s"], loss_fraction=p["retention_loss_frac"],
            rng=np.random.default_rng([seed, 5]),
        )  # fmt: skip
        s, metrics["retention_flips"], status["retention"] = r.s, float(r.flips), "applied"
    else:
        status["retention"] = "not_applied"
    if "imprint_shift_V" in p:
        s, up, down, nf = scenarios.apply_imprint(s, up, down, shift_V=p["imprint_shift_V"])
        metrics["imprint_flips"], status["imprint"] = float(nf), "applied"
    else:
        status["imprint"] = "not_applied"
    if "read_bias_V" in p:
        s, nf = scenarios.apply_read_disturb(s, up, down, read_bias_V=p["read_bias_V"])
        metrics["disturb_flips"], status["read_disturb_quasi_static"] = float(nf), "applied"
    else:
        status["read_disturb_quasi_static"] = "not_applied"
    drift_V = p.get("drift_frac", 0.0) * reach
    status["drift"] = "applied" if "drift_frac" in p else "not_applied"
    scn = ScenarioPlant(plant, s, up, down, drift_V, seed)
    sample["P_after_scenario_C_per_m2"] = scn.P_C_per_m2
    kin_sets: tuple[str, ...] = ()
    if "kinetics_set" in p:
        kin_sets = kinetics.SETS if p["kinetics_set"] == "both" else (p["kinetics_set"],)
    scn_true = _true_offset_V(scn, drift_V)
    scn_meas = scn.measure(None).offset_V  # independent read after the scenarios
    metrics["scn_true_offset_V"], metrics["scn_offset_V"] = scn_true, scn_meas
    rt = e07.calibrate(scn, _controller(tol, sigma), e07.BUDGET, tol)
    metrics["retrim_offset_V"] = rt.final_offset_V
    kin_rec: dict[str, Any] = {}
    for name in kin_sets:  # each set branches from the same post-scenario state; never mixed
        law, t_FE = load_kinetics(name)
        km, kin_rec[name] = _kinetic_branch(
            law, t_FE, plant, s, up, down, drift_V, p, seed, tol, sigma,
            scn_true, scn_meas,
        )  # fmt: skip
        metrics.update(km)
        kin_rec[name]["thickness_m"] = t_FE
    if kin_rec:
        sample["read_disturb_time_dependent"] = {
            "status": "scenario_applied",
            "assumed": "A-062; uniform field E = V/t_FE, F0 voltage-domain relays",
            "sets": kin_rec,
        }
    metrics["retrim_true_offset_V"] = _true_offset_V(scn, drift_V)
    metrics["retrim_converged"] = 1.0 if rt.converged else 0.0
    metrics["retrim_controller_limited"] = 1.0 if is_controller_limited(rt.stop_reason) else 0.0
    metrics["retrim_pulses"] = float(rt.pulses)
    metrics["retrim_exposure_s"] = rt.exposure_s
    sample["retrim_stop_reason"] = rt.stop_reason
    failed: list[str] = []
    if not res.converged:
        failed.append(f"pre: nonconverged: {res.stop_reason}")
    if not rt.converged:
        failed.append(f"retrim: nonconverged: {rt.stop_reason}")
    return TargetOutput(metrics, {}, tuple(failed), {**base, "sample": sample})


# ----------------------------------------------------------------------------- aggregate


def _col(samples: Sequence[dict[str, Any] | None], name: str) -> list[float | None]:
    return [None if s is None else s.get("metrics", {}).get(name) for s in samples]


def _p95_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.quantile(np.abs(a), 0.95) - np.quantile(np.abs(b), 0.95))


def _mean_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean(np.abs(a)) - np.mean(np.abs(b)))


def _put_ci(out: dict[str, float | None], key: str, ci: st.PairedCI) -> None:
    out[f"{key}.est"], out[f"{key}.lo"], out[f"{key}.hi"] = ci.estimate, ci.low, ci.high


def _wilson(out: dict[str, float | None], key: str, k: int, n: int) -> None:
    w = st.wilson_interval(k, n)
    out[f"{key}.wilson_lo"], out[f"{key}.wilson_hi"] = (None, None) if w is None else w


def _view(
    out: dict[str, float | None],
    prefix: str,
    cols: dict[str, list[float | None]],
    tol: float | None,
    n: int,
    limited: list[float | None] | None = None,
) -> None:
    """One view's statistics under ``prefix`` (``measured.`` = noisy reads, ``true.`` = oracle-only
    noise-free state offsets). Degraded = within tolerance at pre and out of tolerance after the
    scenario, in this view; recovery = share of those within tolerance after re-trim."""
    for tag, col in cols.items():
        valid = [abs(x) for x in col if x is not None]
        d = st.describe(valid)
        out[f"{prefix}{tag}.n_valid"] = float(len(valid))
        out[f"{prefix}{tag}.n_invalid"] = float(n - len(valid))
        for k in ("mean", "std", "median", "p95"):
            out[f"{prefix}{tag}_abs_V.{k}_conditional"] = d[k]
        absc = [None if x is None else abs(x) for x in col]
        out[f"{prefix}{tag}_abs_V.median_unconditional"] = st.abs_quantile_unconditional(absc, 0.5)
        out[f"{prefix}{tag}_abs_V.p95_unconditional"] = st.abs_quantile_unconditional(absc, 0.95)
        k_in = sum(1 for x in valid if tol is not None and x <= tol)
        out[f"{prefix}{tag}.n_within_tol"] = float(k_in)
        out[f"{prefix}{tag}.frac_within_tol"] = k_in / n if n else None
        _wilson(out, f"{prefix}{tag}.frac_within_tol", k_in, n)
    for a, b in (("scn", "pre"), ("retrim", "pre"), ("retrim", "scn")):
        ok = [i for i in range(n) if cols[a][i] is not None and cols[b][i] is not None]
        xa = np.array([cols[a][i] for i in ok], dtype=float)
        xb = np.array([cols[b][i] for i in ok], dtype=float)
        key = f"{prefix}diff.{a}_vs_{b}"
        out[f"{key}.n_pairs"], out[f"{key}.n_pairs_lost"] = float(len(ok)), float(n - len(ok))
        _put_ci(out, f"{key}.p95_abs_diff_V", st.paired_bootstrap(xa, xb, _p95_diff))
        _put_ci(out, f"{key}.mean_abs_diff_V", st.paired_bootstrap(xa, xb, _mean_abs_diff))

    def _out(tag: str, i: int) -> bool:  # valid value outside tolerance
        x = cols[tag][i]
        return x is not None and tol is not None and abs(x) > tol

    def _in(tag: str, i: int) -> bool:  # valid value within tolerance
        x = cols[tag][i]
        return x is not None and tol is not None and abs(x) <= tol

    lim = limited if limited is not None else [None] * n
    degraded_all = [i for i in range(n) if _in("pre", i) and _out("scn", i)]
    # controller_limited re-trims (CF-ISPP one-polarity saturation) are excluded from recovery
    degraded = [i for i in degraded_all if lim[i] != 1.0]
    out[f"{prefix}retrim_recovery.n_controller_limited"] = float(len(degraded_all) - len(degraded))
    rec_k = sum(1 for i in degraded if _in("retrim", i))
    out[f"{prefix}n_degraded_by_scenario"] = float(len(degraded_all))
    out[f"{prefix}retrim_recovery.n_recovered"] = float(rec_k)
    out[f"{prefix}retrim_recovery.fraction"] = rec_k / len(degraded) if degraded else None
    if degraded:
        _wilson(out, f"{prefix}retrim_recovery.fraction", rec_k, len(degraded))
    else:
        out[f"{prefix}retrim_recovery.fraction.wilson_lo"] = None
        out[f"{prefix}retrim_recovery.fraction.wilson_hi"] = None


def aggregate(samples: Sequence[dict[str, Any] | None]) -> dict[str, float | None]:
    """Run-level metrics over ALL requested samples (``None`` = crashed job).

    Failures stay in every denominator. Rates are over n_requested; conditional statistics use
    valid reads only and are labelled by ``n_valid``; unconditional quantiles impute +inf for an
    invalid read. Paired CIs use samples valid in both stages (the lost pairs are counted).
    Statistics are reported in two views, ``measured.`` (noisy reads) and ``true.`` (ORACLE-ONLY
    noise-free state offsets). Degraded = within tolerance at pre and out of tolerance after the
    scenario (same view). Recovery fraction = share of degraded samples within tolerance after
    re-trim (invalid reads count as not recovered; None if none degraded).
    """
    n = len(samples)
    recs = [s for s in samples if s is not None and "tolerance_V" in s]
    tols = [s["tolerance_V"] for s in recs]
    tol = float(tols[0]) if tols else None
    out: dict[str, float | None] = {
        "n_samples": float(n),
        "n_crashed": float(sum(1 for s in samples if s is None)),
        "n_refused": float(
            sum(1 for s in samples if s is not None and s.get("stop_reason") == "refused")
        ),
        "tolerance_V": tol,
        "read_disturb_time_dependent.offset_p95_V": None,  # unavailable (H-10), not zero
    }
    for prefix, suffix in (("measured.", "offset_V"), ("true.", "true_offset_V")):
        cols = {tag: _col(samples, f"{tag}_{suffix}") for tag in ("pre", "scn", "retrim")}
        _view(out, prefix, cols, tol, n, _col(samples, "retrim_controller_limited"))
    kin_names = sorted(
        {
            k.split(".")[1]
            for s in samples
            if s is not None
            for k in s.get("metrics", {})
            if k.startswith("kin.") and k.endswith(".flips")
        }
    )
    if kin_names:
        del out["read_disturb_time_dependent.offset_p95_V"]  # replaced by the per-set keys below
    for name in kin_names:
        k = f"kin.{name}."
        cols = {
            "pre": _col(samples, "pre_offset_V"),
            "scn": _col(samples, k + "scn_offset_V"),
            "retrim": _col(samples, k + "retrim_offset_V"),
        }
        lim_k = _col(samples, k + "retrim_controller_limited")
        _view(out, k + "measured.", cols, tol, n, lim_k)
        cols_t = {
            "pre": _col(samples, "pre_true_offset_V"),
            "scn": _col(samples, k + "scn_true_offset_V"),
            "retrim": _col(samples, k + "retrim_true_offset_V"),
        }
        _view(out, k + "true.", cols_t, tol, n, lim_k)
        out[f"{k}retrim.n_controller_limited"] = float(sum(1 for x in lim_k if x == 1.0))
        for key, col in (
            ("flips", _col(samples, k + "flips")),
            ("delta_true_V", _col(samples, k + "delta_true_V")),
            ("delta_measured_V", _col(samples, k + "delta_measured_V")),
        ):
            v = [x for x in col if x is not None]
            out[f"{k}{key}.n_valid"] = float(len(v))
            out[f"{k}{key}.mean"] = float(np.mean(v)) if v else None
            if key != "flips":
                out[f"{k}{key}.mean_abs"] = float(np.mean(np.abs(v))) if v else None
        ex = [x for x in _col(samples, k + "extrapolated") if x is not None]
        out[f"{k}n_extrapolated"] = float(sum(1 for x in ex if x == 1.0))
        out[f"{k}n_evaluated"] = float(len(ex))
        rc = [x for x in _col(samples, k + "retrim_converged") if x is not None]
        out[f"{k}retrim.n_converged"] = float(sum(1 for x in rc if x == 1.0))
    pre_conv = [x for x in _col(samples, "pre_converged") if x is not None]
    rt_conv = [x for x in _col(samples, "retrim_converged") if x is not None]
    out["retrim.n_controller_limited"] = float(
        sum(1 for x in _col(samples, "retrim_controller_limited") if x == 1.0)
    )
    out["pre.n_converged"] = float(sum(1 for x in pre_conv if x == 1.0))
    out["retrim.n_converged"] = float(sum(1 for x in rt_conv if x == 1.0))
    pulses = [x for x in _col(samples, "retrim_pulses") if x is not None]
    out["retrim_pulses.mean"] = float(np.mean(pulses)) if pulses else None
    for key, name in (("retention", "retention_flips"), ("imprint", "imprint_flips"),
                      ("disturb", "disturb_flips")):  # fmt: skip
        fl = [x for x in _col(samples, name) if x is not None]
        out[f"{key}_flips.n_applied"] = float(len(fl))
        out[f"{key}_flips.mean"] = float(np.mean(fl)) if fl else None
    for field, label in (("pre_stop_reason", "pre"), ("retrim_stop_reason", "retrim")):
        for reason in sorted({r[field] for r in recs if field in r}):
            out[f"{label}.n_stop.{reason}"] = float(sum(1 for r in recs if r.get(field) == reason))
    if any(isinstance(x, float) and math.isnan(x) for x in out.values()):
        raise ValueError("NaN in aggregate metrics")
    return out
