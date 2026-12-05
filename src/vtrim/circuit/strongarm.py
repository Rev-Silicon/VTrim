"""vtrim.circuit.strongarm - StrongARM sense amp: decision readout and bisection offset search.

Fidelity F0: level-1 synthetic cards (no technology claim). The StrongARM topology is
``classification: assumed`` pending open question H-08 (research/OPEN_QUESTIONS.md).

Conventions (SI, signed Vth):
* ``dVin = V(inp) - V(inn)`` at fixed common mode ``VCM``.
* Decision ``high=True`` means ``V(outp) > V(outn)`` at the sample time. A larger ``dVin``
  favors ``high=True``.
* ``offset_V`` is the input-referred offset: the ``dVin`` at which the decision flips. A
  positive offset means a positive ``dVin`` is needed to balance the amplifier.
* Per-transistor injection is ``MosSpec.dvth_mismatch_V``, added to the signed Vth for both
  polarities: ``vto = Vth_nom + dVth``. A positive dVth raises Vth_n (weaker nFET) and moves
  Vth_p toward zero, i.e. |Vth_p| shrinks (STRONGER pFET). Weakening MN1 (+dVth) therefore gives
  a positive offset; weakening MN2 gives a negative offset.
* A decision is valid only if both outputs were >= ``min_reset_frac * VDD`` at the reset check
  (at least 2 clock edge times before clk rises in the final cycle) and, at the sample time (at
  least 2 edge times before clk falls), the higher output is >= ``rail_frac * VDD`` and the lower
  <= ``(1 - rail_frac) * VDD`` (rail-to-rail). Otherwise the status is AMBIGUOUS and no decision
  is returned, never a guess. A sample time outside the evaluate phase raises ValueError.
* Limitation: on a perfectly symmetric circuit the decision at dVin = 0 is set by numerical
  tie-breaking, so a bias of up to one bracket width (about 2e-4 V at the default tolerance) is
  expected in the symmetric offset. Offsets are F0 level-1 results, not technology claims.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from vtrim.circuit.netlist import CLOCK_EDGE_FRAC, STRONGARM_TOPOLOGY, MosSpec, build_strongarm_deck
from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime, run_deck
from vtrim.core.interfaces import CircuitConfig, SimStatus, Stimulus

Runner = Callable[..., NgspiceRun]

# Synthetic (assumed) sizing: (W_m, L_m) per role. No technology claim.
_GEOMETRY_M = {
    "MN0": (4e-6, 1e-7),
    "MN1": (2e-6, 1e-7),
    "MN2": (2e-6, 1e-7),
    "MN3": (1e-6, 1e-7),
    "MN4": (1e-6, 1e-7),
    "MP5": (2e-6, 1e-7),
    "MP6": (2e-6, 1e-7),
    "MP7": (1e-6, 1e-7),
    "MP8": (1e-6, 1e-7),
    "MP9": (1e-6, 1e-7),
    "MP10": (1e-6, 1e-7),
}
VTH_N_V = 0.4
VTH_P_V = -0.4


def default_devices(dvth_V: Mapping[str, float] | None = None) -> dict[str, MosSpec]:
    """Symmetric synthetic devices; ``dvth_V[role]`` is the signed injected dVth (module doc)."""
    dv = dict(dvth_V or {})
    unknown = set(dv) - set(STRONGARM_TOPOLOGY)
    if unknown:
        raise ValueError(f"unknown device roles {sorted(unknown)}")
    out: dict[str, MosSpec] = {}
    for role, (pol, d, g, s, b) in STRONGARM_TOPOLOGY.items():
        w, ln = _GEOMETRY_M[role]
        vth = VTH_N_V if pol == "n" else VTH_P_V
        out[role] = MosSpec(
            role[1:], pol, d, g, s, b, w, ln, vth, dvth_mismatch_V=dv.get(role, 0.0)
        )
    return out


@dataclass(frozen=True)
class Decision:
    high: bool | None  # True: V(outp) > V(outn); None when no valid decision
    status: SimStatus
    split_V: float | None = None  # V(outp) - V(outn) at the sample time, when read
    logs: dict[str, str] = field(default_factory=dict)


def read_decision(
    run: NgspiceRun,
    *,
    vdd_V: float,
    reset_time_s: float,
    sample_time_s: float,
    rail_frac: float = 0.9,
    min_reset_frac: float = 0.9,
) -> Decision:
    """Decision from a finished transient run. Never guesses: invalid data gives no decision."""
    if run.status is not SimStatus.OK:
        return Decision(None, run.status, None, run.logs)
    try:
        t = run.vectors.get("time", run.axis)
        if t is None:
            raise KeyError("time")
        vp, vn = run.vectors["v(outp)"], run.vectors["v(outn)"]
    except KeyError:
        return Decision(None, SimStatus.FAILED, None, run.logs)
    if not (np.all(np.isfinite(vp)) and np.all(np.isfinite(vn)) and np.all(np.isfinite(t))):
        return Decision(None, SimStatus.FAILED, None, run.logs)
    if sample_time_s > t[-1] or reset_time_s < t[0]:
        return Decision(None, SimStatus.FAILED, None, run.logs)
    p_reset = float(np.interp(reset_time_s, t, vp))
    n_reset = float(np.interp(reset_time_s, t, vn))
    if min(p_reset, n_reset) < min_reset_frac * vdd_V:
        return Decision(None, SimStatus.AMBIGUOUS, None, run.logs)  # outputs not precharged
    s_p = float(np.interp(sample_time_s, t, vp))
    s_n = float(np.interp(sample_time_s, t, vn))
    split = s_p - s_n
    if max(s_p, s_n) < rail_frac * vdd_V or min(s_p, s_n) > (1 - rail_frac) * vdd_V:
        return Decision(None, SimStatus.AMBIGUOUS, split, run.logs)  # not rail-to-rail
    return Decision(split > 0, SimStatus.OK, split, run.logs)


def decide(
    cfg: CircuitConfig,
    devices: Mapping[str, MosSpec],
    stim: Stimulus,
    run_dir: Path,
    *,
    runtime: SimulatorRuntime,
    runner: Runner = run_deck,
    n_cycles: int = 1,
    rail_frac: float = 0.9,
) -> Decision:
    """Simulate ``n_cycles`` clock cycles at ``stim.dVin_V`` and read the last evaluate phase."""
    if cfg.circuit_id != "sense_amp":
        raise ValueError(f"unsupported circuit_id {cfg.circuit_id!r}; expected 'sense_amp'")
    if cfg.VCM_V is None or stim.dVin_V is None or stim.clock_period_s is None:
        raise ValueError("sense_amp needs VCM_V, dVin_V and clock_period_s")
    T = stim.clock_period_s
    deck = build_strongarm_deck(
        dict(devices), vdd_V=cfg.VDD_V, vcm_V=cfg.VCM_V, dvin_V=stim.dVin_V, load_F=cfg.load_F,
        clock_period_s=T, n_cycles=n_cycles, temperature_K=cfg.temperature_K, rawfile="out.raw",
    )  # fmt: skip
    run = runner(deck, run_dir, runtime=runtime)
    edge = T * CLOCK_EDGE_FRAC
    t_end = n_cycles * T
    reset = t_end - T / 2 - 2 * edge  # 2 edge times before clk rises (final cycle)
    latest = t_end - 3 * edge  # 2 edge times before clk falls (fall starts at t_end - edge)
    sample = stim.sample_time_s if stim.sample_time_s is not None else latest
    if not (t_end - T / 2 + edge <= sample <= latest) or sample <= reset:
        raise ValueError(
            f"sample_time_s={sample} must lie in the evaluate phase "
            f"[{t_end - T / 2 + edge}, {latest}] of the final cycle"
        )
    return read_decision(
        run, vdd_V=cfg.VDD_V, reset_time_s=reset, sample_time_s=sample, rail_frac=rail_frac,
    )  # fmt: skip


@dataclass(frozen=True)
class OffsetResult:
    offset_V: float | None
    uncertainty_V: float | None  # half the final bracket
    status: SimStatus
    n_evals: int
    bracket_V: tuple[float, float] | None = None
    trace: tuple[tuple[float, bool | None, SimStatus], ...] = ()


def find_offset(
    decision_at: Callable[[float], Decision],
    *,
    lo_V: float,
    hi_V: float,
    tol_V: float,
    max_evals: int = 40,
) -> OffsetResult:
    """Bisect dVin in [lo, hi] until the bracket is <= tol; offset is its midpoint.

    Requires ``decision_at(lo) is False`` and ``decision_at(hi) is True``. Same decision at both
    ends gives NO_BRACKET; the opposite order gives AMBIGUOUS. Any non-OK decision status stops the
    search and is propagated with ``offset_V=None``. At most ``max_evals`` evaluations
    (exhausting them gives NONCONVERGED).

    ``uncertainty_V`` is the bisection resolution only (half the final bracket). It contains no
    model, numerical or noise uncertainty.
    """
    if not (lo_V < hi_V) or tol_V <= 0 or max_evals < 2:
        raise ValueError("need lo < hi, tol > 0 and max_evals >= 2")
    trace: list[tuple[float, bool | None, SimStatus]] = []

    def ev(x: float) -> Decision:
        d = decision_at(x)
        trace.append((x, d.high, d.status))
        return d

    def stop(status: SimStatus, br: tuple[float, float] | None = None) -> OffsetResult:
        return OffsetResult(None, None, status, len(trace), br, tuple(trace))

    d_lo, d_hi = ev(lo_V), ev(hi_V)
    for d in (d_lo, d_hi):
        if d.status is not SimStatus.OK or d.high is None:
            return stop(d.status if d.status is not SimStatus.OK else SimStatus.FAILED)
    if d_lo.high == d_hi.high:
        return stop(SimStatus.NO_BRACKET)
    if d_lo.high:  # decision is high at the low end: inverted or non-monotone
        return stop(SimStatus.AMBIGUOUS)
    lo, hi = lo_V, hi_V
    while hi - lo > tol_V:
        if len(trace) >= max_evals:
            return stop(SimStatus.NONCONVERGED, (lo, hi))
        mid = 0.5 * (lo + hi)
        d = ev(mid)
        if d.status is not SimStatus.OK or d.high is None:
            return stop(d.status if d.status is not SimStatus.OK else SimStatus.FAILED, (lo, hi))
        if d.high:
            hi = mid
        else:
            lo = mid
    offset = 0.5 * (lo + hi)
    return OffsetResult(offset, 0.5 * (hi - lo), SimStatus.OK, len(trace), (lo, hi), tuple(trace))


def measure_offset(
    cfg: CircuitConfig,
    devices: Mapping[str, MosSpec],
    clock_period_s: float,
    run_dir: Path,
    *,
    runtime: SimulatorRuntime,
    runner: Runner = run_deck,
    range_V: float = 0.1,
    tol_V: float = 2e-4,
    n_cycles: int = 1,
    max_evals: int = 40,
) -> OffsetResult:
    """Input-referred offset by bisection over dVin in [-range_V, +range_V]; one sim per probe."""
    if not math.isfinite(range_V) or range_V <= 0:
        raise ValueError("range_V must be positive and finite")
    count = 0

    def at(dvin: float) -> Decision:
        nonlocal count
        count += 1
        stim = Stimulus(dvin, clock_period_s, None)
        return decide(
            cfg, devices, stim, run_dir / f"sim_{count:03d}", runtime=runtime, runner=runner,
            n_cycles=n_cycles,
        )  # fmt: skip

    return find_offset(at, lo_V=-range_V, hi_V=range_V, tol_V=tol_V, max_evals=max_evals)
