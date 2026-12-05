from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from vtrim.circuit import ngspice
from vtrim.circuit.netlist import STRONGARM_TOPOLOGY, build_strongarm_deck
from vtrim.circuit.ngspice import NgspiceRun
from vtrim.circuit.strongarm import (
    Decision,
    decide,
    default_devices,
    find_offset,
    measure_offset,
    read_decision,
)
from vtrim.core.interfaces import CircuitConfig, SimStatus, Stimulus

CFG = CircuitConfig("sense_amp", 1.0, 0.6, 5e-15, 300.15, {})
T = 2e-9
FAKE = ngspice.SimulatorRuntime(Path("/fake/ngspice"), 7.0)


def _deck(**dv: float) -> str:
    return build_strongarm_deck(
        default_devices(dv), vdd_V=1.0, vcm_V=0.6, dvin_V=0.01, load_F=5e-15, clock_period_s=T
    )


def test_template_renders_topology_and_header() -> None:
    deck = _deck()
    assert "classification: assumed" in deck and "H-08" in deck
    assert "VINP inp 0 DC 0.605" in deck and "VINN inn 0 DC 0.595" in deck
    assert "MN0 tail clk 0 0 nch_n0" in deck and "MN1 n1 inp tail 0 nch_n1" in deck
    assert "MP7 outn clk vdd vdd pch_p7" in deck and "MP10 n2 clk vdd vdd pch_p10" in deck
    assert deck.count(".model") == len(STRONGARM_TOPOLOGY)
    assert "$" not in deck
    with pytest.raises(ValueError):
        build_strongarm_deck({}, vdd_V=1.0, vcm_V=0.6, dvin_V=0.0, load_F=1e-15, clock_period_s=T)


def test_sign_convention_for_injected_dvth() -> None:
    deck = _deck(MN1=0.01, MP5=0.01)
    assert "vto=0.41" in deck  # n: positive dVth raises Vth_n (weaker)
    assert "vto=-0.39" in deck  # p: positive dVth moves Vth_p toward zero (|Vth_p| smaller)
    devs = default_devices({"MP5": 0.01, "MN1": -0.01})
    assert devs["MP5"].vth_V == pytest.approx(-0.39) and devs["MN1"].vth_V == pytest.approx(0.39)
    assert devs["MP6"].vth_V == pytest.approx(-0.4) and devs["MN2"].vth_V == pytest.approx(0.4)
    with pytest.raises(ValueError):
        default_devices({"MX": 0.01})


def _run(vp_end: float, vn_end: float, reset: float = 1.0) -> NgspiceRun:
    t = np.array([0.0, 1.0e-9, 1.98e-9, 2.0e-9])
    vp = np.array([reset, reset, vp_end, vp_end])
    vn = np.array([reset, reset, vn_end, vn_end])
    return NgspiceRun(SimStatus.OK, {"time": t, "v(outp)": vp, "v(outn)": vn}, "time", {})


def test_read_decision_valid_and_invalid() -> None:
    kw = dict(vdd_V=1.0, reset_time_s=1.0e-9, sample_time_s=1.98e-9)
    d = read_decision(_run(1.0, 0.0), **kw)  # type: ignore[arg-type]
    assert d.high is True and d.status is SimStatus.OK
    d = read_decision(_run(0.0, 1.0), **kw)  # type: ignore[arg-type]
    assert d.high is False and d.status is SimStatus.OK
    d = read_decision(_run(0.95, 0.3), **kw)  # type: ignore[arg-type]
    assert d.high is None and d.status is SimStatus.AMBIGUOUS  # split but not rail-to-rail
    d = read_decision(_run(0.55, 0.5), **kw)  # type: ignore[arg-type]
    assert d.high is None and d.status is SimStatus.AMBIGUOUS  # outputs did not split
    d = read_decision(_run(1.0, 0.0, reset=0.5), **kw)  # type: ignore[arg-type]
    assert d.high is None and d.status is SimStatus.AMBIGUOUS  # not precharged
    bad = NgspiceRun(SimStatus.NONCONVERGED, {}, None, {})
    d = read_decision(bad, **kw)  # type: ignore[arg-type]
    assert d.high is None and d.status is SimStatus.NONCONVERGED
    d = read_decision(NgspiceRun(SimStatus.OK, {}, None, {}), **kw)  # type: ignore[arg-type]
    assert d.high is None and d.status is SimStatus.FAILED


