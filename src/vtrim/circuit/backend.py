"""vtrim.circuit.backend - ``CircuitBackend`` adapter over the level-1 ngspice inverter.

One analysis per result (ADR 0003 A13): ``analysis="vtc"`` gives a DC sweep (``sweep_V``),
``analysis="tran"`` a transient (``time_s``). Each metric carries its own status (A10); a
failed run yields empty data and metrics whose value is None with the run status. The
inverter composite (VTC + transient) lives outside the contract, in ``run_inverter``.

``CompactParams`` carries no geometry, so W and L come from the constructor, keyed by
``transistor_id``. ``is_fixture`` is a property of this backend (synthetic F0 cards), not of
``CircuitResult``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Literal

import numpy as np

from vtrim.circuit.inverter import delays, vtc_metrics
from vtrim.circuit.netlist import MosSpec, build_inverter_deck
from vtrim.circuit.ngspice import NgspiceRun, run_deck
from vtrim.core.interfaces import (
    LOG_KEYS,
    CircuitConfig,
    CircuitResult,
    CompactParams,
    FloatArray,
    MetricValue,
    ModelLevel,
    SimStatus,
    Stimulus,
    TransistorPolarity,
)

Runner = Callable[..., NgspiceRun]
Analysis = Literal["vtc", "tran"]
_METRIC_KEYS = {
    "vtc": ("vm_V", "gain_max_1", "monotone_1"),
    "tran": ("tp_hl_s", "tp_lh_s"),
}


def _return_code(raw: str | None) -> int | None:
    try:
        return int(raw) if raw is not None else None
    except ValueError:
        return None  # "timeout" and other non-numeric markers


def _flat_logs(logs: Mapping[str, str]) -> dict[str, str]:
    out = {k: v for k, v in logs.items() if k in LOG_KEYS}
    if "error" in logs:  # keep the diagnostic visible without an off-contract key
        out["stderr"] = "\n".join(s for s in (out.get("stderr", ""), logs["error"]) if s)
    return out


def _with_options(deck: str, options: Mapping[str, str]) -> str:
    if not options:
        return deck
    line = ".options " + " ".join(f"{k}={v}" for k, v in sorted(options.items()))
    lines = deck.split("\n")
    at = next(i for i, s in enumerate(lines) if s.startswith(".temp")) + 1
    return "\n".join([*lines[:at], line, *lines[at:]])


class NgspiceInverterBackend:
    """``CircuitBackend`` for the CMOS inverter (``circuit.circuit_id == "inverter"``)."""

    def __init__(
        self,
        run_dir: Path,
        geometry_m: Mapping[str, tuple[float, float]],
        *,
        analysis: Analysis,
        timeout_s: float = 60.0,
        runner: Runner = run_deck,
        model_level: ModelLevel = ModelLevel.F0,
        is_fixture: bool = True,
    ) -> None:
        self.run_dir = run_dir
        self.geometry_m = dict(geometry_m)  # transistor_id -> (W_m, L_m)
        self.analysis: Analysis = analysis
        self.timeout_s = timeout_s
        self.runner = runner
        self.model_level = model_level
        self.is_fixture = is_fixture

    def _spec(self, name: str, dev: CompactParams) -> MosSpec:
        if dev.Vth_nominal_V is None or dev.dVth_mismatch_V is None or dev.dVth_trim_V is None:
            raise ValueError(f"device {dev.transistor_id!r} has no Vth terms (status {dev.status})")
        w, ln = self.geometry_m[dev.transistor_id]
        return MosSpec(
            name, dev.polarity.value, "d", "g", "s", "b", w, ln,
            dev.Vth_nominal_V, dev.dVth_mismatch_V, dev.dVth_trim_V,
        )  # fmt: skip

    def _failed(self, status: SimStatus, run: NgspiceRun | None) -> CircuitResult:
        x_q = "sweep_V" if self.analysis == "vtc" else "time_s"
        logs = _flat_logs(run.logs) if run else {}
        rc = _return_code(run.logs.get("return_code")) if run else None
        return CircuitResult(
            np.empty(0), x_q, {}, {}, None, status, rc, logs, self.model_level,
            {k: MetricValue(None, status) for k in _METRIC_KEYS[self.analysis]},
        )  # fmt: skip

    def simulate(
        self,
        circuit: CircuitConfig,
        devices: list[CompactParams],
        stimulus: Stimulus,
    ) -> CircuitResult:
        by_id = {d.transistor_id: d for d in devices}
        pair: dict[TransistorPolarity, MosSpec] = {}
        for dev_name, tid in circuit.transistor_map.items():
            dev = by_id.get(tid)
            if dev is None:
                raise ValueError(f"transistor_map names {tid!r} but no such device was supplied")
            pair[dev.polarity] = self._spec(dev_name.removeprefix("M"), dev)
        if set(pair) != {TransistorPolarity.N, TransistorPolarity.P}:
            raise ValueError("inverter needs exactly one n and one p device in transistor_map")
        if self.analysis == "tran" and stimulus.clock_period_s is None:
            return self._failed(SimStatus.FAILED, None)  # required for the tran deck
        deck = build_inverter_deck(
            pair[TransistorPolarity.N],
            pair[TransistorPolarity.P],
            vdd_V=circuit.VDD_V,
            load_F=circuit.load_F,
            temperature_K=circuit.temperature_K,
            mode=self.analysis,
            clock_period_s=stimulus.clock_period_s,
            rawfile="out.raw",
        )
        deck = _with_options(deck, circuit.simulator_options)
        run = self.runner(deck, self.run_dir / self.analysis, timeout_s=self.timeout_s)
        if run.status is not SimStatus.OK:
            return self._failed(run.status, run)
        try:
            if run.axis is None:
                raise KeyError("axis")
            vin, vout = run.vectors["v(in)"], run.vectors["v(out)"]
            supply: dict[str, FloatArray] = {"vdd": run.vectors["i(vdd)"]}
            if self.analysis == "vtc":
                metrics = self._vtc(run.axis, vout, circuit)
            else:
                metrics = self._tran(run.axis, vin, vout, circuit)
        except KeyError:
            return self._failed(SimStatus.FAILED, run)
        return CircuitResult(
            run.axis, "sweep_V" if self.analysis == "vtc" else "time_s",
            {"in": vin, "out": vout}, supply, None, SimStatus.OK,
            _return_code(run.logs.get("return_code")), _flat_logs(run.logs),
            self.model_level, metrics,
        )  # fmt: skip

    @staticmethod
    def _vtc(vin: FloatArray, vout: FloatArray, cfg: CircuitConfig) -> dict[str, MetricValue]:
        vm, gain, mono, status = vtc_metrics(vin, vout)
        return {
            "vm_V": MetricValue(vm, status),
            "gain_max_1": MetricValue(gain, SimStatus.OK),
            "monotone_1": MetricValue(float(mono), SimStatus.OK),
        }

    @staticmethod
    def _tran(
        t: FloatArray, vin: FloatArray, vout: FloatArray, cfg: CircuitConfig
    ) -> dict[str, MetricValue]:
        hl, lh = delays(t, vin, vout, cfg.VDD_V)
        return {
            k: MetricValue(v, SimStatus.OK if v is not None else SimStatus.NO_BRACKET)
            for k, v in (("tp_hl_s", hl), ("tp_lh_s", lh))
        }
