"""vtrim.calibration.controller: coarse-to-fine ISPP-style trim controller (CF-ISPP).

Implements ``Controller.choose(history, budget)`` of ``vtrim.core.interfaces`` following
docs/METHODOLOGY.md section 14.3 (simplified: one electrode, no coordinate search yet).

Information flow (ADR 0003 A7, assumption A-032): the controller reads ONLY
``MeasurementHistory`` (offset observations with their uncertainty, and the pulses it applied)
and ``PulseBudget``. It is stateless: every call replays the history, so the same history always
gives the same action (V-E07-9) and a canary that changes anything outside the history cannot
change the action (V-E07-2).

Conventions (SI, signed): ``Observation.offset_V`` is the input-referred offset e in V; a pulse
voltage is signed. ``sens_sign`` is the sign of d(offset)/d(pulse polarity): the offset moves by
``sens_sign * polarity`` per pulse. It is either a design-time prior (``sens_sign_prior``, e.g.
from the sign of the F1-informed K to dVth map) or learned from the first significant change.
A change is significant when ``|delta e| > k_sig * sqrt(u_k^2 + u_{k-1}^2)``. Observations must
supply ``uncertainty_V`` (and ``meas_sigma_V`` in the config) for this guard to mean anything:
with ``None`` the uncertainty is taken as 0 and any noise counts as a change, so a noise
excursion can learn a false sign (a small residual rate on noisy rail-saturated plants, V-E07-11).

Algorithm per call (first match wins):
  1. last observation not OK                     -> stop SIM_FAILURE / MEASUREMENT_INVALID
  2. |e| <= tolerance_V                          -> stop SUCCESS
  3. pulse or exposure budget exhausted          -> stop PULSE_LIMIT / EXPOSURE_LIMIT
  4. stalled at the amplitude cap                -> stop SATURATION (sign known). With the sign
     unknown, a stall in one polarity first triggers a probe of the other polarity (step 6);
     SATURATION is declared only once both polarities have stalled
  5. offset repeatedly grew without a sign flip  -> stop NO_IMPROVEMENT
  6. sens_sign unknown                           -> probe with a ramping positive pulse; if that
     stalls (n_stall quiet pulses at the cap, no significant change) ramp a negative pulse from
     v_start_V instead. A rail-saturated plant (every relay already at +1) shows no change under
     positive pulses but moves under negative ones, so a positive-only probe would stop on a
     reachable target. The first significant change in either polarity learns sens_sign
  7. otherwise polarity = -sign(e) * sens_sign. First corrective pulse starts at the onset
     amplitude with step ``dv_coarse_V``. A significant overshoot (sign flip) reverses
     polarity, divides the step by ``shrink`` (floor ``dv_min_V``) and restarts one step above
     the learned dead-zone edge of that polarity (the largest amplitude that produced no
     significant change below the smallest one that did; ``v_start_V`` if none was seen).
     Same direction: amplitude += step (ISPP), capped.

The amplitude cap is ``min(v_max_V, budget.max_abs_voltage_V)`` and the duration is
``min(duration_s, budget.max_duration_s)``; no emitted pulse exceeds either.

Limits: single electrode; the pulse-duration switching criterion is not used by the controller;
the stop rule trusts the offset readout (the runner performs an independent verify read).
The controller is plant-agnostic and carries no physics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from vtrim.core.interfaces import (
    MeasurementHistory,
    Observation,
    ProgrammingAction,
    Pulse,
    PulseBudget,
    SimStatus,
    StopReason,
)


@dataclass(frozen=True)
class CFISPPConfig:
    """Controller configuration. Values are scenario inputs, never material facts."""

    electrode_id: str
    tolerance_V: float
    v_start_V: float
    dv_coarse_V: float
    shrink: float
    dv_min_V: float
    v_max_V: float
    duration_s: float
    meas_sigma_V: float  # expected 1-sigma measurement noise; used only by the config guard
    k_sig: float = 3.0
    n_stall: int = 3
    n_regress: int = 3
    sens_sign_prior: int | None = None  # +1, -1 or None (learn)

    def __post_init__(self) -> None:
        for name in (
            "tolerance_V", "v_start_V", "dv_coarse_V", "dv_min_V", "v_max_V", "duration_s",
            "shrink", "k_sig",
        ):  # fmt: skip
            v = getattr(self, name)
            if not (math.isfinite(v) and v > 0):
                raise ValueError(f"{name} must be finite and > 0, got {v!r}")
        if not (math.isfinite(self.meas_sigma_V) and self.meas_sigma_V >= 0):
            raise ValueError("meas_sigma_V must be finite and >= 0")
        if self.shrink <= 1.0:
            raise ValueError("shrink must be > 1")
        if self.dv_min_V > self.dv_coarse_V or self.v_start_V > self.v_max_V:
            raise ValueError("need dv_min_V <= dv_coarse_V and v_start_V <= v_max_V")
        if self.n_stall < 1 or self.n_regress < 1:
            raise ValueError("n_stall and n_regress must be >= 1")
        if self.sens_sign_prior not in (None, 1, -1):
            raise ValueError("sens_sign_prior must be +1, -1 or None")
        if self.tolerance_V < self.k_sig * self.meas_sigma_V:
            raise ValueError(
                "tolerance_V < k_sig * meas_sigma_V: the controller would chase measurement noise"
            )


@dataclass
class _Replay:
    sens_sign: int | None
    step: float
    prev_pol: int | None = None
    prev_amp: float | None = None
    onset: dict[int, float] = field(default_factory=dict)  # smallest significant amplitude
    quiet: dict[int, list[float]] = field(default_factory=dict)  # non-significant amplitudes
    stall: int = 0
    stall_pol: dict[int, int] = field(default_factory=dict)  # per-polarity quiet streak at cap
    regress: int = 0


def _u(o: Observation) -> float:
    return 0.0 if o.uncertainty_V is None else abs(o.uncertainty_V)


def _sign(x: float) -> int:
    return 1 if x > 0 else -1 if x < 0 else 0


def _replay(history: MeasurementHistory, cfg: CFISPPConfig, cap_V: float) -> _Replay:
    """State derived only from (pulse, observation) pairs. Observation k+1 follows pulse k."""
    st = _Replay(sens_sign=cfg.sens_sign_prior, step=cfg.dv_coarse_V)
    obs = history.observations
    for k, pulse in enumerate(history.pulses):
        if k + 1 >= len(obs):
            break  # a pulse whose readout has not arrived yet is not replayed
        a, b = obs[k], obs[k + 1]
        if a.offset_V is None or b.offset_V is None:
            continue
        pol = _sign(pulse.voltage_V)
        amp = abs(pulse.voltage_V)
        delta = b.offset_V - a.offset_V
        significant = abs(delta) > cfg.k_sig * math.hypot(_u(a), _u(b))
        if significant:
            if st.sens_sign is None:
                st.sens_sign = _sign(delta) * pol
            st.onset[pol] = min(st.onset.get(pol, amp), amp)
            flipped = _sign(b.offset_V) != _sign(a.offset_V)
            if flipped and abs(a.offset_V) > cfg.tolerance_V:
                st.step = max(st.step / cfg.shrink, cfg.dv_min_V)
                st.regress = 0
            elif abs(b.offset_V) > abs(a.offset_V):
                st.regress += 1
            else:
                st.regress = 0
            st.stall = 0
            st.stall_pol = {}
        else:
            st.quiet.setdefault(pol, []).append(amp)
            at_cap = amp >= cap_V - 1e-12
            st.stall = st.stall + 1 if at_cap else 0
            st.stall_pol[pol] = st.stall_pol.get(pol, 0) + 1 if at_cap else 0
        st.prev_pol, st.prev_amp = pol, amp
    return st


def _dead_edge(st: _Replay, pol: int) -> float | None:
    """Largest non-significant amplitude of ``pol`` below its smallest significant one."""
    limit = st.onset.get(pol, math.inf)
    below = [a for a in st.quiet.get(pol, []) if a < limit]
    return max(below) if below else None


class CFISPPController:
    """``Controller`` implementation: stateless CF-ISPP (see module docstring)."""

    def __init__(self, cfg: CFISPPConfig) -> None:
        self.cfg = cfg

    def choose(self, history: MeasurementHistory, budget: PulseBudget) -> ProgrammingAction:
        cfg = self.cfg
        if not history.observations:
            return ProgrammingAction(None, StopReason.MEASUREMENT_INVALID)
        last = history.observations[-1]
        if last.status is not SimStatus.OK:
            return ProgrammingAction(None, StopReason.SIM_FAILURE)
        if last.offset_V is None:
            return ProgrammingAction(None, StopReason.MEASUREMENT_INVALID)
        e = last.offset_V
        if abs(e) <= cfg.tolerance_V:
            return ProgrammingAction(None, StopReason.SUCCESS)
        duration = min(cfg.duration_s, budget.max_duration_s)
        if duration <= 0 or budget.used_pulses >= budget.max_pulses:
            return ProgrammingAction(None, StopReason.PULSE_LIMIT)
        if budget.used_exposure_s + duration > budget.max_total_exposure_s:
            return ProgrammingAction(None, StopReason.EXPOSURE_LIMIT)
        cap = min(cfg.v_max_V, budget.max_abs_voltage_V)
        if cap <= 0:
            return ProgrammingAction(None, StopReason.SATURATION)

        st = _replay(history, cfg, cap)
        if st.sens_sign is not None and st.stall >= cfg.n_stall:
            return ProgrammingAction(None, StopReason.SATURATION)
        pos_stalled = st.stall_pol.get(1, 0) >= cfg.n_stall
        neg_stalled = st.stall_pol.get(-1, 0) >= cfg.n_stall
        if st.sens_sign is None and pos_stalled and neg_stalled:
            return ProgrammingAction(None, StopReason.SATURATION)
        if st.regress >= cfg.n_regress:
            return ProgrammingAction(None, StopReason.NO_IMPROVEMENT)

        start = min(cfg.v_start_V, cap)
        if st.sens_sign is None:  # direction unknown: ramp positive, then negative if it stalls
            probe = -1 if pos_stalled else 1
            if st.prev_pol == probe and st.prev_amp is not None:
                amp = min(st.prev_amp + st.step, cap)
            else:
                amp = start
            return ProgrammingAction(Pulse(cfg.electrode_id, probe * amp, duration))

        pol = -_sign(e) * st.sens_sign
        if st.prev_pol is None or pol != st.prev_pol:
            edge = _dead_edge(st, pol)  # restart just above the dead-zone edge of this polarity
            amp = min(start if edge is None else edge + st.step, cap)
        else:
            amp = min((st.prev_amp or start) + st.step, cap)
        return ProgrammingAction(Pulse(cfg.electrode_id, pol * amp, duration))
