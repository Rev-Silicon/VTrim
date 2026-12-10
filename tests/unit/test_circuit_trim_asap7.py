"""Trim injection on the ASAP7 BSIM-CMG path (A-065, A-066, Q-CIR-01). F1 predictive-PDK card.

Synthetic tests always run. The real tests skip cleanly unless ngspice, the compiled bsimcmg.osdi
and the fetched ASAP7 cards are present. Tolerances are fixed before the runs: the injected shift
must be recovered with |dVth_extracted - dVth_requested| <= 1% of the shift or 0.2 mV.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from vtrim.circuit import asap7
from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.execution.executor import JobUnavailable
from vtrim.experiments import _assets, e04, e05, e10, overhead
from vtrim.experiments.registry import EXPERIMENTS


def _real() -> tuple[SimulatorRuntime, asap7.Assets]:
    exe = shutil.which("ngspice")
    assets = _assets.find("TT")
    if exe is None or assets is None:
        pytest.skip("needs ngspice, bsimcmg.osdi and fetched ASAP7 cards")
    return SimulatorRuntime(Path(exe), 180.0), assets


# ---------------------------------------------------------------- synthetic
def test_delvtrand_sign_mapping_is_polarity_dependent() -> None:
    # verified numerically: slope of dVth vs DELVTRAND is -1 (n) and +1 (p)
    assert asap7.delvtrand_for(0.05, +1) == pytest.approx(-0.05)
    assert asap7.delvtrand_for(0.05, -1) == pytest.approx(+0.05)
    assert asap7.series_for(0.05, +1) == asap7.series_for(0.05, -1) == pytest.approx(-0.05)


def test_device_lines_delvtrand_and_series() -> None:
    n = asap7.Device(1, 0.03, nfin=2)
    p = asap7.Device(-1, 0.03, nfin=2)
    ln = " ".join(asap7.device_lines("n", "d", "g", "0", n, "delvtrand"))
    lp = " ".join(asap7.device_lines("p", "d", "g", "vdd", p, "delvtrand"))
    assert "DELVTRAND=-0.03" in ln and "nmos_rvt" in ln and "NFIN=2" in ln
    assert "DELVTRAND=0.03" in lp and "pmos_rvt" in lp
    ls = asap7.device_lines("n", "d", "g", "0", n, "series_gate")
    assert any(x.startswith("Vn_off n_gi g -0.03") for x in ls)
    assert any(x.startswith("Nn d n_gi 0 0") for x in ls)
    zero = asap7.device_lines("n", "d", "g", "0", asap7.Device(1), "delvtrand")
    assert "DELVTRAND" not in " ".join(zero)  # no shift, no parameter written


def test_device_rejects_non_finite_shift() -> None:
    with pytest.raises(ValueError):
        asap7.device_lines("n", "d", "g", "0", asap7.Device(1, float("nan")), "delvtrand")


def test_missing_assets_report_none() -> None:
    assert asap7.find_assets("XX") is None


def test_find_assets_corners_and_rejects_unknown(tmp_path: Path) -> None:
    (tmp_path / "bsimcmg.osdi").write_bytes(b"x")
    for c in asap7.CORNERS:
        (tmp_path / f"7nm_{c}_160803.pm").write_text("x")
    for c in ("TT", "FF", "SS"):
        assert asap7.find_assets(c, osdi=tmp_path / "bsimcmg.osdi", cards_dir=tmp_path) is not None
    assert asap7.find_assets("FS", osdi=tmp_path / "bsimcmg.osdi", cards_dir=tmp_path) is None
    for mod in (e04, e05):
        with pytest.raises(ValueError, match="corner"):
            mod.run({"corner": "XX"}, 0, SimulatorRuntime(Path("ngspice"), 1.0))


def test_nonphysical_dc_solution_is_flagged_not_returned() -> None:
    """Regression for the E05 -50 mV case: Vout above VDD with |I(Vdd)| ~ 1e7 A (A-067)."""
    vin = np.linspace(0.0, 0.7, 8)
    bad_v, bad_i = vin + 0.05, np.full(8, -8.6e6)
    assert "non-physical" in asap7._nonphysical(bad_v, bad_i, 0.7, 4)
    assert "non-physical" in asap7._nonphysical(np.full(8, 0.5), bad_i, 0.7, 4)
    assert asap7._nonphysical(0.7 - vin, np.full(8, 1e-5), 0.7, 4) == ""


def test_inverter_deck_seeds_output_high() -> None:
    assert asap7._nodeset(0.7) == "\n.nodeset v(out)=0.7"


def test_overhead_interpolation_and_no_extrapolation() -> None:
    g = np.linspace(-0.12, 0.12, 9)
    vals = {
        "tphl_s": 10e-12 * (1 + g),
        "tplh_s": 10e-12 * np.ones(9),
        "delay_s": 10e-12 * (1 + g / 2),
        "energy_J": 1e-15 * np.ones(9),
        "leakage_A": 1e-9 * np.exp(-g / 0.05),
    }
    tab = overhead.Table(g, vals)
    at0 = overhead.evaluate(tab, 0.0)
    assert at0["delay_rel"] == pytest.approx(0.0, abs=1e-12)
    assert at0["leakage_rel"] == pytest.approx(0.0, abs=1e-12)
    x = overhead.evaluate(tab, -0.05)  # off-grid point: log-linear leakage is exact for exp
    assert x["leakage_A"] == pytest.approx(1e-9 * np.exp(0.05 / 0.05), rel=2e-2)
    assert x["delay_rel"] == pytest.approx(-0.025, abs=1e-9)
    out = overhead.evaluate(tab, 0.13)  # outside the grid: None, never extrapolated
    assert all(v is None for v in out.values())
    assert all(v is None for v in overhead.evaluate(tab, None).values())


def test_e10_without_load_keeps_overheads_unavailable() -> None:
    from vtrim.execution.seeds import sample_seed

    o = e10.run({}, sample_seed(42, 1))
    assert o.metrics["V1.delay_s"] is None and o.metrics["V1.energy_J"] is None
    assert o.data["labels"]["overhead_circuit_status"].startswith("unavailable")
    assert set(o.metrics) >= {f"B0.{f}" for f in overhead.REL}


def test_e10_with_load_but_no_ngspice_is_unavailable_not_zero() -> None:
    from vtrim.execution.seeds import sample_seed

    o = e10.run({"inv_load_F": 1e-15}, sample_seed(42, 1), SimulatorRuntime(None, 1.0))
    assert o.data["labels"]["overhead_circuit_status"].startswith("unavailable")
    assert all(o.metrics[f"{v}.delay_s"] is None for v in e10.VARIANTS)


def test_e10_rejects_bad_circuit_inputs() -> None:
    with pytest.raises(ValueError):
        e10.run({"inv_load_F": 0.0}, 1)
    with pytest.raises(ValueError):
        e10.run({"inv_vdd_V": float("nan")}, 1)


def test_e04_e05_unavailable_without_assets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_assets, "find", lambda corner="TT": None)
    rt = SimulatorRuntime(Path("ngspice"), 1.0)
    with pytest.raises(JobUnavailable):
        e04.run({}, 0, rt)
    with pytest.raises(JobUnavailable):
        e05.run({"load_F": 1e-15}, 0, rt)
    with pytest.raises(JobUnavailable):
        e04.run({}, 0, SimulatorRuntime(None, 1.0))


def test_e04_e05_input_validation() -> None:
    rt = SimulatorRuntime(Path("ngspice"), 1.0)
    for mod in (e04, e05):
        with pytest.raises(ValueError):
            mod.run({"bogus": 1.0}, 0, rt)
        with pytest.raises(ValueError):
            mod.run({"mode": "nope"}, 0, rt)
    with pytest.raises(ValueError):
        e04.run({"trim_span_V": -0.1}, 0, rt)
    with pytest.raises(ValueError):
        e05.run({"load_F": float("inf")}, 0, rt)


def test_registry_wires_e04_e05_with_labels() -> None:
    for eid in ("E04", "E05"):
        spec = EXPERIMENTS[eid]
        assert spec.target == f"vtrim.experiments.{eid.lower()}:run"
        assert spec.is_fixture
        assert any("relative only" in n for n in spec.notes)
    assert any("capmod" in n for n in EXPERIMENTS["E05"].notes)
    assert "inv_load_F" in EXPERIMENTS["E10"].sweepable


# ---------------------------------------------------------------- real (skip cleanly)
@pytest.mark.needs_ngspice
def test_real_delvtrand_round_trip_both_polarities() -> None:
    rt, assets = _real()
    with tempfile.TemporaryDirectory(prefix="trim_test_") as tmp:
        work = Path(tmp)
        for pol in (1, -1):
            base = asap7.Device(pol, nfin=1)
            c0 = asap7.id_vg(rt, assets, work, base, "delvtrand", vds_V=0.05)
            assert not c0.unrecognized or "delvtrand" not in c0.unrecognized
            v0 = asap7.signed_vth(c0, base)
            assert v0 is not None and v0 * pol > 0  # Vth_p < 0
            for d in (-0.05, 0.05):
                dev = asap7.Device(pol, d, nfin=1)
                c = asap7.id_vg(rt, assets, work, dev, "delvtrand", vds_V=0.05)
                v = asap7.signed_vth(c, dev)
                assert v is not None
                assert "delvtrand" not in c.unrecognized  # accepted as an instance parameter
                assert abs((v - v0) - d) <= max(0.01 * abs(d), 2e-4), (pol, d, v - v0)


@pytest.mark.needs_ngspice
def test_real_series_gate_matches_delvtrand_dc() -> None:
    rt, assets = _real()
    with tempfile.TemporaryDirectory(prefix="trim_test_") as tmp:
        work = Path(tmp)
        for pol in (1, -1):
            dev = asap7.Device(pol, 0.04, nfin=1)
            a = asap7.signed_vth(asap7.id_vg(rt, assets, work, dev, "delvtrand", vds_V=0.05), dev)
            b = asap7.signed_vth(asap7.id_vg(rt, assets, work, dev, "series_gate", vds_V=0.05), dev)
            assert a is not None and b is not None
            assert abs(a - b) <= 2e-4


@pytest.mark.needs_ngspice
def test_real_e05_direction_and_delay_smoke() -> None:
    """Raising Vth_n raises the switching point; raising |Vth_p| lowers it (V-E05-3)."""
    rt, assets = _real()
    with tempfile.TemporaryDirectory(prefix="trim_test_") as tmp:
        work = Path(tmp)
        n0, p0 = asap7.Device(1), asap7.Device(-1)
        base = asap7.inverter_dc(rt, assets, work, n0, p0, "delvtrand")
        up_n = asap7.inverter_dc(rt, assets, work, asap7.Device(1, 0.04), p0, "delvtrand")
        up_p = asap7.inverter_dc(rt, assets, work, n0, asap7.Device(-1, -0.04), "delvtrand")
        assert base.vm_V is not None and up_n.vm_V is not None and up_p.vm_V is not None
        assert up_n.vm_V > base.vm_V  # Vth_n up -> VM up
        assert up_p.vm_V < base.vm_V  # |Vth_p| up (signed dvth < 0) -> VM down
        tr = asap7.inverter_tran(rt, assets, work, n0, p0, "delvtrand", load_F=1e-15)
        assert tr.status.value == "ok"
        assert tr.tphl_s is not None and tr.tphl_s > 0
        assert tr.tplh_s is not None and tr.tplh_s > 0
        assert tr.energy_J is not None and tr.energy_J > 0
    assert 0 < (base.leakage_A or 0) < 1e-6


@pytest.mark.needs_ngspice
def test_real_e05_minus_50mV_n_only_regression() -> None:
    """DELVTRAND = +0.05 V on the NMOS gave a spurious DC root (Vout = Vin + 0.05 V, |I| ~ 1e7 A)
    and a nonconverged transient; the Vout seed removes it (A-067). Neighbours stay unchanged."""
    rt, assets = _real()
    p0 = asap7.Device(-1)
    with tempfile.TemporaryDirectory(prefix="trim_test_") as tmp:
        work = Path(tmp)
        for d in (-0.05, -0.0499999, -0.0500001):
            n = asap7.Device(1, d)
            dc = asap7.inverter_dc(rt, assets, work, n, p0, "delvtrand")
            assert dc.status.value == "ok", (d, dc.reason)
            assert dc.vm_V is not None and 0.3 < dc.vm_V < 0.35
            assert dc.vout_high_V == pytest.approx(0.7, abs=5e-3)
            assert dc.vout_low_V is not None and abs(dc.vout_low_V) < 5e-3
            tr = asap7.inverter_tran(rt, assets, work, n, p0, "delvtrand", load_F=1e-15)
            assert tr.status.value == "ok", (d, tr.reason)
        a = asap7.inverter_dc(rt, assets, work, asap7.Device(1, -0.0499999), p0, "delvtrand")
        b = asap7.inverter_dc(rt, assets, work, asap7.Device(1, -0.0500001), p0, "delvtrand")
        assert a.vm_V is not None and b.vm_V is not None
        assert abs(a.vm_V - b.vm_V) < 1e-4  # smooth through the former singular point


@pytest.mark.slow
@pytest.mark.needs_ngspice
def test_real_e04_small_run_status_per_metric() -> None:
    rt, _ = _real()
    out: Any = e04.run({"trim_span_V": 0.05}, 0, rt)
    assert out.failed_cases == ()
    st = out.data["metric_status"]
    assert st["dvth_V.n.p50mV"] == "ok" and st["dvth_V.p.p50mV"] == "ok"
    assert out.metrics["dvth_slope.n"] == pytest.approx(1.0, abs=0.01)  # signed shift recovered
    assert out.metrics["dvth_slope.p"] == pytest.approx(1.0, abs=0.01)
    assert out.metrics["ioff_rel.n.p50mV"] < 1.0 < out.metrics["ioff_rel.n.m50mV"]
