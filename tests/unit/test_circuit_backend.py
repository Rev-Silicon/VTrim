from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from vtrim.circuit.backend import NgspiceInverterBackend
from vtrim.circuit.inverter import run_inverter
from vtrim.circuit.netlist import MosSpec
from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime
from vtrim.core.interfaces import (
    CircuitBackend,
    CircuitConfig,
    CompactParams,
    ModelLevel,
    SimStatus,
    Stimulus,
    TransistorPolarity,
)

CFG = CircuitConfig("inverter", 1.0, None, 1e-15, 300.15, {"MN1": "n", "MP1": "p"})
STIM = Stimulus(None, 1e-9, None)
GEOM = {"n": (1e-6, 1e-7), "p": (2e-6, 1e-7)}


def _dev(tid: str, pol: TransistorPolarity, vth: float, trim: float = 0.0) -> CompactParams:
    return CompactParams(tid, pol, vth, 0.0, trim, "synthetic", {}, None, {}, ModelLevel.F0)


DEVS = [_dev("n", TransistorPolarity.N, 0.4), _dev("p", TransistorPolarity.P, -0.4)]


FAKE = SimulatorRuntime(Path("/fake/ngspice"), 5.0)


def _be(
    tmp: Path, analysis: str, runner: object = None, runtime: SimulatorRuntime = FAKE, **kw: object
) -> NgspiceInverterBackend:
    extra = {"runner": runner} if runner else {}
    return NgspiceInverterBackend(tmp, GEOM, analysis=analysis, runtime=runtime, **extra, **kw)  # type: ignore[arg-type]


def test_is_circuit_backend(tmp_path: Path) -> None:
    assert isinstance(_be(tmp_path, "vtc"), CircuitBackend)


@pytest.mark.parametrize(
    ("status", "rc_log", "rc"),
    [
        (SimStatus.TIMEOUT, "timeout", None),
        (SimStatus.NONCONVERGED, "1", 1),
        (SimStatus.FAILED, "2", 2),
        (SimStatus.UNAVAILABLE, None, None),
    ],
)
def test_failure_statuses_map_with_no_data(
    tmp_path: Path, status: SimStatus, rc_log: str | None, rc: int | None
) -> None:
    def runner(deck: str, run_dir: Path, **kw: object) -> NgspiceRun:
        logs = {"deck": deck, "stdout": "o", "error": "boom"}
        if rc_log is not None:
            logs["return_code"] = rc_log
        return NgspiceRun(status, logs=logs)

    cases = (("vtc", {"vm_V", "gain_max_1", "monotone_1"}), ("tran", {"tp_hl_s", "tp_lh_s"}))
    for analysis, keys in cases:
        res = _be(tmp_path, analysis, runner).simulate(CFG, DEVS, STIM)
        assert res.status is status and res.return_code == rc
        assert res.x_values.size == 0 and not res.node_V and not res.supply_A
        assert set(res.metrics) == keys
        assert all(m.value is None and m.status is status for m in res.metrics.values())
        assert set(res.logs) <= {"stdout", "stderr", "deck", "log", "command"}
        assert "boom" in res.logs["stderr"] and res.model_level is ModelLevel.F0


def _ok_runner(vin_out: dict[str, np.ndarray], axis: np.ndarray, name: str):  # type: ignore[no-untyped-def]
    def runner(deck: str, run_dir: Path, **kw: object) -> NgspiceRun:
        vec = {name: axis, "i(vdd)": np.zeros_like(axis), **vin_out}
        return NgspiceRun(SimStatus.OK, vec, name, {"deck": deck, "return_code": "0"})

    return runner


