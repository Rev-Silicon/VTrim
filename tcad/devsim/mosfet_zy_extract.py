"""Threshold extraction from a swept Id-Vg curve with explicit gaps (pure Python/numpy, no DEVSIM).

Mirrors ADR 0005 sections 2 and 3 (IVCurve I1, ThresholdExtraction X1, X1a, X2, X3) using plain
dicts and arrays. Not a contract implementation: nothing here imports or changes
src/vtrim/core/interfaces.py.

Conventions
  - `vg_V` is the full requested sweep grid (strictly monotone); `id_A_per_m` is a numpy masked
    array (mask True at gap points); the data under a mask is never read.
  - Polarity +1 (n): Id > 0 expected, Vth signed > 0. Polarity -1 (p): Id < 0 expected, signed
    Vgs < 0, extraction on |Id|, Vth signed < 0 (X3).
  - Constant current: Vth is the Vg where |Id| crosses I0 = I0_per_W_over_L * W_eff / L_g, by
    log-linear interpolation of |Id| between the two adjacent valid bracketing samples.
  - Status (ADR 0005 X1a): OK, NO_BRACKET (criterion never crossed on valid points),
    BRACKET_BLOCKED_BY_GAP (the only crossing is across a gap), AMBIGUOUS (crossed more than
    once, or a gap lies between valid points on opposite sides of the criterion in addition to a
    clean crossing), FAILED (no usable points, non-positive current at a bracket, wrong sign).
  - Max-gm extrapolation (linear region): local least-squares slope over `window` adjacent valid
    points, gm = max slope, Vth = Vg* - Id*/gm - Vds/2 (the Vds/2 term converts the linear-region
    intercept to a threshold; Taur and Ning sec. 3.2 / Schroder, Semiconductor Material and Device
    Characterization, ch. 4). The residual is the RMS of (Id - fit)/max|Id| over the window.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import numpy as np

STATUSES = ("OK", "NO_BRACKET", "BRACKET_BLOCKED_BY_GAP", "AMBIGUOUS", "FAILED")


def config_hash(config: dict[str, Any]) -> str:
    """sha256 of the canonical JSON of the frozen tolerance/normalisation config (ADR 0005 X6)."""
    blob = json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def criterion_current_A(i0_per_w_over_l_A: float, w_eff_m: float, l_g_m: float) -> float:
    if min(i0_per_w_over_l_A, w_eff_m, l_g_m) <= 0:
        raise ValueError("unresolved normalisation")
    return i0_per_w_over_l_A * w_eff_m / l_g_m


def _result(method: str, status: str, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "method": method,
        "status": status,
        "Vth_V": None,
        "criterion_current_A": None,
        "normalization": None,
        "bracket_V": None,
        "fit_window_V": None,
        "residual": None,
        "n_gap_points": 0,
    }
    out.update(kw)
    if status != "OK":
        out["Vth_V"] = None  # X1: Vth is None exactly when status is not OK
    return out


def _valid_arrays(vg: Any, i_per_m: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    vg = np.asarray(vg, dtype=float)
    cur = np.ma.asarray(i_per_m, dtype=float)
    mask = np.ma.getmaskarray(cur).copy()
    if vg.shape != cur.shape or vg.ndim != 1:
        raise ValueError("vg and current must be 1D arrays of equal length")
    d = np.diff(vg)
    if not (np.all(d > 0) or np.all(d < 0)):
        raise ValueError("sweep must be strictly monotone")
    data = np.where(mask, 0.0, cur.filled(0.0))  # placeholder, never read where mask is True
    return vg, data, ~mask


def extract_vth_constant_current(
    vg_V: Any,
    id_A_per_m: Any,
    *,
    polarity: int,
    i0_per_w_over_l_A: float,
    w_eff_m: float,
    l_g_m: float,
    cfg_hash: str = "",
) -> dict[str, Any]:
    """Constant-current threshold with the ADR 0005 gap rules. Returns a ThresholdExtraction dict."""
    method = "constant_current"
    crit_per_m = criterion_current_A(i0_per_w_over_l_A, w_eff_m, l_g_m) / w_eff_m
    norm = {
        "I0_per_W_over_L_A": i0_per_w_over_l_A,
        "W_eff_m": w_eff_m,
        "L_g_m": l_g_m,
        "config_hash": cfg_hash,
    }
    base = {
        "criterion_current_A": criterion_current_A(i0_per_w_over_l_A, w_eff_m, l_g_m),
        "normalization": norm,
    }
    vg, cur, valid = _valid_arrays(vg_V, id_A_per_m)
    n_gap = int((~valid).sum())
    base["n_gap_points"] = n_gap
    if valid.sum() < 2:
        return _result(method, "FAILED", reason="fewer than two valid points", **base)
    a = np.abs(cur)
    # wrong current sign on any valid point carrying a measurable current
    sgn = float(polarity)
    if np.any(valid & (cur * sgn < 0) & (a > 1e-3 * crit_per_m)):
        return _result(method, "FAILED", reason="wrong current sign for polarity", **base)
    if np.any(valid & (a <= 0)):
        return _result(method, "FAILED", reason="non-positive |Id| at a valid point", **base)
    above = a >= crit_per_m  # meaningful on valid points only
    idx = np.flatnonzero(valid)
    clean: list[tuple[int, int]] = []
    gapped: list[tuple[int, int]] = []
    for k0, k1 in zip(idx[:-1], idx[1:], strict=True):
        if above[k0] == above[k1]:
            continue
        (clean if k1 == k0 + 1 else gapped).append((int(k0), int(k1)))
    if not clean and not gapped:
        return _result(method, "NO_BRACKET", **base)
    if not clean:
        return _result(method, "BRACKET_BLOCKED_BY_GAP", **base)
    if len(clean) > 1 or gapped:
        return _result(method, "AMBIGUOUS", **base)
    k0, k1 = clean[0]
    la, lb, lc = math.log(a[k0]), math.log(a[k1]), math.log(crit_per_m)
    vth = float(vg[k0] + (vg[k1] - vg[k0]) * (lc - la) / (lb - la))
    return _result(
        method,
        "OK",
        Vth_V=vth,
        bracket_V=(float(vg[k0]), float(vg[k1])),
        **base,
    )


def extract_vth_max_gm(
    vg_V: Any,
    id_A_per_m: Any,
    *,
    polarity: int,
    vds_V: float,
    window: int = 5,
) -> dict[str, Any]:
    """Max-gm linear extrapolation (see module doc). Statuses as above; window must be all-valid."""
    method = "max_gm_linear_extrapolation"
    vg, cur, valid = _valid_arrays(vg_V, id_A_per_m)
    n_gap = int((~valid).sum())
    sgn = float(polarity)
    n = len(vg)
    if window < 3 or window > n:
        raise ValueError("bad fit window")
    best: tuple[float, int] | None = None
    adj_gap = False
    for k in range(0, n - window + 1):
        sl = slice(k, k + window)
        if not valid[sl].all():
            continue
        # |Id| slope against sgn * Vg so the n and p cases share the algorithm
        x = sgn * vg[sl]
        y = np.abs(cur[sl])
        slope = float(np.polyfit(x, y, 1)[0])
        if best is None or slope > best[0]:
            best = (slope, k)
    base = {"n_gap_points": n_gap}
    if best is None:
        return _result(method, "FAILED", reason="no all-valid fit window", **base)
    slope, k = best
    n_win = n - window + 1
    if k == 0 or k == n_win - 1:
        return _result(method, "AMBIGUOUS", reason="max gm at the sweep edge", **base)
    # a gap touching the neighbouring windows could hide a larger slope
    lo, hi = max(0, k - 1), min(n, k + window + 1)
    adj_gap = bool((~valid[lo:hi]).any())
    if adj_gap:
        return _result(method, "AMBIGUOUS", reason="gap adjacent to the max-gm window", **base)
    sl = slice(k, k + window)
    x = sgn * vg[sl]
    y = np.abs(cur[sl])
    coef = np.polyfit(x, y, 1)
    resid = float(np.sqrt(np.mean((y - np.polyval(coef, x)) ** 2)) / np.max(y))
    # intercept of the tangent with |Id| = 0, in the polarity-signed gate axis
    vth_signed_axis = -coef[1] / coef[0] - abs(vds_V) / 2.0
    vth = float(sgn * vth_signed_axis)
    return _result(
        method,
        "OK",
        Vth_V=vth,
        fit_window_V=(float(vg[k]), float(vg[k + window - 1])),
        residual=resid,
        gm_max_A_per_m_per_V=float(slope),
        **base,
    )


def subthreshold_swing_mV_per_dec(
    vg_V: Any,
    id_A_per_m: Any,
    *,
    crit_per_m: float,
    decades_below: tuple[float, float],
) -> dict[str, Any]:
    """Fit log10|Id| vs Vg over valid points with |Id| in [crit*10^-d_hi, crit*10^-d_lo].

    `decades_below = (d_hi, d_lo)` with d_hi > d_lo. Returns SS in mV/dec and the fit RMS (decades);
    status FAILED with None when fewer than 3 valid points fall in the window. A window containing a
    gap is rejected (status BRACKET_BLOCKED_BY_GAP).
    """
    vg, cur, valid = _valid_arrays(vg_V, id_A_per_m)
    a = np.abs(cur)
    d_hi, d_lo = decades_below
    lo, hi = crit_per_m * 10.0**-d_hi, crit_per_m * 10.0**-d_lo
    sel = valid & (a >= lo) & (a <= hi)
    if sel.sum() < 3:
        return {"status": "FAILED", "SS_mV_per_dec": None, "reason": "fewer than 3 window points"}
    pos = np.flatnonzero(sel)
    if pos[-1] - pos[0] + 1 != len(pos) or not valid[pos[0] : pos[-1] + 1].all():
        return {"status": "BRACKET_BLOCKED_BY_GAP", "SS_mV_per_dec": None}
    x, y = vg[pos], np.log10(a[pos])
    slope, icpt = np.polyfit(x, y, 1)
    rms = float(np.sqrt(np.mean((y - (slope * x + icpt)) ** 2)))
    return {
        "status": "OK",
        "SS_mV_per_dec": float(1.0e3 / abs(slope)),
        "fit_rms_decades": rms,
        "n_points": int(len(pos)),
        "window_V": (float(x.min()), float(x.max())),
    }
