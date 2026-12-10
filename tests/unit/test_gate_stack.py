"""Two-layer gate stack (A-064): config EOT, geometry areas, mesh-resolved EOT, K convergence.

Fixture inputs (is_fixture: true); F1 electrostatics only.
"""

from __future__ import annotations

import numpy as np
import pytest

from vtrim.core.config import REPO_ROOT
from vtrim.device.geometry import CrossSectionDimensions, TrimWall
from vtrim.device.mesh import build_cfet_mesh
from vtrim.execution.loading import load_yaml
from vtrim.experiments import _electrostatics as es
from vtrim.experiments.gate_stack import gate_stack

EPS0 = es.EPS0


@pytest.mark.parametrize("device", ["B0", "B1", "B2", "V1", "V2"])
def test_stack_matches_config(device: str) -> None:
    doc = load_yaml(REPO_ROOT / "configs" / "devices" / f"{device}.yaml")
    par = {p["parameter_id"]: p["value"] for p in doc["parameters"]}
    s = gate_stack(device)
    assert s.eot_m == pytest.approx(par[f"{device.lower()}.logic_dielectric_eot"], rel=1e-9)
    assert s.physical_thickness_m == pytest.approx(
        par[f"{device.lower()}.logic_dielectric_physical_thickness"], rel=1e-12
    )
    assert s.il_thickness_m == pytest.approx(0.35e-9)  # assumed interlayer (A-064)


def _column_eot(single_layer: bool, sub: int) -> float:
    """EOT of the mesh dielectric under the bottom gate, summed cell by cell (eps ref 3.9)."""
    mesh, eps = es.build_mesh(sub, single_layer=single_layer)
    y = mesh.y_edges_m
    x = mesh.x_edges_m
    ids = mesh.geometry.region_ids.reshape(y.size - 1, x.size - 1)
    names = np.vectorize(lambda r: mesh.region_names[int(r)])(ids)
    col = int(np.searchsorted(x, 0.5 * es.DIMS.width_m))  # mid-channel column
    col = min(col, x.size - 2)
    cells = [
        i
        for i in range(y.size - 1)
        if str(names[i, col]) in ("oxide_bottom_p", "oxide_il_bottom_p")
    ]
    assert cells
    dy = np.diff(y)[cells]
    return float(np.sum(dy * 3.9 * EPS0 / eps[cells, col]))


@pytest.mark.parametrize("sub", [2, 4])
def test_mesh_eot_equals_config_and_old_single_layer_differs(sub: int) -> None:
    assert _column_eot(False, sub) == pytest.approx(es.STACK.config_eot_m, rel=1e-9)
    # before A-064: all 2.337 nm at eps 25 -> EOT 0.365 nm (about 55% below the config)
    assert _column_eot(True, sub) == pytest.approx(2.337179487179487e-9 * 3.9 / 25.0, rel=1e-9)


@pytest.mark.parametrize("device_id", ["B0", "B1", "V1"])
def test_layer_areas_sum_to_single_layer_oxide(device_id: str) -> None:
    s = 1e-9
    wall = None if device_id == "B0" else TrimWall(1 * s, 2 * s)
    base = CrossSectionDimensions(8 * s, 2 * s, 1 * s, 1 * s, 3 * s, 2 * s)
    two = CrossSectionDimensions(8 * s, 2 * s, 1 * s, 1 * s, 3 * s, 2 * s, 0.3 * s)

    def areas(dims: CrossSectionDimensions) -> dict[str, float]:
        m = build_cfet_mesh(device_id, dims, upper_tier="n", wall=wall, subdivisions=3)
        a = np.outer(np.diff(m.y_edges_m), np.diff(m.x_edges_m)).ravel()
        out: dict[str, float] = {}
        for r, mat in m.geometry.materials.items():
            out[mat] = out.get(mat, 0.0) + float(a[m.geometry.region_ids == r].sum())
        return out

    one_a, two_a = areas(base), areas(two)
    il_area = two_a["sio2"] - one_a["sio2"]
    assert il_area > 0
    assert two_a["hfo2"] + il_area == pytest.approx(one_a["hfo2"], rel=1e-12)
    for mat in ("si", "hzo"):
        assert two_a.get(mat, 0.0) == pytest.approx(one_a.get(mat, 0.0), rel=1e-12)


def test_interlayer_validation() -> None:
    with pytest.raises(ValueError, match="gate_interlayer_m"):
        CrossSectionDimensions(1e-8, 2e-9, 1e-9, 1e-9, 3e-9, 2e-9, 1e-9)


def test_k_and_alpha_converged_with_interlayer() -> None:
    """Mesh study with the IL resolved: Roache GCI of K_nn and alpha_g below the limit."""
    from vtrim.electrostatics.coupling import grid_convergence

    lv = es.coupling_levels().levels
    for get in (
        lambda r: r.K_psi_V_m2_per_C[0, 0],
        lambda r: r.alpha_g[0],
    ):
        g = grid_convergence(*(float(get(r)) for r in lv), es.REFINEMENT_RATIO)
        assert g.monotone
        assert g.gci_fine <= es.GCI_LIMIT
