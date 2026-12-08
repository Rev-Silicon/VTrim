"""Retention scenario on a relay (hysteron) state: an explicit fractional loss (A-018, V-E02-11).

There is no kinetic law (Q-FE-07 unresolved), so elapsed time is a recorded label, never mapped to
a loss. Both ``elapsed_time_s`` and ``loss_fraction`` are keyword-only with no defaults: a call
without them raises (V-E02-11). ``loss_fraction`` is a scenario input (classification ``assumed``),
not a fitted retention model, and no lifetime is claimed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

StateArray = npt.NDArray[np.int8]  # relay states in {-1, +1}


@dataclass(frozen=True)
class RetentionResult:
    s: StateArray  # new relay states in {-1, +1}
    flips: int  # number of relays returned against the retained polarization
    p_before: float  # mean(s) before
    p_after: float  # mean(s) after (quantized to 2/N)
    elapsed_time_s: float  # label only, not used to compute the loss
    loss_fraction: float  # requested fractional loss of retained polarization
    classification: str = "assumed"


def apply_retention_loss(
    s: StateArray,
    *,
    elapsed_time_s: float,
    loss_fraction: float,
    rng: np.random.Generator,
) -> RetentionResult:
    """Lose ``loss_fraction`` of the retained net polarization P = mean(s).

    ``k = round(loss_fraction * P * N / 2)`` randomly chosen relays aligned with sign(P) flip, so
    P_after = P_before (1 - loss_fraction) up to a quantization of 2/N. Elapsed time must be
    given and positive but does not enter the loss.
    """
    if isinstance(elapsed_time_s, bool) or not (
        math.isfinite(elapsed_time_s) and elapsed_time_s > 0.0
    ):
        raise ValueError("retention needs an explicit finite elapsed_time_s > 0")
    if isinstance(loss_fraction, bool) or not (
        math.isfinite(loss_fraction) and 0.0 <= loss_fraction <= 1.0
    ):
        raise ValueError("retention needs an explicit loss_fraction in [0, 1]")
    arr = np.asarray(s)
    if arr.ndim != 1 or arr.size == 0 or not np.all(np.abs(arr) == 1):
        raise ValueError("s must be a nonempty 1-D array with entries in {-1, +1}")
    n = arr.size
    p0 = float(arr.mean())
    out = arr.copy()
    flips = 0
    if p0 != 0.0 and loss_fraction > 0.0:
        sign = 1 if p0 > 0 else -1
        aligned = np.flatnonzero(out == sign)
        k = min(int(round(loss_fraction * abs(p0) * n / 2.0)), aligned.size)
        if k > 0:
            pick = rng.choice(aligned, size=k, replace=False)
            out[pick] = -sign
            flips = k
    return RetentionResult(out, flips, p0, float(out.mean()), float(elapsed_time_s),
                           float(loss_fraction))  # fmt: skip
