"""Lookup of the DEVSIM M1 map dVth(dP) (G3 "Downstream use"; INTERIM, UNVALIDATED for walls).

Label carried by every table and result: ``F1-informed F0, DEVSIM-derived, unvalidated for walls``.
Fidelity F1-informed F0, fixture parameters (``is_fixture`` true, ``classification`` assumed). Not
experimental evidence.

The table is produced offline by ``tcad/devsim/m1_table.py`` (large-signal constant-psi_eff map
M1, ``docs/software/G3_SINGLE_FILM.md``) and read here in pure Python/NumPy, with no DEVSIM import.

Units and signs (SI): dP in C/m^2 (1 uC/cm^2 = 1e-2 C/m^2), dVth in V, signed (Vth_p < 0; a
positive dP lowers Vth_n, so dVth_n < 0). Geometry ids ``<n|p>_<top|bottom|both>``.

Interpolation: monotone cubic Hermite (PCHIP, Fritsch-Carlson slopes with the three-point
shape-preserving end rule) per geometry. It reproduces every stored grid point exactly and never
overshoots the data. Outside the stored grid range the lookup returns ``dVth_V = None`` with status
``out_of_range``; it never extrapolates. A stored null point (failed root find) makes any query
whose interpolation stencil touches it ``point_unavailable``; nothing is interpolated across a gap.

I/O: this module does no file I/O (layer rule); callers read the text and call :func:`parse_table`
(``vtrim.experiments.e07.load_m1_table``).

Integrity: the table carries ``content_sha256`` (canonical JSON of everything else) and the loader
also compares it with a pinned hash (:data:`M1_TABLE_SHA256`). Regenerating the table is a
deliberate act that must update the pin in the same change. A mismatch gives a load status
``hash_mismatch`` and no table object; callers must refuse, never fall through to a default.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

LABEL = "F1-informed F0, DEVSIM-derived, unvalidated for walls"
INTERPOLATION = "pchip"
SCHEMA_VERSION = "1.0.0"
DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "mappings" / "m1_dvth_table.json"
# Pinned sha256 of the committed table (``content_sha256``). Updated with the table.
M1_TABLE_SHA256 = "d5678164e0ef386f8dc84e1f167e14cc0294bb3b4b3853d1d4a9bb6365d6f2b8"
REQUIRED_PROVENANCE = (
    "git_commit",
    "g3_config_sha256",
    "route_p_config_sha256",
    "mosfet_zy_config_sha256",
    "devsim_version",
    "mesh_scale",
)


class LoadStatus(StrEnum):
    OK = "ok"
    MISSING = "missing"
    INVALID = "invalid"
    HASH_MISMATCH = "hash_mismatch"


class LookupStatus(StrEnum):
    OK = "ok"
    OUT_OF_RANGE = "out_of_range"
    UNKNOWN_GEOMETRY = "unknown_geometry"
    POINT_UNAVAILABLE = "point_unavailable"
    INVALID_INPUT = "invalid_input"


@dataclass(frozen=True)
class M1Lookup:
    """Result of a lookup; ``dVth_V`` is None unless ``status`` is OK (never zero)."""

    status: LookupStatus
    dVth_V: float | None
    detail: str = ""


@dataclass(frozen=True)
class M1Load:
    """Result of :func:`parse_table`; ``table`` is None unless ``status`` is OK."""

    status: LoadStatus
    detail: str
    table: M1Table | None = None


def geometry_id(polarity: str, side: str) -> str:
    """``polarity`` in {n, p}, ``side`` in {top, bottom, both}."""
    return f"{polarity}_{side}"


def canonical_sha256(obj: Any) -> str:
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(s.encode()).hexdigest()


def _slopes(x: Sequence[float], y: Sequence[float]) -> list[float]:
    """PCHIP node slopes (Fritsch-Carlson interior, shape-preserving three-point ends)."""
    n = len(x)
    h = [x[i + 1] - x[i] for i in range(n - 1)]
    d = [(y[i + 1] - y[i]) / h[i] for i in range(n - 1)]
    if n == 2:
        return [d[0], d[0]]
    m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0.0:
            w1, w2 = 2.0 * h[i] + h[i - 1], h[i] + 2.0 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0] = _end_slope(h[0], h[1], d[0], d[1])
    m[-1] = _end_slope(h[-1], h[-2], d[-1], d[-2])
    return m


def _end_slope(h0: float, h1: float, d0: float, d1: float) -> float:
    s = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
    if s * d0 <= 0.0:
        return 0.0
    if d0 * d1 <= 0.0 and abs(s) > 3.0 * abs(d0):
        return 3.0 * d0
    return s


def _hermite(x0: float, x1: float, y0: float, y1: float, m0: float, m1: float, x: float) -> float:
    h = x1 - x0
    t = (x - x0) / h
    t2, t3 = t * t, t * t * t
    return (
        (2 * t3 - 3 * t2 + 1) * y0
        + (t3 - 2 * t2 + t) * h * m0
        + (-2 * t3 + 3 * t2) * y1
        + (t3 - t2) * h * m1
    )


@dataclass(frozen=True)
class _Geometry:
    x: tuple[float, ...]
    y: tuple[float | None, ...]


class M1Table:
    """Loaded M1 table. Construct through :func:`parse_table`."""

    def __init__(self, data: Mapping[str, Any]) -> None:
        self.data = data
        self._geoms: dict[str, _Geometry] = {}
        for gid, g in data["geometries"].items():
            if "dP_C_per_m2" in g:
                self._geoms[gid] = _Geometry(tuple(g["dP_C_per_m2"]), tuple(g["dVth_V"]))

    @property
    def label(self) -> str:
        return str(self.data["label"])

    @property
    def content_sha256(self) -> str:
        return str(self.data["content_sha256"])

    @property
    def geometries(self) -> tuple[str, ...]:
        return tuple(self._geoms)

    def n_points(self) -> int:
        return sum(len(g.x) for g in self._geoms.values())

    def grid_range_C_per_m2(self, geometry: str) -> tuple[float, float] | None:
        g = self._geoms.get(geometry)
        return None if g is None else (g.x[0], g.x[-1])

    def grid_point(self, geometry: str, i: int) -> tuple[float, float | None]:
        g = self._geoms[geometry]
        return g.x[i], g.y[i]

    def lookup(self, geometry: str, dP_C_per_m2: float) -> M1Lookup:
        """dVth (V, signed) for a polarization change dP (C/m^2); null outside the grid."""
        g = self._geoms.get(geometry)
        if g is None:
            return M1Lookup(LookupStatus.UNKNOWN_GEOMETRY, None, geometry)
        if not isinstance(dP_C_per_m2, (int, float)) or not math.isfinite(dP_C_per_m2):
            return M1Lookup(LookupStatus.INVALID_INPUT, None, "dP must be a finite number")
        x, y = g.x, g.y
        tol = 1e-9 * (x[1] - x[0])
        if dP_C_per_m2 < x[0] - tol or dP_C_per_m2 > x[-1] + tol:
            lo, hi = x[0], x[-1]
            return M1Lookup(
                LookupStatus.OUT_OF_RANGE,
                None,
                f"dP {dP_C_per_m2:g} outside [{lo:g}, {hi:g}] C/m^2",
            )
        j = bisect.bisect_left(x, dP_C_per_m2 - tol)  # first node >= dP (within tol)
        if j < len(x) and abs(x[j] - dP_C_per_m2) <= tol:
            v = y[j]
            if v is None:
                return M1Lookup(LookupStatus.POINT_UNAVAILABLE, None, f"grid point {j} is null")
            return M1Lookup(LookupStatus.OK, float(v))
        i = max(j - 1, 0)  # segment [x[i], x[i+1]] contains dP
        lo_n, hi_n = max(i - 1, 0), min(i + 2, len(x) - 1)
        stencil = y[lo_n : hi_n + 1]
        if any(v is None for v in stencil):
            return M1Lookup(LookupStatus.POINT_UNAVAILABLE, None, "null point in the stencil")
        xs, ys = x[lo_n : hi_n + 1], [float(v) for v in stencil if v is not None]
        m = _slopes(xs, ys)
        k = i - lo_n
        val = _hermite(xs[k], xs[k + 1], ys[k], ys[k + 1], m[k], m[k + 1], dP_C_per_m2)
        return M1Lookup(LookupStatus.OK, float(val))


def verify_body(data: Mapping[str, Any]) -> str | None:
    """None if the table is well-formed, else the reason. Does not check the pinned hash."""
    for k in ("schema_version", "label", "is_fixture", "classification", "provenance",
              "geometries", "content_sha256", "units"):  # fmt: skip
        if k not in data:
            return f"missing field {k}"
    if data["label"] != LABEL:
        return "label mismatch"
    if data["is_fixture"] is not True or data["classification"] != "assumed":
        return "fixture/assumed marks missing"
    prov = data["provenance"]
    miss = [k for k in REQUIRED_PROVENANCE if prov.get(k) in (None, "")]
    if miss:
        return f"provenance fields missing: {miss}"
    body = {k: v for k, v in data.items() if k != "content_sha256"}
    if canonical_sha256(body) != data["content_sha256"]:
        return "content_sha256 does not match the table body"
    for gid, g in data["geometries"].items():
        if "dP_C_per_m2" not in g:
            continue
        x = g["dP_C_per_m2"]
        if (
            len(x) < 3
            or len(x) != len(g["dVth_V"])
            or any(b <= a for a, b in zip(x, x[1:], strict=False))
        ):
            return f"geometry {gid}: grid not strictly increasing or length mismatch"
    return None


def parse_table(text: str, expected_sha256: str | None = None) -> M1Load:
    """Parse and check table JSON text (file I/O lives in the caller). Any problem is a status."""
    pin = M1_TABLE_SHA256 if expected_sha256 is None else expected_sha256
    try:
        data = json.loads(text)
    except ValueError as exc:
        return M1Load(LoadStatus.INVALID, f"{type(exc).__name__}: {exc}")
    if not isinstance(data, dict):
        return M1Load(LoadStatus.INVALID, "top level is not an object")
    try:
        why = verify_body(data)
    except (TypeError, AttributeError, ValueError) as exc:
        why = f"{type(exc).__name__}: {exc}"
    if why is not None:
        return M1Load(LoadStatus.INVALID, why)
    if data["content_sha256"] != pin:
        return M1Load(
            LoadStatus.HASH_MISMATCH,
            f"table sha256 {str(data['content_sha256'])[:12]} != pinned {str(pin)[:12]}",
        )
    return M1Load(LoadStatus.OK, "ok", M1Table(data))
