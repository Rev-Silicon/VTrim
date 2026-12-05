from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from vtrim.circuit import ngspice
from vtrim.circuit.inverter import delays, run_inverter, vtc_metrics
from vtrim.circuit.netlist import MosSpec, build_dc_sweep_deck, build_inverter_deck
from vtrim.core.interfaces import CircuitConfig, ModelLevel, SimStatus, Stimulus

FAKE = ngspice.SimulatorRuntime(Path("/fake/ngspice"), 7.0)
FIXTURE = Path(__file__).parents[1] / "fixtures" / "ngspice" / "tiny_dc.rawtxt"


def _n(**kw: float) -> MosSpec:
    return MosSpec("N1", "n", "d", "g", "s", "b", 1e-6, 1e-7, 0.4, **kw)


def _p(**kw: float) -> MosSpec:
    return MosSpec("P1", "p", "d", "g", "s", "b", 2e-6, 1e-7, -0.4, **kw)


CFG = CircuitConfig("inverter", 1.0, None, 1e-15, 300.15, {"MN1": "n", "MP1": "p"})
STIM = Stimulus(None, 1e-9, None)


def test_card_exact_text_and_separate_deltas() -> None:
    m = _n(dvth_mismatch_V=0.01, dvth_trim_V=-0.03)
    assert m.card() == (
        "* N1: vto = nom 0.4 + mismatch 0.01 + trim -0.03\n"
        ".model nch_n1 nmos level=1 vto=0.38 kp=2e-4 lambda=0.05 phi=0.7"
    )
    assert m.instance() == "MN1 d g s b nch_n1 W=1e-06 L=1e-07"
    assert m.vth_V == pytest.approx(0.38)
    p = _p(dvth_mismatch_V=0.02, dvth_trim_V=0.01)
    assert p.vth_V == pytest.approx(-0.37)  # signed: positive delta moves Vth_p toward zero


def test_signed_vth_validation() -> None:
    with pytest.raises(ValueError):
        MosSpec("X", "p", "d", "g", "s", "b", 1e-6, 1e-7, 0.4)
    with pytest.raises(ValueError):
        MosSpec("X", "n", "d", "g", "s", "b", 0.0, 1e-7, 0.4)


def test_decks_render_with_own_cards() -> None:
    dc = build_dc_sweep_deck(_n(), vds_V=0.05, vg_start_V=0, vg_stop_V=1, vg_step_V=0.01)
    assert ".dc VGS 0 1 0.01" in dc and "VDS d 0 DC 0.05" in dc and "MN1 d g 0 0 nch_n1" in dc
    inv = build_inverter_deck(_n(), _p(), vdd_V=1.0, load_F=1e-15, mode="tran", clock_period_s=1e-9)
    assert "MP1 out in vdd vdd pch_p1" in inv and ".model nch_n1" in inv and ".tran" in inv
    with pytest.raises(ValueError):
        build_inverter_deck(_n(), _p(), vdd_V=1.0, load_F=1e-15, mode="tran")


def test_parse_ascii_raw_fixture() -> None:
    axis, vec = ngspice.parse_ascii_raw(FIXTURE.read_text())
    assert axis == "v-sweep"
    np.testing.assert_allclose(vec["v-sweep"], [0, 0.5, 1])
    np.testing.assert_allclose(vec["v(out)"], [1, 0.5, 0])
    with pytest.raises(ValueError):
        ngspice.parse_ascii_raw("Title: x\n")


class _Proc:
    def __init__(self, rc: int = 0, out: bytes = b"", err: bytes = b"") -> None:
        self.returncode, self.stdout, self.stderr = rc, out, err


def _patch(monkeypatch: pytest.MonkeyPatch, behaviour: object) -> None:

    def fake_run(cmd: list[str], **kw: object) -> _Proc:
        cwd = Path(str(kw["cwd"]))
        if isinstance(behaviour, BaseException):
            raise behaviour
        assert isinstance(behaviour, _Proc)
        if behaviour.returncode == 0 and not behaviour.stdout:
            (cwd / "out.raw").write_text(FIXTURE.read_text())
        return behaviour

    monkeypatch.setattr(ngspice.subprocess, "run", fake_run)


@pytest.mark.parametrize(
    ("behaviour", "status"),
    [
        (_Proc(), SimStatus.OK),
        (subprocess.TimeoutExpired("ngspice", 1, output=b"partial"), SimStatus.TIMEOUT),
        (_Proc(0, b"Error: no convergence in DC analysis"), SimStatus.NONCONVERGED),
        (_Proc(1, b"", b"Timestep too small"), SimStatus.NONCONVERGED),
        (_Proc(1, b"", b"syntax error"), SimStatus.FAILED),
        (_Proc(0, b"finished, no raw"), SimStatus.FAILED),  # exit 0 but no rawfile
    ],
)
def test_status_mapping(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, behaviour: object, status: SimStatus
) -> None:
    _patch(monkeypatch, behaviour)
    run = ngspice.run_deck("* deck\n.end\n", tmp_path, FAKE)
    assert run.status is status
    assert (tmp_path / "deck.cir").exists()
    assert bool(run.vectors) == (status is SimStatus.OK)


