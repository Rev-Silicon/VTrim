"""Paired-comparison statistics for E08/E10 (VALIDATION section 9; owner E).

Plain numpy/scipy helpers with no domain imports. Conventions:

* a missing value is ``None`` / ``nan`` input; helpers never turn it into zero;
* unconditional quantiles of |O| treat an invalid sample as +inf (section 9.6 rule 4), so an
  unconditional p95 is ``None`` ("undefined") when 5% or more of the requested samples are invalid;
* paired intervals resample ONE index array over complete pairs (section 9.5).

The bootstrap tries BCa and falls back to the percentile method, recording the fallback in the
returned ``method`` (METHODOLOGY / VALIDATION 9.5). The bootstrap stream is analysis-only.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats as _st  # type: ignore[import-untyped]

BOOTSTRAP_RESAMPLES = 2000  # development default; section 9.5 uses 9999 for final runs
BOOTSTRAP_SEED = 20261207  # fixed analysis-only stream (never touches simulation draws)


def wilson_interval(k: int, n: int, confidence: float = 0.95) -> tuple[float, float] | None:
    """Wilson score interval for k successes in n requested samples; None if n == 0."""
    if n <= 0:
        return None
    ci = _st.binomtest(k, n).proportion_ci(confidence_level=confidence, method="wilson")
    return float(ci.low), float(ci.high)


def abs_quantile_unconditional(abs_values: Sequence[float | None], q: float) -> float | None:
    """Quantile q of |O| over ALL requested samples; an invalid (None) sample counts as +inf.

    Returns None ("undefined") when the quantile lands on an invalid sample.
    """
    n = len(abs_values)
    if n == 0:
        return None
    a = np.sort(np.array([np.inf if v is None else float(v) for v in abs_values]))
    h = (n - 1) * q  # same linear interpolation as np.quantile on the valid-only data
    lo, hi = math.floor(h), math.ceil(h)
    w = h - lo
    if math.isinf(a[hi]) and w > 0 or math.isinf(a[lo]):
        return None
    return float(a[lo] + (a[hi] - a[lo]) * w)


def describe(x: Sequence[float]) -> dict[str, float | None]:
    """n, mean, std (ddof=1), median, p95 of valid values; all None-valued stats if x is empty."""
    a = np.asarray(x, dtype=float)
    if a.size == 0:
        return dict.fromkeys(("mean", "std", "median", "p95"), None) | {"n": 0.0}
    return {
        "n": float(a.size),
        "mean": float(a.mean()),
        "std": float(a.std(ddof=1)) if a.size > 1 else None,
        "median": float(np.median(a)),
        "p95": float(np.quantile(a, 0.95)),
    }


@dataclass(frozen=True)
class PairedCI:
    estimate: float | None
    low: float | None
    high: float | None
    method: str  # "bca", "percentile (fallback: ...)" or "undefined (...)"
    n_pairs: int


def paired_bootstrap(
    a: Sequence[float] | np.ndarray,
    b: Sequence[float] | np.ndarray,
    statistic: Callable[[np.ndarray, np.ndarray], float],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    confidence: float = 0.95,
    seed: int = BOOTSTRAP_SEED,
) -> PairedCI:
    """CI of ``statistic(a, b)`` over paired complete samples (index-resampled together)."""
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    n = int(x.size)
    if n != y.size:
        raise ValueError("paired arrays must have equal length")
    if n < 2:
        return PairedCI(None, None, None, "undefined (fewer than 2 complete pairs)", n)
    with np.errstate(all="ignore"):
        est = float(statistic(x, y))
    if not math.isfinite(est):
        return PairedCI(None, None, None, "undefined (statistic not finite, degenerate data)", n)
    rng = np.random.default_rng(seed)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            res = _st.bootstrap(
                (x, y), lambda u, v: statistic(u, v), paired=True, vectorized=False,
                n_resamples=n_resamples, confidence_level=confidence, method="BCa", rng=rng,
            )  # fmt: skip
            lo, hi = float(res.confidence_interval.low), float(res.confidence_interval.high)
            if not (math.isfinite(lo) and math.isfinite(hi)) or caught:
                raise ValueError("BCa degenerate")
            return PairedCI(est, lo, hi, "bca", n)
        except Exception:
            pass
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_resamples, n))
    with np.errstate(all="ignore"):
        boots = np.array([statistic(x[i], y[i]) for i in idx])
    if not np.all(np.isfinite(boots)):
        return PairedCI(est, None, None, "undefined (non-finite bootstrap statistic)", n)
    alpha = (1.0 - confidence) / 2.0
    lo, hi = np.quantile(boots, [alpha, 1.0 - alpha])
    return PairedCI(est, float(lo), float(hi), "percentile (fallback: BCa degenerate)", n)
