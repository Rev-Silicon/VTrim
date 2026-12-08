"""E09 time-dependent read disturb: law checks, separation of the sets, flags, input contract.

Tolerances fixed before the runs: analytic checks to 1e-12 relative; counts exact.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from vtrim.experiments import e09
from vtrim.experiments.registry import EXPERIMENTS
from vtrim.experiments.sweep import SweepError, parse_axes
from vtrim.reliability import kinetics as kin

A, B = kin.SET_A, kin.SET_B
KIN = {"read_bias_V": 1.5, "read_pulse_s": 1e-6, "n_reads": 1000}


def _a() -> kin.MerzKAI:
    law, _ = e09.load_kinetics(A)
    assert isinstance(law, kin.MerzKAI)
    return law


def _b() -> kin.NLSInferred:
    law, _ = e09.load_kinetics(B)
    assert isinstance(law, kin.NLSInferred)
    return law


def test_set_a_tau_and_kai_fraction() -> None:
    law = _a()
    # at E = Ea the exponent is 1: tau = e * tau_inf
    assert law.tau_s(law.Ea_V_per_m)[()] == pytest.approx(math.e * law.tau_inf_s, rel=1e-12)
    e = 1.5e8
    tau = float(law.tau_s(e))
    assert tau == pytest.approx(law.tau_inf_s * math.exp((law.Ea_V_per_m / e) ** law.alpha))
    assert float(law.switched_fraction(e, tau)) == pytest.approx(1 - 1 / math.e, rel=1e-12)
    assert float(law.switched_fraction(e, 0.0)) == 0.0


def test_set_b_time_and_quoted_value() -> None:
    law = _b()
    assert float(law.t_switch_s(law.alpha_V_per_m)) == pytest.approx(math.e * law.t_inf_s)
    # The paper quotes 20 ns at 2.5 V on 10 nm; the inferred form gives 0.1 ns * exp(13/2.5) =
    # 18.1 ns, about 9% below the quoted value (consistent in order of magnitude only).
    t = float(law.t_switch_s(2.5 / 10e-9))
    assert t == pytest.approx(1.81e-8, rel=0.01)
    assert abs(t - 2.0e-8) / 2.0e-8 < 0.10


def test_monotone_in_time_and_field() -> None:
    a, b = _a(), _b()
    ts = [1e-7, 1e-6, 1e-5, 1e-4, 1e-3]
    fa = [float(a.switched_fraction(1.5e8, t)) for t in ts]
    assert fa == sorted(fa) and fa[0] < fa[-1]
    es = np.linspace(1.0e8, 2.5e8, 8)
    assert np.all(np.diff(a.switched_fraction(es, 1e-5)) >= 0)
    assert np.all(np.diff(b.t_switch_s(es)) < 0)
    hb = [bool(b.has_switched(1.2e8, t)) for t in ts]
    assert hb == sorted(hb)


def test_zero_reads_no_flips_both_sets() -> None:
    for name in (A, B):
        out = e09.run({**KIN, "n_reads": 0, "kinetics_set": name}, 1)
        assert out.metrics[f"kin.{name}.flips"] == 0.0
        assert out.metrics[f"kin.{name}.delta_true_V"] == 0.0


def test_more_reads_never_fewer_flips() -> None:
    for name in (A, B):
        f = [
            e09.run({**KIN, "n_reads": n, "kinetics_set": name}, 3).metrics[f"kin.{name}.flips"]
            for n in (0, 10, 1000, 100000)
        ]
        assert f == sorted(f)  # type: ignore[type-var]


def test_sets_are_not_mixed() -> None:
    members = {
        "hzo.switching_kinetics.alessandri2018_merz.tau_inf": 1.0,
        "hzo.switching_kinetics.kondratyuk2022_lorentzian_nls.t_inf": 1.0,
    }
    with pytest.raises(ValueError, match="mixing"):
        kin.law_from_params(A, members)
    with pytest.raises(ValueError, match="needs exactly"):
        kin.law_from_params(B, {"hzo.switching_kinetics.kondratyuk2022_lorentzian_nls.t_inf": 1})
    both = e09.run({**KIN, "kinetics_set": "both"}, 1)
    alone_a = e09.run({**KIN, "kinetics_set": A}, 1)
    alone_b = e09.run({**KIN, "kinetics_set": B}, 1)
    for name, alone in ((A, alone_a), (B, alone_b)):
        mine = {k: v for k, v in both.metrics.items() if k.startswith(f"kin.{name}.")}
        assert mine == {k: v for k, v in alone.metrics.items() if k.startswith("kin.")}
    assert not any(k.startswith(f"kin.{B}.") for k in alone_a.metrics)


def test_extrapolation_flags() -> None:
    a, b = _a(), _b()
    assert not a.extrapolation(1.5e8, 1e-5).extrapolated
    assert a.extrapolation(0.5e8, 1e-5).field and a.extrapolation(1.5e8, 1e-9).time
    assert b.extrapolation(1.5e8, 1e-5).extrapolated is False
    assert b.extrapolation(1.5e8, 1e-2).time and b.extrapolation(4e8, 1e-6).field
    ok = e09.run({**KIN, "kinetics_set": B, "n_reads": 10}, 1)  # 10 us total, 1.5e8 V/m
    assert ok.metrics[f"kin.{B}.extrapolated"] in (0.0, 1.0)
    far = e09.run({**KIN, "kinetics_set": A, "n_reads": 1e8}, 1)  # 100 s: beyond 7.6 ms
    assert far.metrics[f"kin.{A}.extrapolated"] == 1.0
    rec = far.data["sample"]["read_disturb_time_dependent"]["sets"][A]
    assert rec["extrapolated_time"] is True


def test_missing_or_bad_inputs_raise() -> None:
    base = {"read_bias_V": 1.5}
    with pytest.raises(ValueError, match="needs all of"):
        e09.run({**base, "read_pulse_s": 1e-6, "kinetics_set": A}, 1)
    with pytest.raises(ValueError, match="needs all of"):
        e09.run({**base, "n_reads": 5, "kinetics_set": A}, 1)
    with pytest.raises(ValueError, match="read_bias_V"):
        e09.run({"read_pulse_s": 1e-6, "n_reads": 5, "kinetics_set": A, "drift_frac": 0.1}, 1)
    with pytest.raises(ValueError, match="kinetics_set"):
        e09.run({**KIN, "kinetics_set": "merz"}, 1)
    with pytest.raises(ValueError, match="integer"):
        e09.run({**KIN, "n_reads": 2.5, "kinetics_set": A}, 1)
    with pytest.raises(ValueError, match="read_pulse_s"):
        e09.run({**KIN, "read_pulse_s": 0.0, "kinetics_set": A}, 1)


def test_absent_kinetics_stays_unavailable() -> None:
    out = e09.run({"read_bias_V": 1.5}, 1)
    assert not any(k.startswith("kin.") for k in out.metrics)
    assert out.data["sample"]["read_disturb_time_dependent"]["status"] == "unavailable"
    agg = e09.aggregate([{"metrics": out.metrics, **out.data["sample"]}])
    assert agg["read_disturb_time_dependent.offset_p95_V"] is None


def test_aggregate_per_set_keys() -> None:
    samples: list[dict[str, Any] | None] = []
    for sd in (1, 2, 3, 4):
        o = e09.run({**KIN, "kinetics_set": "both"}, sd)
        samples.append({"metrics": o.metrics, **o.data["sample"]})
    agg = e09.aggregate(samples)
    for name in (A, B):
        assert agg[f"kin.{name}.n_evaluated"] == 4.0
        assert f"kin.{name}.measured.scn.frac_within_tol" in agg
        assert f"kin.{name}.true.retrim_recovery.n_recovered" in agg
        assert f"kin.{name}.delta_true_V.mean" in agg
    assert "read_disturb_time_dependent.offset_p95_V" not in agg


def test_declared_sweepable_and_categorical() -> None:
    sw = EXPERIMENTS["E09"].sweepable
    assert sw["read_pulse_s"] == "s" and sw["n_reads"] == "1"
    axes = parse_axes([f"kinetics_set={B}"], ["n_reads=10:1000:3"], sw, "E09")
    assert axes["kinetics_set"] == [B] and len(axes["n_reads"]) == 3
    with pytest.raises(SweepError):
        parse_axes(["kinetics_set=nope"], [], sw, "E09")
    with pytest.raises(SweepError):
        parse_axes([], ["kinetics_set=1:2:2"], sw, "E09")


def test_all_at_risk_relays_see_the_read_field() -> None:
    """A-062 coupling: no per-relay field scaling; set B flips all at-risk relays or none."""
    b = _b()
    s = np.full(50, -1, dtype=np.int8)
    sus = np.ones(50, dtype=bool)
    u = np.random.default_rng(0).random(50)
    kw: dict[str, Any] = {"susceptible": sus, "read_bias_V": 1.5, "t_FE_m": 10e-9, "u": u,
                          "read_pulse_s": 1e-6}  # fmt: skip
    t_b = float(b.t_switch_s(1.5 / 10e-9))
    none, _ = kin.kinetic_disturb(b, s, cumulative_time_s=0.5 * t_b, **kw)
    allf, rec = kin.kinetic_disturb(b, s, cumulative_time_s=2 * t_b, **kw)
    assert none.sum() == 0 and allf.sum() == 50
    assert rec["label"] == "no distribution width" and "single_pulse_switches" in rec
    a = _a()
    f, rec_a = kin.kinetic_disturb(a, s, cumulative_time_s=1e-4, **kw)
    frac = rec_a["switched_fraction_cumulative"]
    assert f.sum() == int(np.sum(u < frac))  # spread only through the shared draws
    assert "single_pulse_fraction" in rec_a


@pytest.mark.parametrize("drift", [3.0, -3.0])
def test_saturation_retrim_is_controller_limited_not_unrecovered(drift: float) -> None:
    """Drift of 3 R puts the target outside the reachable range in both directions: CF-ISPP
    stalls in both polarities and stops on `saturation`. Classified, counted and excluded."""
    out = e09.run({"drift_frac": drift}, 1)
    assert e09.is_controller_limited("saturation") and not e09.is_controller_limited("budget")
    assert out.data["sample"]["retrim_stop_reason"] == "saturation"
    assert out.metrics["retrim_controller_limited"] == 1.0
    agg = e09.aggregate([{"metrics": out.metrics, **out.data["sample"]}])
    assert agg["retrim.n_controller_limited"] == 1.0
    assert agg["true.retrim_recovery.n_controller_limited"] == agg["true.n_degraded_by_scenario"]
    assert agg["true.retrim_recovery.fraction"] is None  # all excluded, not 0
    assert agg["measured.retrim_recovery.fraction"] is None


def test_all_plus_one_retrim_now_recovers() -> None:
    """All relays at +1 (read bias above every threshold). The old one-polarity probe stopped on
    `saturation`; CF-ISPP now probes negative after the positive stall (#67) and recovers."""
    out = e09.run({"read_bias_V": 3.1}, 1)
    assert out.data["sample"]["retrim_stop_reason"] == "success"
    assert out.metrics["retrim_controller_limited"] == 0.0
