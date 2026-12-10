"""E02 pipeline target: ferroelectric state from pulse history (F0 relay model fixture).

Exercises ``vtrim.ferroelectric`` (multi-domain relay, FERROELECTRIC.md, A-014 to A-017) with the
configured HZO values (``configs/materials/hzo.yaml``: Ec+, Ec-, Ps, thickness, kinetics sets), all
``assumed``. Fidelity F0, ``is_fixture``: not a device prediction and not experiment evidence.

Field convention (F0, A-062 style): the local HZO field is the uniform film field E = V / t_FE with
``t_FE = hzo.thickness_nominal``. There is no depolarization field and no dielectric voltage
division, so this is NOT the electrostatics-derived local field of A-016 (F1). Loops are plotted
against both V and E = V / t_FE.

Population (static relay): relay i flips up at E_loc >= (h_i - E_b) and down at
E_loc <= (-h_i - E_b)
(imprint E_b shifts the loop along E by -E_b, ``preisach.py``). To reproduce the configured
branches Ec+ (up) and Ec- (down, signed negative) at the population mean: h = (Ec+ - Ec-)/2 and
E_b = -(Ec+ + Ec-)/2. The spread of h is ``ec_sigma_frac`` x h (assumed input, no default).
The relay model has no non-switching background, so its remanent polarization equals the
saturation polarization Ps; the configured ``hzo.remanent_polarization`` (an MFM 2Pr reading) is a
separate assumed number and is not used.

Reported (all with a status, never a plausible default):

1. Major loop (-Vm -> +Vm -> -Vm, ``loop_points`` steps per half-branch) and a minor loop
   (-Vm -> +m -> -b -> +m): remanent P, coercive points (zero crossings of P, linearly
   interpolated, so resolution is one grid step), loop area (|closed integral of P dE| = hysteresis
   energy per volume, J/m^3; times t_FE gives J/m^2).
2. Property checks as 1.0/0.0 metrics ``check.<name>``: zero-field invariance, bounded, history
   dependence (histories -Vm,+Vm,0 and +Vm,-Vm,0 end at the same field with different P),
   wiping-out, congruency, monotone amplitude, serialization round trip, and, under
   kinetics set A only, the finite-switching-time and relay/law agreement checks. Each check has
   a nontrivial condition (partial states, interior reversals, materially different histories,
   >= 20 relays); without it the check is vacuous (None, never PASS). A failed check
   makes the job FAILED with the metrics kept; it is a finding, not hidden. ``*_nontrivial`` flags
   say whether a check actually exercised partial states (a vacuous pass is reported as such).
3. Finite switching time: switched fraction vs pulse width at the fixed ``switch_amplitude_V``,
   per kinetics set (``kinetics.<set>.*``), never mixed. Set A (Merz/KAI) is a stretched-exponential
   fraction. Set B is a deterministic step with an INFERRED form and ``no distribution width``.
   Every width carries the extrapolation flags of ``reliability/kinetics.py``.

Set A also drives the relay model in ``nls_deterministic`` mode (same tau_inf, Ea, alpha, beta;
T_ref = T = 300 K assumed): that relay switches iff the KAI fraction reaches 1/2, checked exactly.
Set B has no relay-model counterpart. The NLS-mode checks are ``None`` (unavailable) when only set
B is selected, so set A is never used in a set-B run.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np

from vtrim.core.config import REPO_ROOT
from vtrim.core.interfaces import LocalField, PolarizationState, Pulse
from vtrim.core.provenance import Classification
from vtrim.execution.executor import TargetOutput
from vtrim.execution.loading import load_yaml
from vtrim.experiments.sweep import resolve_inputs
from vtrim.ferroelectric.base import NLSKinetics
from vtrim.ferroelectric.preisach import (
    PreisachRelayBackend,
    RelayMode,
    fe_state_from_doc,
    fe_state_to_doc,
)
from vtrim.ferroelectric.pulses import apply_sequence
from vtrim.ferroelectric.state import PopulationSpec, sample_population
from vtrim.reliability import kinetics

HZO_YAML = REPO_ROOT / "configs" / "materials" / "hzo.yaml"
EL = "e02_trim"
T_K = 300.0  # temperature label; T_ref = T so the NLS temperature factor is 1 (assumed)
QUASI_STATIC_WIDTH_S = 1.0  # static_relay ignores width (tested); Pulse needs a duration
ZERO_FIELD_WIDTHS_S = (1e-9, 1e-3, 1.0, 1e6)
CHECK_ETA_SIGMA = 0.1  # NLS-check population only: spread so that partial states exist (fixture)
MIN_RELAYS = 20  # fewer relays cannot resolve a partial-state distribution: checks are vacuous
MATERIAL_FRAC = 0.05  # congruency: histories must differ in >= 5% of relays at the start point
BIG_FIELD_V_PER_M = 1e12  # finite-switching-time check field (below breakdown is irrelevant: F0)

SWEEPABLE: dict[str, str] = {
    "n_relays": "1",  # relay count N (integer >= 2)
    "ec_sigma_frac": "1",  # std of the relay coercive field as a fraction of its mean, [0, 0.5]
    "loop_amplitude_V": "V",  # major-loop peak |V| (saturation if it clears every threshold)
    "minor_amplitude_V": "V",  # minor-loop top turning point +m (m <= loop amplitude)
    "minor_bottom_V": "V",  # minor-loop bottom turning point -b, b > 0 given as a magnitude
    "loop_points": "1",  # steps per half-branch (integer >= 4); the grid includes V = 0
    "switch_amplitude_V": "V",  # fixed pulse amplitude for switched fraction vs width
    "pulse_width_min_s": "s",
    "pulse_width_max_s": "s",
    "n_widths": "1",  # log-spaced widths (integer >= 3)
    "kinetics_set": "enum:" + "|".join((*kinetics.SETS, "both")),
}
_NUMERIC = tuple(k for k in SWEEPABLE if k != "kinetics_set")
_INTEGER = ("n_relays", "loop_points", "n_widths")
_BOUNDS = {
    "n_relays": (2.0, 1e6),
    "ec_sigma_frac": (0.0, 0.5),
    "loop_points": (4.0, 1e5),
    "n_widths": (3.0, 1e4),
}
LABELS = {
    "experiment": "E02",
    "fidelity": "F0",
    "is_fixture": True,
    "classification": "assumed",
    "parameters": "configured HZO Ec+, Ec-, Ps, thickness and kinetics sets, all assumed "
    "(H-10, Q-FE-05); not measured or calibrated for a VTrim device",
    "field": "uniform film field E = V / t_FE (F0): no depolarization, no voltage division; not "
    "the electrostatics local field (A-016)",
    "relay_remanence": "relay P at E = 0 equals Ps by construction; hzo.remanent_polarization "
    "is not used",
    "remanent_P": "major.remanent_P_C_per_m2 equals Ps by construction (relay P at E = 0), "
    "not a prediction",
    "checks": "a check passes only if its nontrivial condition holds (partial states, material "
    "history difference, interior non-saturating reversals, >= 20 relays); otherwise it is None "
    "with status vacuous. Unavailable (set A needed) is a separate status",
    "min_relays": "MIN_RELAYS = 20 is a floor below which checks are vacuous, not proof that "
    "20 or more relays resolve the partial-state distribution",
    "vacuous_checks": "checks not exercised; no property verdict for these (listed in "
    "data.checks_vacuous; such a run is reported partial, not passed)",
    "check_population": "NLS-mode checks use a fixture spread CHECK_ETA_SIGMA = 0.1 (lognormal "
    "sigma of the local-field factor eta), not a physical value",
    "set_a_thickness": "set A was fitted on 8 nm (W/HZO/W); it is applied at the configured "
    "10 nm via E = V / t_FE. The extrapolation flags cover field and time only, not this "
    "thickness mismatch",
    "relay_matches_law": "relay (nls_deterministic) vs the analytic median time "
    "t = tau (ln 2)^(1/beta) is the identity F = 1/2; it checks wiring and units, not physics. "
    "E09 flips relay i iff u_i < F (A-062), so E02's rule is the median u = 0.5 case",
    "set_b": "inferred form t = t_inf exp(alpha/E), unconfirmed by the authors; no distribution "
    "width (deterministic step)",
    "sets": "kinetics sets A and B are separate scenarios and are never mixed",
}


def resolve(inputs: dict[str, Any]) -> dict[str, Any]:
    """Validate: every input is required (no defaults), finite, within bounds, consistent."""
    missing = sorted(set(SWEEPABLE) - set(inputs))
    if missing:
        raise ValueError(f"E02 inputs are required (no defaults); missing {missing}")
    rest = dict(inputs)
    kset = rest.pop("kinetics_set")
    if kset not in (*kinetics.SETS, "both"):
        raise ValueError(f"kinetics_set must be one of {(*kinetics.SETS, 'both')}, got {kset!r}")
    p: dict[str, Any] = dict(
        resolve_inputs(
            rest,
            dict.fromkeys(_NUMERIC, 0.0),
            positive=tuple(k for k in _NUMERIC if k != "ec_sigma_frac"),
            bounds=_BOUNDS,
        )
    )
    for k in _INTEGER:
        if not float(p[k]).is_integer():
            raise ValueError(f"input {k!r} must be an integer, got {p[k]}")
        p[k] = int(p[k])
    for key in ("minor_amplitude_V", "minor_bottom_V"):
        if p[key] > p["loop_amplitude_V"]:
            raise ValueError(f"{key} must be <= loop_amplitude_V")
    if p["pulse_width_max_s"] <= p["pulse_width_min_s"]:
        raise ValueError("pulse_width_max_s must exceed pulse_width_min_s")
    p["kinetics_set"] = kset
    return p


def load_parameters() -> dict[str, Any]:
    """Configured HZO values (SI); a null member raises."""
    vals = {r["parameter_id"]: r for r in load_yaml(HZO_YAML)["parameters"]}
    out: dict[str, Any] = {}
    for key, pid, unit in (
        ("Ec_pos", "hzo.coercive_field_positive", "V/m"),
        ("Ec_neg", "hzo.coercive_field_negative", "V/m"),
        ("Ps", "hzo.saturation_polarization", "C/m^2"),
        ("t_FE", "hzo.thickness_nominal", "m"),
    ):
        r = vals[pid]
        if r["value"] is None or r["unit"] != unit:
            raise ValueError(f"{pid} must be resolved, in {unit}")
        out[key] = float(r["value"])
    if not out["Ec_pos"] > 0.0 > out["Ec_neg"]:
        raise ValueError("expected Ec+ > 0 > Ec-")
    out["_members"] = {k: r["value"] for k, r in vals.items()}
    return out


def _law(name: str, members: dict[str, Any]) -> kinetics.Law:
    pre = f"hzo.switching_kinetics.{name}."
    return kinetics.law_from_params(name, {k: v for k, v in members.items() if k.startswith(pre)})


def _ramp(*vs: float, n: int) -> np.ndarray:
    """Piecewise-linear path through ``vs`` with ``n`` steps per leg; endpoints are exact."""
    out = [np.array([vs[0]])]
    for a, b in zip(vs[:-1], vs[1:], strict=True):
        out.append(np.linspace(a, b, n + 1)[1:])
    return np.concatenate(out)


def _drive(
    be: PreisachRelayBackend,
    state: PolarizationState,
    volts: np.ndarray,
    t_FE: float,
    width_s: float = QUASI_STATIC_WIDTH_S,
) -> list[PolarizationState]:
    fields = [float(v) / t_FE for v in volts]
    pulses = [Pulse(EL, float(v), width_s) for v in volts]
    return apply_sequence(be, state, pulses, fields, T_K)


def _p(trace: list[PolarizationState]) -> np.ndarray:
    return np.array([s.P_C_per_m2 for s in trace])


def _crossing(v: np.ndarray, p: np.ndarray) -> float | None:
    """First zero crossing of p(v), linear interpolation; None if p never changes sign."""
    for i in range(len(p) - 1):
        if p[i] == 0.0:
            return float(v[i])
        if (p[i] < 0.0 < p[i + 1]) or (p[i] > 0.0 > p[i + 1]):
            return float(v[i] + (0.0 - p[i]) * (v[i + 1] - v[i]) / (p[i + 1] - p[i]))
    return None


def _area(v: np.ndarray, p: np.ndarray, t_FE: float) -> float:
    """|closed integral of P dE| (J/m^3), trapezoid on the pulse grid."""
    e = v / t_FE
    return float(abs(np.sum(0.5 * (p[1:] + p[:-1]) * np.diff(e))))


def _same(a: PolarizationState, b: PolarizationState) -> bool:
    return bool(
        np.array_equal(a.domain_state, b.domain_state)
        and a.P_C_per_m2 == b.P_C_per_m2
        and a.last_update_s == b.last_update_s
        and a.pulse_count == b.pulse_count
    )


def _csv(header: list[str], rows: list[list[float | int | str]]) -> str:
    lines = [",".join(header)]
    lines += [",".join(f"{x:.9g}" if isinstance(x, float) else str(x) for x in r) for r in rows]
    return "\n".join(lines) + "\n"


def _static_backend(par: dict[str, Any], p: dict[str, Any], seed: int) -> PreisachRelayBackend:
    h = 0.5 * (par["Ec_pos"] - par["Ec_neg"])
    spec = PopulationSpec(
        n_domains=p["n_relays"],
        Ps_C_per_m2=par["Ps"],
        Ps_sigma_C_per_m2=0.0,
        eta_lognormal_sigma=0.0,
        E_bias_V_per_m=-0.5 * (par["Ec_pos"] + par["Ec_neg"]),
        E_bias_sigma_V_per_m=0.0,
        Ec_V_per_m=h,
        Ec_sigma_V_per_m=p["ec_sigma_frac"] * h,
        kinetics=None,
        classification=Classification.ASSUMED,
        is_fixture=True,
    )
    return PreisachRelayBackend(sample_population(EL, seed, spec), RelayMode.STATIC_RELAY)


def _nls_backend(
    par: dict[str, Any], p: dict[str, Any], seed: int, law: kinetics.MerzKAI, eta_sigma: float
) -> PreisachRelayBackend:
    spec = PopulationSpec(
        n_domains=p["n_relays"],
        Ps_C_per_m2=par["Ps"],
        Ps_sigma_C_per_m2=0.0,
        eta_lognormal_sigma=eta_sigma,
        E_bias_V_per_m=0.0,
        E_bias_sigma_V_per_m=0.0,
        Ec_V_per_m=None,
        Ec_sigma_V_per_m=None,
        kinetics=NLSKinetics(law.tau_inf_s, law.Ea_V_per_m, law.alpha, law.beta, T_K),
        classification=Classification.ASSUMED,
        is_fixture=True,
    )
    return PreisachRelayBackend(sample_population(EL, seed, spec), RelayMode.NLS_DETERMINISTIC)


def _loops(
    be: PreisachRelayBackend, p: dict[str, Any], t_FE: float
) -> tuple[dict[str, float | None], dict[str, str], dict[str, Any], list[PolarizationState]]:
    k, vm, m = p["loop_points"], p["loop_amplitude_V"], p["minor_amplitude_V"]
    ps_bar = be.population.Ps_bar_C_per_m2
    v = _ramp(-vm, vm, -vm, n=2 * k)
    trace = _drive(be, be.initial_state(-1), v, t_FE)
    pp = _p(trace)
    asc_v, asc_p = v[: 2 * k + 1], pp[: 2 * k + 1]
    desc_v, desc_p = v[2 * k :], pp[2 * k :]
    i0 = k  # V = 0 on the ascending branch (grid midpoint)
    pr_minus, pr_plus = float(asc_p[i0]), float(desc_p[k])
    vc_up, vc_dn = _crossing(asc_v, asc_p), _crossing(desc_v, desc_p)
    saturated = bool(asc_p[-1] == ps_bar and desc_p[-1] == -ps_bar)
    major_area = _area(v, pp, t_FE)
    mt: dict[str, float | None] = {
        "major.remanent_P_plus_C_per_m2": pr_plus,
        "major.remanent_P_minus_C_per_m2": pr_minus,
        "major.remanent_P_C_per_m2": 0.5 * (pr_plus - pr_minus),
        "major.coercive_V_plus_V": vc_up,
        "major.coercive_V_minus_V": vc_dn,
        "major.coercive_E_plus_V_per_m": None if vc_up is None else vc_up / t_FE,
        "major.coercive_E_minus_V_per_m": None if vc_dn is None else vc_dn / t_FE,
        "major.loop_area_J_per_m3": major_area,
        "major.loop_area_J_per_m2": major_area * t_FE,
        "major.P_max_C_per_m2": float(pp.max()),
        "major.saturated": 1.0 if saturated else 0.0,
        "major.grid_step_V": vm / k,
        "saturation_polarization_C_per_m2": ps_bar,
    }
    # minor loop: from -Vm up to +m, down to -b, back up to +m (closed by wiping-out)
    b = p["minor_bottom_V"]
    mv = _ramp(-vm, m, -b, m, n=2 * k)
    mtrace = _drive(be, be.initial_state(-1), mv, t_FE)
    mp = _p(mtrace)
    leg = 2 * k
    cyc_v, cyc_p = mv[leg:], mp[leg:]  # the closed cycle +m -> -b -> +m
    minor_area = _area(cyc_v, cyc_p, t_FE)
    mt |= {
        "minor.P_top_C_per_m2": float(cyc_p[0]),
        "minor.P_bottom_C_per_m2": float(cyc_p.min()),
        "minor.loop_area_J_per_m3": minor_area,
        "minor.loop_area_over_major": minor_area / major_area if major_area > 0.0 else None,
        "minor.closure_residual_P_C_per_m2": float(cyc_p[-1] - cyc_p[0]),
        "minor.top_saturated": 1.0 if float(cyc_p[0]) == ps_bar else 0.0,
        "minor.bottom_saturated": 1.0 if float(cyc_p.min()) == -ps_bar else 0.0,
        "minor.nested": 1.0
        if (
            abs(float(cyc_p[0])) < ps_bar
            and abs(float(cyc_p.min())) < ps_bar
            and 0.0 < minor_area < major_area
        )
        else 0.0,
    }
    art = {
        "major_loop.csv": _csv(
            ["step", "V_V", "E_V_per_m", "P_C_per_m2", "branch"],
            [
                [i, float(v[i]), float(v[i] / t_FE), float(pp[i]), "asc" if i <= 2 * k else "desc"]
                for i in range(len(v))
            ],
        ),
        "minor_loop.csv": _csv(
            ["step", "V_V", "E_V_per_m", "P_C_per_m2"],
            [[i, float(mv[i]), float(mv[i] / t_FE), float(mp[i])] for i in range(len(mv))],
        ),
    }
    rec = {
        "convention": "step i is the state after the i-th pulse; first pulse at -Vm from s=-1",
        "coercive_resolution_V": vm / k,
    }
    return mt, art, rec, trace + mtrace


def _flag(
    ck: dict[str, bool | None],
    info: dict[str, Any],
    name: str,
    nontrivial: bool,
    passed: bool,
    **extra: Any,
) -> None:
    """Record a check; one that did not exercise its property is vacuous (None), never PASS."""
    info[name] = {"nontrivial": bool(nontrivial), **extra}
    if nontrivial:
        ck[name] = bool(passed)
    else:
        ck[name] = None
        info[name]["status"] = "vacuous"


def _partial(s: PolarizationState, ps_bar: float) -> bool:
    return abs(s.P_C_per_m2) < ps_bar


def _property_checks(
    be: PreisachRelayBackend,
    p: dict[str, Any],
    par: dict[str, Any],
    seed: int,
    all_states: list[PolarizationState],
    law_a: kinetics.MerzKAI | None,
) -> tuple[dict[str, bool | None], dict[str, Any]]:
    """Property checks. Each carries a ``nontrivial`` condition; without it the check is vacuous
    (None, status "vacuous") and cannot pass. All turning points are interior (non-saturating)
    where the property needs memory; they derive from the minor top m and bottom b inputs."""
    t = par["t_FE"]
    k, vm = p["loop_points"], p["loop_amplitude_V"]
    m, b = p["minor_amplitude_V"], p["minor_bottom_V"]
    span = m + b
    ps_bar = be.population.Ps_bar_C_per_m2
    n = p["n_relays"]
    enough = n >= MIN_RELAYS
    ck: dict[str, bool | None] = {}
    info: dict[str, Any] = {"min_relays_for_nontrivial": MIN_RELAYS, "n_relays": n}
    s_neg, s_pos = be.initial_state(-1), be.initial_state(+1)

    def last(volts: np.ndarray, s0: PolarizationState) -> PolarizationState:
        return _drive(be, s0, volts, t)[-1]

    # --- bounded (exact); nontrivial only if the bound is reached and partial states occur
    _flag(
        ck,
        info,
        "bounded",
        enough
        and any(abs(s.P_C_per_m2) == ps_bar for s in all_states)
        and any(_partial(s, ps_bar) for s in all_states),
        all(abs(s.P_C_per_m2) <= ps_bar for s in all_states),
        states_checked=len(all_states),
        bound_C_per_m2=ps_bar,
    )

    # --- history dependence: same last extremum (u_h), same endpoint (0 V), different earlier
    # interior extremum (low_a vs low_b); both end states must be partial and differ
    u_h, low_a, low_b = 0.82 * m, -b / 3.0, -1.05 * b
    tra = _drive(be, s_neg, _ramp(-vm, m, low_a, u_h, 0.0, n=k), t)
    trb = _drive(be, s_neg, _ramp(-vm, m, low_b, u_h, 0.0, n=k), t)
    ha, hb = tra[-1], trb[-1]
    # the two histories must put a non-empty set of relays in different states at the interior
    # extremum (index 2k); a distribution too narrow to resolve them makes the check vacuous
    n_diff_low = int(np.sum(tra[2 * k].domain_state != trb[2 * k].domain_state))
    _flag(
        ck,
        info,
        "history_dependent",
        enough and n_diff_low >= 1 and _partial(ha, ps_bar) and _partial(hb, ps_bar),
        ha.P_C_per_m2 != hb.P_C_per_m2,
        relays_differing_at_interior_extremum=n_diff_low,
        P_low_a_C_per_m2=ha.P_C_per_m2,
        P_low_b_C_per_m2=hb.P_C_per_m2,
        history="-Vm, m, low, 0.82 m, 0 with low = -b/3 vs -1.05 b",
    )

    # --- zero-field invariance (static relay, partially switched state)
    part = last(_ramp(-vm, m, n=k), s_neg)
    inv = True
    for w in ZERO_FIELD_WIDTHS_S:
        r = be.program(part, Pulse(EL, 0.0, w), LocalField(EL, 0.0), T_K)
        assert r.state is not None
        inv &= bool(np.array_equal(r.state.domain_state, part.domain_state))
        inv &= r.state.P_C_per_m2 == part.P_C_per_m2
    _flag(
        ck,
        info,
        "zero_field_invariance",
        enough and _partial(part, ps_bar),
        inv,
        widths_s=list(ZERO_FIELD_WIDTHS_S),
    )

    # --- wiping-out: -Vm, m, -b, u2, d2, u2, m; no reversal saturates. Returning to u2 restores
    # the state first seen at u2, and returning to m restores the state first seen at m.
    u2, d2 = m - 0.05 * span, -(b - 0.05 * span)
    geometry_ok = -b < d2 < u2 < m
    if geometry_ok:
        tr = _drive(be, s_neg, _ramp(-vm, m, -b, u2, d2, u2, m, n=k), t)
        s_m, s_d, s_u2, s_d2, s_u2b, s_mb = (tr[i * k] for i in range(1, 7))
        interior = [s_m, s_d, s_u2, s_d2]
        wipe_ok = bool(
            np.array_equal(s_u2b.domain_state, s_u2.domain_state)
            and np.array_equal(s_mb.domain_state, s_m.domain_state)
        )
        changed = not np.array_equal(s_d2.domain_state, s_u2.domain_state) and not np.array_equal(
            s_d.domain_state, s_m.domain_state
        )
        _flag(
            ck,
            info,
            "wiping_out",
            enough and changed and all(_partial(s, ps_bar) for s in interior),
            wipe_ok,
            reversals_V=[m, -b, u2, d2, u2, m],
            excursion_changes_state=bool(changed),
            all_reversals_partial=all(_partial(s, ps_bar) for s in interior),
        )
    else:
        _flag(ck, info, "wiping_out", False, False, reason="turning-point geometry invalid")

    # --- congruency: the cycle d -> u -> d has the same dP(E) after histories that leave
    # materially different states at d (>= MATERIAL_FRAC of the relays differ)
    d, u = -b, m - 0.075 * span
    if d < u:
        cyc = _ramp(d, u, d, n=k)
        paths = {
            "A": (_ramp(-vm, vm, d, n=k), s_neg),
            "B": (_ramp(vm, -vm, u, d, n=k), s_pos),
            "C": (_ramp(-vm, u, d, n=k), s_neg),
        }
        at_d: dict[str, PolarizationState] = {}
        dps: dict[str, np.ndarray] = {}
        for name, (path, s0) in paths.items():
            sd = _drive(be, s0, path, t)[-1]
            at_d[name] = sd
            c = _p(_drive(be, sd, cyc[1:], t))
            dps[name] = np.concatenate([[0.0], c - sd.P_C_per_m2])
        diff = max(
            float(np.mean(at_d[x].domain_state != at_d[y].domain_state))
            for x, y in (("A", "B"), ("A", "C"), ("B", "C"))
        )
        sp = float(np.max(np.abs(dps["A"])))
        dev = max(float(np.max(np.abs(dps[x] - dps["A"]))) for x in ("B", "C"))
        _flag(
            ck,
            info,
            "congruency",
            enough and diff >= MATERIAL_FRAC and sp > 0.0,
            dev <= 1e-12 * sp,
            max_deviation_relative=None if sp == 0.0 else dev / sp,
            tolerance_relative=1e-12,
            max_fraction_of_relays_differing_at_d=diff,
            material_fraction=MATERIAL_FRAC,
            P_at_d_C_per_m2={x: at_d[x].P_C_per_m2 for x in at_d},
            d_V=d,
            u_V=u,
            histories="A: -Vm,+Vm,d; B: +Vm,-Vm,u,d; C: -Vm,u,d",
        )
    else:
        _flag(ck, info, "congruency", False, False, reason="turning-point geometry invalid")

    # --- monotone in amplitude: larger same-polarity single pulse never switches fewer relays
    ramp_up = np.linspace(0.0, vm, 2 * k + 1)
    up_counts = [
        int(np.sum(_drive(be, s_neg, np.array([v]), t)[-1].domain_state > 0)) for v in ramp_up
    ]
    dn_counts = [
        int(np.sum(_drive(be, s_pos, np.array([-v]), t)[-1].domain_state < 0)) for v in ramp_up
    ]
    _flag(
        ck,
        info,
        "monotone_amplitude",
        enough and len(set(up_counts)) >= 3 and len(set(dn_counts)) >= 3,
        all(
            a <= c for seq in (up_counts, dn_counts) for a, c in zip(seq[:-1], seq[1:], strict=True)
        ),
        distinct_counts_up=len(set(up_counts)),
        distinct_counts_down=len(set(dn_counts)),
    )

    # NLS-mode partial state (set A only); None when only set B is selected
    nb = pst = None
    if law_a is not None:
        nb = _nls_backend(par, p, seed, law_a, CHECK_ETA_SIGMA)
        e_part = 1.1 * float(nb.thresholds_V_per_m(1e-5, T_K)[0])
        pst = _drive(nb, nb.initial_state(-1), np.array([e_part * t]), t, 1e-5)[-1]

    # --- serialization: save/reload (strict JSON) gives a bitwise-identical next pulse
    ser = True
    ser_info: dict[str, Any] = {}
    cases: list[tuple[str, PreisachRelayBackend, PolarizationState]] = [("static_relay", be, part)]
    if nb is not None and pst is not None:
        cases.append(("nls_deterministic", nb, pst))
    for name, bk, s0 in cases:
        doc = fe_state_to_doc(bk, s0)
        b2, s2 = fe_state_from_doc(json.loads(json.dumps(doc, allow_nan=False)))
        pl = Pulse(EL, 0.9 * vm, QUASI_STATIC_WIDTH_S if name == "static_relay" else 1e-5)
        e = pl.voltage_V / t
        n1 = bk.program(s0, pl, LocalField(EL, e), T_K).state
        n2 = b2.program(s2, pl, LocalField(EL, e), T_K).state
        ok = n1 is not None and n2 is not None and _same(n1, n2) and _same(s0, s2)
        ser_info[name] = bool(ok)
        ser &= bool(ok)
    _flag(
        ck,
        info,
        "serialization_round_trip",
        enough and all(_partial(s0, bk.population.Ps_bar_C_per_m2) for _, bk, s0 in cases),
        ser,
        modes=ser_info,
    )

    # --- relay-model NLS checks, set A only (None = unavailable under set B alone)
    ck["nls_zero_field_invariance"] = None
    ck["finite_switching_time_relay"] = None
    if nb is not None and pst is not None:
        z = True
        for w in ZERO_FIELD_WIDTHS_S:
            r = nb.program(pst, Pulse(EL, 0.0, w), LocalField(EL, 0.0), T_K)
            assert r.state is not None
            z &= bool(np.array_equal(r.state.domain_state, pst.domain_state))
        _flag(
            ck,
            info,
            "nls_zero_field_invariance",
            enough and _partial(pst, nb.population.Ps_bar_C_per_m2),
            z,
            population=f"eta sigma {CHECK_ETA_SIGMA} (check fixture, not physical)",
        )
        kin = nb.population.spec.kinetics
        assert kin is not None
        w_min = kin.min_switching_width_s
        short = _drive(nb, nb.initial_state(-1), np.array([BIG_FIELD_V_PER_M * t]), t, 0.5 * w_min)
        longer = _drive(nb, nb.initial_state(-1), np.array([BIG_FIELD_V_PER_M * t]), t, 4.0 * w_min)
        _flag(
            ck,
            info,
            "finite_switching_time_relay",
            True,  # both outcomes (none, all) are exercised by construction
            bool(np.all(short[-1].domain_state < 0) and np.all(longer[-1].domain_state > 0)),
            min_switching_width_s=w_min,
        )
    return ck, info


def _kinetics_branch(
    name: str,
    law: kinetics.Law,
    par: dict[str, Any],
    p: dict[str, Any],
    seed: int,
) -> tuple[dict[str, float | None], dict[str, bool | None], str, dict[str, Any]]:
    t = par["t_FE"]
    e_sw = p["switch_amplitude_V"] / t
    widths = np.geomspace(p["pulse_width_min_s"], p["pulse_width_max_s"], p["n_widths"])
    pre = f"kinetics.{name}."
    mt: dict[str, float | None] = {pre + "field_V_per_m": e_sw, pre + "field_extrapolated": None}
    frac: list[float] = []
    ext_any = False
    rows: list[list[float | int | str]] = []
    relay: list[float] = []
    nb = None
    if isinstance(law, kinetics.MerzKAI):
        nb = _nls_backend(par, p, seed, law, 0.0)
    for i, w in enumerate(widths):
        w = float(w)
        if isinstance(law, kinetics.MerzKAI):
            f = float(law.switched_fraction(e_sw, w))
        else:
            f = 1.0 if bool(law.has_switched(e_sw, w)) else 0.0
        rc = law.extrapolation(e_sw, w)
        ext_any |= rc.extrapolated
        frac.append(f)
        mt[f"{pre}switched_fraction.w{i:02d}"] = f
        mt[f"{pre}pulse_width_s.w{i:02d}"] = w
        mt[f"{pre}extrapolated.w{i:02d}"] = 1.0 if rc.extrapolated else 0.0
        row: list[float | int | str] = [i, w, f, int(rc.field), int(rc.time)]
        if nb is not None:
            res = _drive(nb, nb.initial_state(-1), np.array([e_sw * t]), t, w)[-1]
            rf = float(np.mean(res.domain_state > 0))
            relay.append(rf)
            mt[f"{pre}relay_switched_fraction.w{i:02d}"] = rf
            row.append(rf)
        rows.append(row)
    mt[pre + "field_extrapolated"] = 1.0 if law.extrapolation(e_sw, float(widths[0])).field else 0.0
    mt[pre + "any_extrapolated"] = 1.0 if ext_any else 0.0
    if isinstance(law, kinetics.MerzKAI):
        tau = float(law.tau_s(e_sw))
        mt[pre + "characteristic_time_s"] = tau if math.isfinite(tau) else None
        lo, hi = 1e-3 * tau, 1e3 * tau
        finite_ok = bool(law.switched_fraction(e_sw, lo) < 0.5 <= law.switched_fraction(e_sw, hi))
        # analytic median switching time: F(t_med) = 1/2  <=>  t_med = tau (ln 2)^(1/beta)
        t_med = tau * math.log(2.0) ** (1.0 / law.beta)
        mt[pre + "median_switching_time_s"] = t_med if math.isfinite(t_med) else None
        agree = all((rf >= 0.5) == (float(w) >= t_med) for rf, w in zip(relay, widths, strict=True))
        relay_both = 0.0 < float(np.mean(np.array(relay) >= 0.5)) < 1.0
    else:
        tsw = float(law.t_switch_s(e_sw))
        mt[pre + "characteristic_time_s"] = tsw if math.isfinite(tsw) else None
        finite_ok = bool(
            not law.has_switched(e_sw, 1e-3 * tsw) and law.has_switched(e_sw, 1e3 * tsw)
        )
        agree = True
        relay_both = False
    # a monotone check is vacuous if the fraction never changes over the width grid
    checks: dict[str, bool | None] = {
        "switched_fraction_monotone_in_width": (
            all(a <= b for a, b in zip(frac[:-1], frac[1:], strict=True))
            if frac[0] < frac[-1]
            else None
        ),
        "finite_switching_time_law": finite_ok,
    }
    if nb is not None:
        # vacuous unless the width grid straddles the median time (both outcomes occur)
        checks["relay_matches_law"] = agree if relay_both else None
    header = ["i", "width_s", "switched_fraction", "extrap_field", "extrap_time"]
    if nb is not None:
        header.append("relay_switched_fraction")
    rec: dict[str, Any] = {
        "set": name,
        "field_V_per_m": e_sw,
        "switch_amplitude_V": p["switch_amplitude_V"],
        "fitted_range": dict(kinetics.RANGE_A if name == kinetics.SET_A else kinetics.RANGE_B),
        "extrapolated_any": ext_any,
        "vacuous": [c for c, v in checks.items() if v is None],
        "meaning": (
            "KAI stretched-exponential fraction"
            if name == kinetics.SET_A
            else "deterministic step (1 if width >= t(E)); inferred form, no distribution width"
        ),
    }
    return mt, checks, _csv(header, rows), rec


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    p = resolve(inputs)
    par = load_parameters()
    t = par["t_FE"]
    sets = kinetics.SETS if p["kinetics_set"] == "both" else (p["kinetics_set"],)
    laws = {n: _law(n, par["_members"]) for n in sets}
    law_a = laws.get(kinetics.SET_A)
    assert law_a is None or isinstance(law_a, kinetics.MerzKAI)

    be = _static_backend(par, p, seed)
    metrics: dict[str, float | None]
    metrics, artifacts, loop_rec, states = _loops(be, p, t)
    checks, check_info = _property_checks(be, p, par, seed, states, law_a)
    failed: list[str] = []
    data_sets: dict[str, Any] = {}
    for n, law in laws.items():
        km, kc, csv_text, rec = _kinetics_branch(n, law, par, p, seed)
        metrics.update(km)
        artifacts[f"switching_{n}.csv"] = csv_text
        data_sets[n] = rec
        for ck_name, ok in kc.items():
            checks[f"{n}.{ck_name}"] = ok
    for name, res in checks.items():
        metrics[f"check.{name}"] = None if res is None else (1.0 if res else 0.0)
        if res is False:
            failed.append(f"property check failed: {name}")
    vacuous = {
        name
        for name, v in checks.items()
        if v is None
        and (
            check_info.get(name, {}).get("status") == "vacuous"
            or any(name == f"{n}.{c}" for n, r in data_sets.items() for c in r["vacuous"])
        )
    }
    ran = [v for v in checks.values() if v is not None]
    metrics["checks_run"] = float(len(ran))
    metrics["checks_passed"] = float(sum(ran))
    metrics["checks_vacuous"] = float(len(vacuous))
    metrics["checks_unavailable"] = float(len(checks) - len(ran) - len(vacuous))
    status_hint: dict[str, Any] = {}
    if vacuous:  # no verdict for these checks: the run must not read as a clean pass
        status_hint = {
            "run_status_hint": "partial",
            "partial_reason": f"{len(vacuous)} property checks vacuous (not exercised): "
            + ", ".join(sorted(vacuous)),
        }
    return TargetOutput(
        metrics,
        artifacts,
        tuple(failed),
        {
            **status_hint,
            "checks_vacuous": sorted(vacuous),
            "labels": LABELS,
            "inputs": {k: v for k, v in p.items()},
            "parameters_assumed": {k: par[k] for k in ("Ec_pos", "Ec_neg", "Ps", "t_FE")},
            "population_mapping": "h = (Ec+ - Ec-)/2, E_b = -(Ec+ + Ec-)/2, sigma(h) = "
            "ec_sigma_frac * h",
            "population_sha256": be.population.sha256,
            "loops": loop_rec,
            "check_status": {
                k: (
                    ("vacuous" if k in vacuous else "unavailable")
                    if v is None
                    else ("pass" if v else "FAIL")
                )
                for k, v in checks.items()
            },
            "check_info": check_info,
            "kinetics": data_sets,
            "unavailable": {
                "nls_checks_without_set_a": "reported None when only set B is selected",
                "retention": "explicit retention scenarios are E09 (V-E02-11)",
            },
        },
    )