def test_missing_ngspice_is_unavailable(tmp_path: Path) -> None:
    run = ngspice.run_deck("* deck\n", tmp_path, ngspice.SimulatorRuntime(None, 7.0))
    assert run.status is SimStatus.UNAVAILABLE and not run.vectors


def test_vtc_and_delay_extraction_synthetic() -> None:
    vin = np.linspace(0, 1, 201)
    vout = 0.5 * (1 - np.tanh(10 * (vin - 0.45)))
    vm, gain, mono, status = vtc_metrics(vin, vout)
    assert status is SimStatus.OK and mono and vm is not None
    assert vm == pytest.approx(0.45, abs=0.01)
    assert gain is not None and gain == pytest.approx(5.0, rel=0.05)
    vm2, _, _, st2 = vtc_metrics(vin, np.full_like(vin, 1.5))  # never crosses Vout=Vin
    assert vm2 is None and st2 is SimStatus.NO_BRACKET

    t = np.linspace(0, 10e-9, 10001)
    v_in = np.clip((t - 1e-9) / 1e-9, 0, 1) - np.clip((t - 5e-9) / 1e-9, 0, 1)
    v_out = 1 - np.clip((t - 2e-9) / 1e-9, 0, 1) + np.clip((t - 6e-9) / 1e-9, 0, 1)
    tphl, tplh = delays(t, v_in, v_out, 1.0)
    assert tphl == pytest.approx(1e-9, rel=1e-3) and tplh == pytest.approx(1e-9, rel=1e-3)
    assert delays(t, v_in, np.ones_like(t), 1.0) == (None, None)


def test_run_inverter_propagates_status(tmp_path: Path) -> None:
    def runner(deck: str, run_dir: Path, **kw: object) -> ngspice.NgspiceRun:
        return ngspice.NgspiceRun(SimStatus.TIMEOUT, logs={"deck": deck})

    res = run_inverter(
        CFG,
        _n(),
        _p(),
        STIM,
        tmp_path,
        runtime=FAKE,
        runner=runner,
        is_fixture=True,
        fidelity=ModelLevel.F0,
    )
    assert res.status is SimStatus.TIMEOUT and res.vm_V is None and res.tp_hl_s is None


@pytest.mark.needs_ngspice
def test_real_inverter_vtc_and_trim_direction(
    tmp_path: Path, ngspice_runtime: ngspice.SimulatorRuntime
) -> None:
    lo = run_inverter(
        CFG,
        _n(),
        _p(),
        STIM,
        tmp_path / "a",
        runtime=ngspice_runtime,
        is_fixture=True,
        fidelity=ModelLevel.F0,
    )
    hi = run_inverter(
        CFG,
        _n(dvth_trim_V=0.05),
        _p(),
        STIM,
        tmp_path / "b",
        runtime=ngspice_runtime,
        is_fixture=True,
        fidelity=ModelLevel.F0,
    )
    assert lo.status is SimStatus.OK and hi.status is SimStatus.OK
    assert lo.monotone and lo.gain_max is not None and lo.gain_max > 1
    assert lo.vm_V is not None and hi.vm_V is not None and hi.vm_V > lo.vm_V
    assert lo.tp_hl_s is not None and lo.tp_hl_s > 0 and lo.tp_lh_s is not None


@pytest.mark.needs_ngspice
def test_real_dc_sweep_shift_moves_current(
    tmp_path: Path, ngspice_runtime: ngspice.SimulatorRuntime
) -> None:
    def idrain(dv: float) -> float:
        deck = build_dc_sweep_deck(
            _n(dvth_trim_V=dv), vds_V=0.5, vg_start_V=0, vg_stop_V=1, vg_step_V=0.5
        )
        run = ngspice.run_deck(deck, tmp_path / f"dv{dv}", ngspice_runtime)
        assert run.status is SimStatus.OK
        return float(abs(run.vectors["i(vds)"][-1]))

    assert idrain(0.1) < idrain(0.0)  # higher Vth_n, less current at fixed Vg


