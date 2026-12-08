"""Sweep inputs for ``vtrim run``: ``--set key=value`` and ``--sweep key=start:stop:n``.

Design: a sweep is a grid of independent runs, one run (one run directory, one manifest) per grid
point; each run keeps its own ``--samples`` Monte Carlo jobs. Every override reaches the target
through ``JobSpec.inputs`` and is recorded in ``config.json`` under ``experiment_config``.
Seeds are paired across grid points by design: sample ``i`` of every point uses
``sample_seed(master, i)``, so differences between points come from the swept parameter, not
fresh random draws.
Keys must be declared in ``ExperimentSpec.sweepable`` (key -> SI unit); unknown keys raise.
Values are finite floats in SI units (relative permittivities and fractions are dimensionless).
A key whose unit is ``enum:a|b|c`` is categorical: ``--set`` takes one of the listed strings and
``--sweep`` is rejected for it.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from typing import Any

MAX_GRID_POINTS = 500


class SweepError(ValueError):
    """Bad ``--set`` / ``--sweep`` input; reported as a usage error before anything runs."""


def _split(item: str, flag: str) -> tuple[str, str]:
    key, sep, rhs = item.partition("=")
    key, rhs = key.strip(), rhs.strip()
    if not sep or not key or not rhs:
        raise SweepError(f"{flag} expects key=value, got {item!r}")
    return key, rhs


def _finite(text: str, what: str) -> float:
    try:
        x = float(text)
    except ValueError:
        raise SweepError(f"{what}: {text!r} is not a number") from None
    if not math.isfinite(x):
        raise SweepError(f"{what}: {text!r} is not finite")
    return x


def enum_choices(unit: str) -> tuple[str, ...] | None:
    """Allowed strings of a categorical key (unit ``enum:a|b``), else None."""
    return tuple(unit[5:].split("|")) if unit.startswith("enum:") else None


def _check_key(key: str, sweepable: Mapping[str, str], experiment_id: str) -> None:
    if key not in sweepable:
        known = ", ".join(f"{k} [{u}]" for k, u in sweepable.items()) or "none declared"
        raise SweepError(f"{experiment_id}: unknown sweep key {key!r}; sweepable: {known}")


def parse_axes(
    sets: Sequence[str],
    sweeps: Sequence[str],
    sweepable: Mapping[str, str],
    experiment_id: str,
) -> dict[str, list[float | str]]:
    """Axis values per key (a ``--set`` is a one-point axis); a key may appear only once."""
    axes: dict[str, list[float | str]] = {}
    for item in sets:
        key, rhs = _split(item, "--set")
        _check_key(key, sweepable, experiment_id)
        if key in axes:
            raise SweepError(f"key {key!r} given more than once")
        choices = enum_choices(sweepable[key])
        if choices is not None:
            if rhs not in choices:
                raise SweepError(f"--set {key}: {rhs!r} is not one of {', '.join(choices)}")
            axes[key] = [rhs]
        else:
            axes[key] = [_finite(rhs, f"--set {key}")]
    for item in sweeps:
        key, rhs = _split(item, "--sweep")
        _check_key(key, sweepable, experiment_id)
        if key in axes:
            raise SweepError(f"key {key!r} given more than once")
        if enum_choices(sweepable[key]) is not None:
            raise SweepError(f"--sweep {key}: categorical key, use --set {key}=<value>")
        parts = rhs.split(":")
        if len(parts) != 3:
            raise SweepError(f"--sweep {key} expects start:stop:n, got {rhs!r}")
        start, stop = _finite(parts[0], f"--sweep {key} start"), _finite(parts[1], "stop")
        try:
            n = int(parts[2])
        except ValueError:
            raise SweepError(f"--sweep {key}: n={parts[2]!r} is not an integer") from None
        if n < 1:
            raise SweepError(f"--sweep {key}: n must be >= 1")
        if n > 1 and start == stop:
            raise SweepError(f"--sweep {key}: start == stop with n > 1")
        axes[key] = [start] if n == 1 else [start + (stop - start) * i / (n - 1) for i in range(n)]
    total = math.prod(len(v) for v in axes.values()) if axes else 1
    if total > MAX_GRID_POINTS:
        raise SweepError(f"grid has {total} points; the limit is {MAX_GRID_POINTS}")
    return axes


def grid(axes: Mapping[str, Sequence[float | str]]) -> list[dict[str, float | str]]:
    """Cartesian product in key order; no axes gives one empty point (a plain run)."""
    keys = list(axes)
    return [dict(zip(keys, vals, strict=True)) for vals in itertools.product(*axes.values())]


def resolve_inputs(
    inputs: Mapping[str, Any],
    defaults: Mapping[str, float],
    *,
    positive: Sequence[str] = (),
    bounds: Mapping[str, tuple[float, float]] | None = None,
) -> dict[str, float]:
    """Target-side check: unknown keys raise; values are finite and >= 0.

    ``positive`` keys must be > 0; ``bounds`` gives inclusive (lo, hi) physical ranges.
    """
    unknown = sorted(set(inputs) - set(defaults))
    if unknown:
        raise ValueError(f"unknown input keys {unknown}; allowed {sorted(defaults)}")
    out = dict(defaults)
    for k, v in inputs.items():
        if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
            raise ValueError(f"input {k!r} must be a finite number, got {v!r}")
        out[k] = float(v)
    for k, v in out.items():
        if v < 0 or (k in positive and v == 0):
            raise ValueError(f"input {k!r} must be {'> 0' if k in positive else '>= 0'}, got {v}")
    for k, (lo, hi) in (bounds or {}).items():
        if not lo <= out[k] <= hi:
            raise ValueError(f"input {k!r} must be in [{lo}, {hi}], got {out[k]}")
    return out
