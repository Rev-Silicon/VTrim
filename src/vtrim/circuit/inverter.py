"""vtrim.circuit.inverter - build, run and extract VTC / delay metrics for the level-1 inverter.

Extraction returns None plus a status when a quantity cannot be defined; it never
substitutes a default. Synthetic F0 fixture cards, no technology claim.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from vtrim.circuit.netlist import MosSpec, build_inverter_deck
from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime, run_deck
from vtrim.core.interfaces import CircuitConfig, FloatArray, ModelLevel, SimStatus, Stimulus

Runner = Callable[..., NgspiceRun]


@dataclass(frozen=True)
class InverterMetrics:
    vm_V: float | None  # switching threshold: Vin where Vout = Vin
    gain_max: float | None  # max |dVout/dVin| (dimensionless)
    monotone: bool | None
    tp_hl_s: float | None
    tp_lh_s: float | None
    status: SimStatus
    is_fixture: bool
    fidelity: ModelLevel
    logs: dict[str, dict[str, str]] = field(default_factory=dict)


def _crossings(x: FloatArray, y: FloatArray, level: float, rising: bool) -> list[float]:
    """Linearly interpolated x where y crosses ``level`` in the given direction."""
    d = y - level
    idx = np.nonzero((d[:-1] < 0) & (d[1:] >= 0) if rising else (d[:-1] > 0) & (d[1:] <= 0))[0]
    return [float(x[i] + (x[i + 1] - x[i]) * d[i] / (d[i] - d[i + 1])) for i in idx]


def vtc_metrics(
    vin: FloatArray, vout: FloatArray, tol_V: float = 1e-6
) -> tuple[float | None, float | None, bool, SimStatus]:
    """(vm, max gain, monotone, status). NO_BRACKET without a Vout=Vin crossing, AMBIGUOUS if >1."""
    monotone = bool(np.all(np.diff(vout) <= tol_V))
    gain = float(np.max(np.abs(np.gradient(vout, vin))))
    cross = _crossings(vin, vout - vin, 0.0, rising=False)
    if not cross:
        return None, gain, monotone, SimStatus.NO_BRACKET
    if len(cross) > 1:
        return None, gain, monotone, SimStatus.AMBIGUOUS
    return cross[0], gain, monotone, SimStatus.OK


def delays(
    t: FloatArray, vin: FloatArray, vout: FloatArray, vdd_V: float
) -> tuple[float | None, float | None]:
    """(tpHL, tpLH): 50% input edge to the next 50% output edge of opposite direction."""
    half = vdd_V / 2
    out: list[float | None] = []
    for in_rising in (True, False):
        t_in = _crossings(t, vin, half, in_rising)
        t_out = [c for c in _crossings(t, vout, half, not in_rising) if t_in and c > t_in[0]]
        out.append(t_out[0] - t_in[0] if t_in and t_out else None)
    return out[0], out[1]


def run_inverter(
    cfg: CircuitConfig,
    mn: MosSpec,
    mp: MosSpec,
    stim: Stimulus,
    run_dir: Path,
    *,
    runtime: SimulatorRuntime,
    runner: Runner = run_deck,
    is_fixture: bool,
    fidelity: ModelLevel,
) -> InverterMetrics:
    """Run VTC and transient decks; the first non-OK status is reported with None metrics."""
    common = dict(
        vdd_V=cfg.VDD_V, load_F=cfg.load_F, temperature_K=cfg.temperature_K, rawfile="out.raw"
    )
    if stim.clock_period_s is None:
        return InverterMetrics(
            None, None, None, None, None, SimStatus.FAILED, is_fixture, fidelity,
            {"error": {"message": "clock_period_s is required for the transient deck"}},
        )  # fmt: skip
    runs: dict[str, NgspiceRun] = {}
    for mode in ("vtc", "tran"):
        deck = build_inverter_deck(mn, mp, mode=mode, clock_period_s=stim.clock_period_s, **common)  # type: ignore[arg-type]
        runs[mode] = runner(deck, run_dir / mode, runtime=runtime)
    logs = {m: r.logs for m, r in runs.items()}
    bad = next((r.status for r in runs.values() if r.status is not SimStatus.OK), None)
    if bad is not None:
        return InverterMetrics(None, None, None, None, None, bad, is_fixture, fidelity, logs)
    try:
        v, t = runs["vtc"], runs["tran"]
        if v.axis is None or t.axis is None:
            raise KeyError("axis")
        vm, gain, mono, status = vtc_metrics(v.axis, v.vectors["v(out)"])
        tphl, tplh = delays(t.axis, t.vectors["v(in)"], t.vectors["v(out)"], cfg.VDD_V)
    except KeyError:
        return InverterMetrics(
            None, None, None, None, None, SimStatus.FAILED, is_fixture, fidelity, logs
        )
    if status is SimStatus.OK and (tphl is None or tplh is None):
        status = SimStatus.NO_BRACKET  # a delay crossing is missing: not an OK result
    return InverterMetrics(vm, gain, mono, tphl, tplh, status, is_fixture, fidelity, logs)