def test_decide_rejects_bad_sample_time(tmp_path: Path) -> None:
    for ts in (0.5e-9, 1.0e-9, 1.99e-9, 2.0e-9):  # precharge, clock edge, too near fall, past
        with pytest.raises(ValueError):
            decide(CFG, default_devices(), Stimulus(0.01, T, ts), tmp_path, runtime=FAKE)


def _fake(offset: float, *, bad_at: float | None = None):  # type: ignore[no-untyped-def]
    def f(x: float) -> Decision:
        if bad_at is not None and x > bad_at:
            return Decision(None, SimStatus.NONCONVERGED)
        return Decision(x > offset, SimStatus.OK)

    return f


@pytest.mark.parametrize("off", [0.0, 0.0123, -0.0377, 0.049])
def test_bisection_recovers_offset(off: float) -> None:
    r = find_offset(_fake(off), lo_V=-0.1, hi_V=0.1, tol_V=1e-4)
    assert r.status is SimStatus.OK and r.offset_V is not None and r.uncertainty_V is not None
    assert abs(r.offset_V - off) <= r.uncertainty_V <= 5e-5
    assert r.n_evals <= 2 + 12


def test_bisection_statuses_and_bounds() -> None:
    r = find_offset(_fake(0.5), lo_V=-0.1, hi_V=0.1, tol_V=1e-4)  # never flips in range
    assert r.offset_V is None and r.uncertainty_V is None and r.status is SimStatus.NO_BRACKET
    r = find_offset(_fake(-0.5), lo_V=-0.1, hi_V=0.1, tol_V=1e-4)
    assert r.offset_V is None and r.status is SimStatus.NO_BRACKET
    r = find_offset(_fake(0.03, bad_at=0.02), lo_V=-0.1, hi_V=0.1, tol_V=1e-4)
    assert r.offset_V is None and r.status is SimStatus.NONCONVERGED  # propagated, not zero
    r = find_offset(lambda x: Decision(x < 0, SimStatus.OK), lo_V=-0.1, hi_V=0.1, tol_V=1e-4)
    assert r.offset_V is None and r.status is SimStatus.AMBIGUOUS  # inverted ordering
    r = find_offset(_fake(0.0123), lo_V=-0.1, hi_V=0.1, tol_V=1e-9, max_evals=6)
    assert r.offset_V is None and r.status is SimStatus.NONCONVERGED and r.n_evals == 6
    with pytest.raises(ValueError):
        find_offset(_fake(0.0), lo_V=0.1, hi_V=-0.1, tol_V=1e-4)


def test_measure_offset_with_fake_runner_propagates_status(tmp_path: Path) -> None:
    def runner(deck: str, run_dir: Path, runtime: ngspice.SimulatorRuntime) -> NgspiceRun:
        return NgspiceRun(SimStatus.TIMEOUT, {}, None, {"deck": deck})

    r = measure_offset(CFG, default_devices(), T, tmp_path, runtime=FAKE, runner=runner)
    assert r.offset_V is None and r.status is SimStatus.TIMEOUT


