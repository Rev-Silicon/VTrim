"""Post-hoc wall diagnostics (tcad/devsim/wall3d_diag.py): mechanics only, no results asserted."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("wall3d_diag_t", DEV / "wall3d_diag.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_graded_lines_hit_ends_and_refine_at_fine_end() -> None:
    diag = _load()
    x = diag.graded_lines(0.0, 10.0, 0.3, 2.0, 0.4, fine_a=True)
    assert x[0] == 0.0 and x[-1] == pytest.approx(10.0) and np.all(np.diff(x) > 0)
    d = np.diff(x)
    assert d[0] == pytest.approx(0.3, rel=0.5) and d.max() <= 2.0 + 1e-9 and d[0] < d[-1]


def test_extended_writer_passes_metal_neighbour_to_contact_rule(tmp_path: Path) -> None:
    diag = _load()
    km = diag._ext_writer()
    seen: list[str | None] = []

    def material(cx: float, cy: float, cz: float) -> str | None:
        return "sio2" if cx < 1 else "@gate" if cx < 2 else None

    def contact(mat: str, axis: int, side: int, plane: float, nb: str | None) -> str | None:
        seen.append(nb)
        return "gate_sio2" if nb == "@gate" else None

    stats = km.write_kuhn_mesh(tmp_path / "m.msh", [0, 1, 2], [0, 1], [0, 1], material, contact)
    assert "@gate" in seen and stats["contacts"] == ["gate_sio2"] and stats["nodes"] == 8


def test_label_states_post_hoc() -> None:
    diag = _load()
    assert "does not change the pre-registered verdict" in diag.LABEL


def test_dual_weight_area_mean_equals_analytic_mean_on_toy_plane() -> None:
    diag = _load()
    xs = [0.0, 0.5, 1.5, 2.0, 4.0]  # non-uniform grid, length 4
    ys = [0.0, 1.0, 1.25, 3.0]  # length 3
    wx, wy = diag._dual(xs), diag._dual(ys)
    assert sum(wx.values()) == pytest.approx(4.0) and sum(wy.values()) == pytest.approx(3.0)
    pts = [(x, y) for x in xs for y in ys]
    w = [wx[round(x, 12)] * wy[round(y, 12)] for x, y in pts]
    assert sum(w) == pytest.approx(12.0)
    psi = [2.0 + 3.0 * x - 1.5 * y for x, y in pts]  # linear field: trapezoid dual weights exact
    mean = sum(wi * p for wi, p in zip(w, psi, strict=True)) / sum(w)
    assert mean == pytest.approx(2.0 + 3.0 * 2.0 - 1.5 * 1.5)  # analytic mean at the centroid