def test_ok_vtc_and_per_metric_status(tmp_path: Path) -> None:
    v = np.linspace(0, 1, 201)
    good = _ok_runner({"v(in)": v, "v(out)": 0.5 * (1 - np.tanh(10 * (v - 0.45)))}, v, "v-sweep")
    res = _be(tmp_path, "vtc", good).simulate(CFG, DEVS, STIM)
    assert res.status is SimStatus.OK and res.return_code == 0 and res.x_quantity == "sweep_V"
    assert res.metrics["vm_V"].status is SimStatus.OK and res.metrics["vm_V"].value is not None
    assert res.metrics["monotone_1"].value == 1.0
    flat = _ok_runner({"v(in)": v, "v(out)": np.full_like(v, 1.5)}, v, "v-sweep")
    res = _be(tmp_path, "vtc", flat).simulate(CFG, DEVS, STIM)
    assert res.status is SimStatus.OK  # the run worked; one metric did not
    assert res.metrics["vm_V"].status is SimStatus.NO_BRACKET and res.metrics["vm_V"].value is None
    assert res.metrics["gain_max_1"].status is SimStatus.OK
    multi = _ok_runner({"v(in)": v, "v(out)": 0.5 + 0.5 * np.sin(12 * v)}, v, "v-sweep")
    res = _be(tmp_path, "vtc", multi).simulate(CFG, DEVS, STIM)
    assert res.metrics["vm_V"].status is SimStatus.AMBIGUOUS and res.metrics["vm_V"].value is None


def test_tran_missing_delay_is_no_bracket(tmp_path: Path) -> None:
    t = np.linspace(0, 10e-9, 10001)
    v_in = np.clip((t - 1e-9) / 1e-9, 0, 1) - np.clip((t - 5e-9) / 1e-9, 0, 1)
    v_out = 1 - np.clip((t - 2e-9) / 1e-9, 0, 1)  # falls, never rises again
    res = _be(tmp_path, "tran", _ok_runner({"v(in)": v_in, "v(out)": v_out}, t, "time")).simulate(
        CFG, DEVS, STIM
    )
    assert res.x_quantity == "time_s"
    assert res.metrics["tp_hl_s"].status is SimStatus.OK
    assert res.metrics["tp_lh_s"].value is None
    assert res.metrics["tp_lh_s"].status is SimStatus.NO_BRACKET


def test_missing_vector_fails_and_missing_period_fails(tmp_path: Path) -> None:
    v = np.linspace(0, 1, 11)
    res = _be(tmp_path, "vtc", _ok_runner({"v(in)": v}, v, "v-sweep")).simulate(CFG, DEVS, STIM)
    assert res.status is SimStatus.FAILED and res.x_values.size == 0
    res = _be(tmp_path, "tran", _ok_runner({}, v, "time")).simulate(
        CFG, DEVS, Stimulus(None, None, None)
    )
    assert res.status is SimStatus.FAILED


def test_deck_identical_and_options_recorded(tmp_path: Path) -> None:
    seen: list[str] = []

    def runner(deck: str, run_dir: Path, **kw: object) -> NgspiceRun:
        seen.append(deck)
        return NgspiceRun(SimStatus.FAILED, logs={"deck": deck})

    _be(tmp_path, "vtc", runner).simulate(CFG, DEVS, STIM)
    _be(tmp_path, "tran", runner).simulate(CFG, DEVS, STIM)
    snap = Path(__file__).parents[1] / "snapshots" / "decks"
    ref = (snap / "inverter_vtc.cir").read_bytes().decode("utf-8")
    assert seen[0].encode("utf-8") == ref.encode("utf-8")
    assert seen[1].encode("utf-8") == (snap / "inverter_tran.cir").read_bytes()
    tmap = CFG.transistor_map
    opt = CircuitConfig("inverter", 1.0, None, 1e-15, 300.15, tmap, {"reltol": "1e-4"})
    _be(tmp_path, "vtc", runner).simulate(opt, DEVS, STIM)
    line = ".options reltol=1e-4\n"
    assert line in seen[2] and seen[2].replace(line, "") == ref