def test_measure_offset_with_synthetic_runner(tmp_path: Path) -> None:
    """Fake runner that 'resolves' by the sign of dVin parsed from the deck: logic only."""
    true_offset = 0.0137

    def runner(deck: str, run_dir: Path, runtime: ngspice.SimulatorRuntime) -> NgspiceRun:
        vp = float(next(s for s in deck.splitlines() if s.startswith("VINP")).split()[-1])
        vn = float(next(s for s in deck.splitlines() if s.startswith("VINN")).split()[-1])
        high = (vp - vn) > true_offset
        return _run(1.0 if high else 0.0, 0.0 if high else 1.0)

    r = measure_offset(CFG, default_devices(), T, tmp_path, runtime=FAKE, runner=runner)
    assert r.offset_V is not None and r.uncertainty_V is not None
    assert abs(r.offset_V - true_offset) <= r.uncertainty_V


def test_decide_requires_inputs(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        decide(CFG, default_devices(), Stimulus(None, T, None), tmp_path, runtime=FAKE)


# ---- real ngspice ---------------------------------------------------------------------------


def _offset(
    tmp_path: Path, rt: ngspice.SimulatorRuntime, tag: str, **dv: float
) -> tuple[float | None, float | None, SimStatus]:
    r = measure_offset(CFG, default_devices(dv), T, tmp_path / tag, runtime=rt)
    return r.offset_V, r.uncertainty_V, r.status


@pytest.mark.needs_ngspice
def test_real_strongarm_decides_both_ways(
    tmp_path: Path, ngspice_runtime: ngspice.SimulatorRuntime
) -> None:
    for i, (dv, want) in enumerate([(0.05, True), (-0.05, False)]):
        d = decide(CFG, default_devices(), Stimulus(dv, T, None), tmp_path / str(i),
                   runtime=ngspice_runtime)  # fmt: skip
        assert d.status is SimStatus.OK and d.high is want, (dv, d.status, d.split_V)


@pytest.mark.needs_ngspice
def test_real_symmetric_offset_within_resolution(
    tmp_path: Path, ngspice_runtime: ngspice.SimulatorRuntime
) -> None:
    off, unc, st = _offset(tmp_path, ngspice_runtime, "sym")
    print(f"SA_SYMMETRIC offset_V={off} uncertainty_V={unc} status={st}")
    assert st is SimStatus.OK and off is not None and unc is not None
    assert abs(off) <= unc + 1e-12  # tie-breaking bias up to one bracket width is expected


@pytest.mark.needs_ngspice
def test_real_injected_offset_sign_magnitude_monotone(
    tmp_path: Path, ngspice_runtime: ngspice.SimulatorRuntime
) -> None:
    """Weakening MN1 by dVth gives offset ~ +dVth, monotone in dVth; MN2 flips the sign.

    Tolerance (pre-registered, not changed after seeing results): |offset - dVth| <= 0.3 dVth
    + uncertainty. To first order an input-pair Vth shift is input-referred 1:1; at F0 the latch
    devices and finite integration time add contributions that could plausibly reach tens of
    percent, hence 30%. This validates the search plumbing (sign, monotonicity, rough
    magnitude), not precision, and says nothing about a real technology.
    """
    seen: list[tuple[float, float]] = []
    lines = []
    for dv in (0.01, 0.02):
        pos = _offset(tmp_path, ngspice_runtime, f"p{dv}", MN1=dv)
        neg = _offset(tmp_path, ngspice_runtime, f"n{dv}", MN2=dv)
        lines.append(f"dVth={dv} MN1 -> {pos}  MN2 -> {neg}")
        print(f"SA_RECOVERY dVth={dv} MN1 -> {pos}  MN2 -> {neg}")
        assert pos[2] is SimStatus.OK and neg[2] is SimStatus.OK, lines
        assert pos[0] is not None and pos[1] is not None
        assert neg[0] is not None and neg[1] is not None
        seen.append((pos[0], neg[0]))
        assert pos[0] > 0 > neg[0], lines
        assert abs(pos[0] - dv) <= 0.3 * dv + pos[1], lines
        assert abs(neg[0] + dv) <= 0.3 * dv + neg[1], lines
    assert seen[1][0] > seen[0][0] and seen[1][1] < seen[0][1], lines