def test_stale_rawfile_is_removed_and_missing_raw_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[int] = []

    def fake_run(cmd: list[str], **kw: object) -> _Proc:
        if not calls:
            (Path(str(kw["cwd"])) / "out.raw").write_text(FIXTURE.read_text())
        calls.append(1)
        return _Proc(0, b"circuit not parsed")  # exit 0, second run writes nothing

    monkeypatch.setattr(ngspice.subprocess, "run", fake_run)
    first = ngspice.run_deck("* a\n.end\n", tmp_path, FAKE)
    second = ngspice.run_deck("* b\n.end\n", tmp_path, FAKE)
    assert first.status is SimStatus.OK
    assert second.status is SimStatus.FAILED and not second.vectors


RECOVERED = (
    b"Warning: Dynamic gmin stepping failed\nNote: Starting source stepping\n"
    b"Note: Transient op finished successfully\n"
)
ABORTED = (
    b"Warning: Dynamic gmin stepping failed\nWarning: source stepping failed\n"
    b"doAnalyses: TRAN:  Timestep too small\ntransient analysis failed\n"
    b"run simulation(s) aborted\n"
)


SINGULAR_RECOVERED = b"Warning: singular matrix:  check node x\nNote: op finished successfully\n"
SINGULAR_FINAL = b"Note: op finished successfully\nError: singular matrix:  check node x\n"


@pytest.mark.parametrize(
    ("out", "status"),
    [
        (RECOVERED, SimStatus.OK),
        (ABORTED, SimStatus.NONCONVERGED),
        (SINGULAR_RECOVERED, SimStatus.OK),
        (SINGULAR_FINAL, SimStatus.NONCONVERGED),
    ],
)
def test_convergence_log_classification(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, out: bytes, status: SimStatus
) -> None:
    def fake_run(cmd: list[str], **kw: object) -> _Proc:
        (Path(str(kw["cwd"])) / "out.raw").write_text(FIXTURE.read_text())
        return _Proc(0, out)

    monkeypatch.setattr(ngspice.subprocess, "run", fake_run)
    assert ngspice.run_deck("* deck\n", tmp_path, FAKE).status is status


def test_run_inverter_missing_delay_is_no_bracket_and_carries_labels(tmp_path: Path) -> None:
    vin = np.linspace(0, 1, 101)
    t = np.linspace(0, 1e-9, 101)

    def runner(deck: str, run_dir: Path, **kw: object) -> ngspice.NgspiceRun:
        if run_dir.name == "vtc":
            vec = {"v-sweep": vin, "v(out)": 1 - vin**2}
            return ngspice.NgspiceRun(SimStatus.OK, vec, "v-sweep", {})
        vec = {"time": t, "v(in)": np.zeros_like(t), "v(out)": np.ones_like(t)}  # no edges
        return ngspice.NgspiceRun(SimStatus.OK, vec, "time", {})

    res = run_inverter(
        CFG,
        _n(),
        _p(),
        STIM,
        tmp_path,
        runtime=FAKE,
        runner=runner,
        is_fixture=True,
        fidelity=ModelLevel.F0,
    )
    assert res.status is SimStatus.NO_BRACKET and res.tp_hl_s is None and res.tp_lh_s is None
    assert res.is_fixture is True and res.fidelity == "F0_surrogate"


def test_run_inverter_without_clock_period_returns_status(tmp_path: Path) -> None:
    res = run_inverter(
        CFG, _n(), _p(), Stimulus(None, None, None), tmp_path,
        runtime=FAKE, is_fixture=True, fidelity=ModelLevel.F0,
    )  # fmt: skip
    assert res.status is SimStatus.FAILED and res.vm_V is None


def test_pmos_netlist_writes_negative_vto() -> None:
    inv = build_inverter_deck(_n(), _p(), vdd_V=1.0, load_F=1e-15, mode="vtc")
    assert ".model pch_p1 pmos level=1 vto=-0.4" in inv
    assert ".model pch_p1 pmos level=1 vto=-0.45" in build_inverter_deck(
        _n(), _p(dvth_trim_V=-0.05), vdd_V=1.0, load_F=1e-15, mode="vtc"
    )


@pytest.mark.needs_ngspice
def test_real_larger_abs_vth_p_lowers_switching_threshold(
    tmp_path: Path, ngspice_runtime: ngspice.SimulatorRuntime
) -> None:
    kw = dict(runtime=ngspice_runtime, is_fixture=True, fidelity=ModelLevel.F0)
    base = run_inverter(CFG, _n(), _p(), STIM, tmp_path / "a", **kw)  # type: ignore[arg-type]
    more = run_inverter(CFG, _n(), _p(dvth_trim_V=-0.05), STIM, tmp_path / "b", **kw)  # type: ignore[arg-type]
    assert base.status is SimStatus.OK and more.status is SimStatus.OK
    assert base.vm_V is not None and more.vm_V is not None and more.vm_V < base.vm_V