@pytest.mark.needs_ngspice
def test_real_inverter_matches_run_inverter(
    tmp_path: Path, ngspice_runtime: SimulatorRuntime
) -> None:
    devs = [_dev("n", TransistorPolarity.N, 0.4, 0.05), _dev("p", TransistorPolarity.P, -0.4)]
    mn = MosSpec("N1", "n", "d", "g", "s", "b", 1e-6, 1e-7, 0.4, 0.0, 0.05)
    mp = MosSpec("P1", "p", "d", "g", "s", "b", 2e-6, 1e-7, -0.4)
    ref = run_inverter(CFG, mn, mp, STIM, tmp_path / "ref",
        runtime=ngspice_runtime, is_fixture=True, fidelity=ModelLevel.F0)  # fmt: skip
    assert ref.status is SimStatus.OK
    vtc = _be(tmp_path / "a", "vtc", runtime=ngspice_runtime).simulate(CFG, devs, STIM)
    tran = _be(tmp_path / "b", "tran", runtime=ngspice_runtime).simulate(CFG, devs, STIM)
    assert vtc.status is SimStatus.OK and tran.status is SimStatus.OK
    assert vtc.return_code == 0 and "deck" in vtc.logs
    assert vtc.metrics["vm_V"].value == ref.vm_V
    assert vtc.metrics["gain_max_1"].value == ref.gain_max
    assert tran.metrics["tp_hl_s"].value == ref.tp_hl_s
    assert tran.metrics["tp_lh_s"].value == ref.tp_lh_s


def _never(deck: str, run_dir: Path, **kw: object) -> NgspiceRun:
    raise AssertionError("runner must not be called")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("reltol", "1e-4\n.control\nshell calc\n.endc"),
        ("reltol", "1e-4 .control"),
        ("reltol\n.control", "1"),
        ("1bad", "1"),
        ("reltol", ""),
    ],
)
def test_simulator_options_injection_rejected(tmp_path: Path, key: str, value: str) -> None:
    cfg = CircuitConfig("inverter", 1.0, None, 1e-15, 300.15, CFG.transistor_map, {key: value})
    with pytest.raises(ValueError, match="simulator option"):
        _be(tmp_path, "vtc", _never).simulate(cfg, DEVS, STIM)


def test_transistor_map_needs_exactly_one_n_and_one_p(tmp_path: Path) -> None:
    n2 = _dev("n2", TransistorPolarity.N, 0.4)
    geom = {**GEOM, "n2": (1e-6, 1e-7)}
    be = NgspiceInverterBackend(tmp_path, geom, analysis="vtc", runtime=FAKE, runner=_never)
    for tmap, devs in (
        ({"MN1": "n", "MN2": "n2"}, [*DEVS, n2]),  # two n
        ({"MN1": "n"}, DEVS),  # one device
        ({"MN1": "n", "MP1": "p", "MN2": "n2"}, [*DEVS, n2]),  # three
        ({"MN1": "n", "MP1": "missing"}, DEVS),  # unknown id
    ):
        cfg = CircuitConfig("inverter", 1.0, None, 1e-15, 300.15, tmap, {})
        with pytest.raises(ValueError):
            be.simulate(cfg, devs, STIM)


def test_wrong_circuit_id_rejected(tmp_path: Path) -> None:
    cfg = CircuitConfig("latch", 1.0, None, 1e-15, 300.15, CFG.transistor_map, {})
    with pytest.raises(ValueError, match="circuit_id"):
        _be(tmp_path, "vtc", _never).simulate(cfg, DEVS, STIM)


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_nonfinite_gain_is_failed_metric_not_exception(tmp_path: Path) -> None:
    v = np.linspace(0, 1, 11)
    v_in = v.copy()
    v_in[5] = v_in[4]  # repeated Vin -> infinite gradient
    runner = _ok_runner({"v(in)": v_in, "v(out)": 1 - v}, v_in, "v-sweep")
    res = _be(tmp_path, "vtc", runner).simulate(CFG, DEVS, STIM)
    g = res.metrics["gain_max_1"]
    assert g.value is None and g.status is SimStatus.FAILED


def test_tran_without_period_reports_reason_in_stderr(tmp_path: Path) -> None:
    res = _be(tmp_path, "tran", _never).simulate(CFG, DEVS, Stimulus(None, None, None))
    assert res.status is SimStatus.FAILED and "clock_period_s" in res.logs["stderr"]


def test_runtime_is_required(tmp_path: Path) -> None:
    with pytest.raises(TypeError):
        NgspiceInverterBackend(tmp_path, GEOM, analysis="vtc")  # type: ignore[call-arg]
