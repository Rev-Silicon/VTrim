"""Quasi-static imprint and read-disturb scenarios on a relay (hysteron) population (A-018, A-030).

All inputs are explicit scenario values (classification ``assumed``), not fitted models. Relays
follow the F0 rule of ``experiments.e07.TrimPlant``: s = +1 where v >= up, s = -1 where v <= down.

* Imprint: both switching thresholds shift by ``shift_V`` (up + d, down + d; d > 0 favours s = -1).
  If a shifted threshold crosses zero bias, the relay relaxes at v = 0. That is the stated, explicit
  consequence of the scenario, not a side effect of programming.
* Read disturb (quasi-static): a read bias flips every relay whose threshold it reaches. Repeated
  identical reads are idempotent (no accumulation), so the read count does not enter. The
  time-dependent part needs the HZO switching-time law (H-10) and is reported as unavailable.
"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt

from vtrim.core.interfaces import FloatArray

StateArray = npt.NDArray[np.int8]  # relay states in {-1, +1}

TIME_DEPENDENT_DISTURB = {
    "status": "unavailable",
    "reason": "needs the kinetics inputs read_pulse_s, n_reads, kinetics_set (A-061); "
    "not zero, not estimated",
}


def bias_flips(s: StateArray, up: FloatArray, down: FloatArray, v: float) -> StateArray:
    """Relay states after a quasi-static bias ``v`` (same rule as the trim plant's ``apply``)."""
    if not math.isfinite(v):
        raise ValueError("bias must be finite")
    return np.where(v >= up, 1, np.where(v <= down, -1, s)).astype(np.int8)


def apply_imprint(
    s: StateArray, up: FloatArray, down: FloatArray, *, shift_V: float
) -> tuple[StateArray, FloatArray, FloatArray, int]:
    """Shift both thresholds by ``shift_V``, relax at zero bias. Returns (s, up, down, flips)."""
    if isinstance(shift_V, bool) or not math.isfinite(shift_V):
        raise ValueError("imprint needs an explicit finite shift_V")
    up2, down2 = up + shift_V, down + shift_V
    s2 = bias_flips(s, up2, down2, 0.0)
    return s2, up2, down2, int(np.count_nonzero(s2 != s))


def apply_read_disturb(
    s: StateArray, up: FloatArray, down: FloatArray, *, read_bias_V: float
) -> tuple[StateArray, int]:
    """Quasi-static read at ``read_bias_V`` (A-030 boundary). Returns (s, flips)."""
    if isinstance(read_bias_V, bool) or not math.isfinite(read_bias_V):
        raise ValueError("read disturb needs an explicit finite read_bias_V")
    s2 = bias_flips(s, up, down, read_bias_V)
    return s2, int(np.count_nonzero(s2 != s))
