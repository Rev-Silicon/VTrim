"""ElectrostaticsBackend adapter and mesh-study K assembly (ADR 0003 A3, A18; ELECTROSTATICS.md R6).

FIXTURE ONLY: synthetic permittivities/dimensions; gci values are method diagnostics.
"""

from __future__ import annotations

import json
from dataclasses import replace
from functools import cache
from pathlib import Path

import numpy as np
import pytest

from vtrim.core.interfaces import (
    Bias,
    ElectrostaticsBackend,
    FieldResult,
    Geometry,
    ModelLevel,
    PolarizationState,
    SimStatus,
)
from vtrim.device.geometry import CrossSectionDimensions, TrimWall
from vtrim.device.mesh import RectilinearMesh, build_cfet_mesh
from vtrim.electrostatics.backends import f1_fv
from vtrim.electrostatics.backends.f1_fv import F1FiniteVolumeBackend, _film_to_channel_normal
from vtrim.electrostatics.coupling import (
    SHARED_CONTROL,
    CouplingResult,
    extract_coupling,
    trim_to_channel_normal,
)
from vtrim.electrostatics.coupling_study import K_METRIC, assemble_validated_coupling
from vtrim.electrostatics.poisson import factor_dirichlet_grid, region_polarization

pytestmark = pytest.mark.physics

NM = 1e-9
EPS = {
    "si": 7e-11, "hfo2": 5e-11, "sio2": 2e-11, "hzo": 3e-11,
    "logic_metal": 1e-11, "trim_metal": 1e-11,
}  # fmt: skip
SNAP = Path(__file__).resolve().parents[1] / "snapshots" / "electrostatics"
ZERO_V = {"logic_gate": 0.0, "trim_n": 0.0, "trim_p": 0.0}
P0 = 0.2
TEST_LIMIT = 0.05  # test-only; production limits come from experiment config


def _mesh(sub: int) -> RectilinearMesh:
    dims = CrossSectionDimensions(8 * NM, 2 * NM, NM, NM, 3 * NM, 2 * NM)
    return build_cfet_mesh("V1", dims, upper_tier="n", wall=TrimWall(NM, 2 * NM), subdivisions=sub)


def _eps(mesh: RectilinearMesh) -> np.ndarray:
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    return np.vectorize(lambda r: EPS.get(mesh.geometry.materials[int(r)], 1e-11))(ids)


def _state(eid: str, P: float) -> PolarizationState:
    return PolarizationState(
        eid, "fixture", "0" * 64, np.array([1, -1], dtype=np.int8),
        np.array([0.5, 0.5]), P, 0.0, 0, {},
    )  # fmt: skip


@cache
def _level(sub: int, shared: bool = False) -> CouplingResult:
    kw = {"controls": SHARED_CONTROL} if shared else {}
    return extract_coupling(_mesh(sub), _eps(_mesh(sub)), subdivisions=sub, is_fixture=True, **kw)


def _fine_field(sub: int = 4) -> FieldResult:
    mesh = _mesh(sub)
    return F1FiniteVolumeBackend(EPS).solve(mesh.geometry, Bias(ZERO_V, 300.0), ())


def test_electrode_regions_filled_without_changing_mesh() -> None:
    g = _mesh(2).geometry
    names = _mesh(2).region_names
    assert set(g.electrode_regions) == {"trim_n", "trim_p"}
    for eid, regions in g.electrode_regions.items():
        assert [names[r] for r in regions] == [f"hzo_{eid[-1]}"]


def test_backend_satisfies_protocol() -> None:
    assert isinstance(F1FiniteVolumeBackend(EPS), ElectrostaticsBackend)


@pytest.mark.parametrize("sub", [1, 2])
@pytest.mark.parametrize("tier", ["n", "p"])
def test_adapter_is_poisson_reshaped_bitwise(sub: int, tier: str) -> None:
    mesh = _mesh(sub)
    ny, nx = mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1
    res = F1FiniteVolumeBackend(EPS).solve(
        mesh.geometry, Bias(ZERO_V, 300.0), (_state(f"trim_{tier}", P0),)
    )
    assert res.status is SimStatus.OK and res.model_level is ModelLevel.F1
    assert res.coupling_status is None and res.K_V_m2_per_C is None  # A18: never K
    assert res.phi_V.shape == ((ny + 1) * (nx + 1),) and res.E_V_per_m.shape == (ny * nx, 2)
    ids = mesh.geometry.region_ids.reshape(ny, nx)
    regions = {r: (-P0, 0.0) for r, n in mesh.region_names.items() if n == f"hzo_{tier}"}
    grid = factor_dirichlet_grid(
        mesh.x_edges_m, mesh.y_edges_m, _eps(mesh), mesh.geometry.terminals
    )
    ref = grid.solve(ZERO_V, polarization_C_per_m2=region_polarization(ids, regions))
    assert np.array_equal(res.phi_V.reshape(ny + 1, nx + 1), ref.phi_V)
    assert np.array_equal(res.E_V_per_m.reshape(ny, nx, 2), ref.E_V_per_m)
    assert dict(res.terminal_charge_C_per_m) == ref.terminal_charge_C_per_m
    snap = json.loads((SNAP / f"v1_sub{sub}_hzo_{tier}.json").read_text(encoding="utf-8"))
    assert np.array_equal(res.phi_V.reshape(ny + 1, nx + 1), np.array(snap["phi_V"]))
    assert dict(res.terminal_charge_C_per_m) == snap["terminal_charge_C_per_m"]


def test_duplicate_electrodes_rejected() -> None:
    mesh = _mesh(1)
    with pytest.raises(ValueError, match="unique"):
        F1FiniteVolumeBackend(EPS).solve(
            mesh.geometry, Bias(ZERO_V, 300.0), (_state("trim_n", P0), _state("trim_n", -P0))
        )


def test_solver_failure_gives_status_not_zeros(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> None:
        raise RuntimeError("Factor is exactly singular")

    monkeypatch.setattr(f1_fv, "factor_dirichlet_grid", boom)
    mesh = _mesh(1)
    res = F1FiniteVolumeBackend(EPS).solve(mesh.geometry, Bias(ZERO_V, 300.0), ())
    assert res.status is SimStatus.FAILED and res.coupling_status is None
    assert res.phi_V is None and res.E_V_per_m is None
    assert not res.terminal_charge_C_per_m and res.K_V_m2_per_C is None


def test_assemble_v1_levels_4_8_16_passes_test_limit() -> None:
    levels = [_level(s) for s in (4, 8, 16)]
    out = assemble_validated_coupling(_fine_field(16), levels, 2.0, TEST_LIMIT)
    conv = out.K_convergence
    print(f"[fixture] V1 K GCI (4,8,16): {conv}")
    assert conv is not None and conv.levels == 3 and conv.quantity == "K_psi_V_m2_per_C+alpha_g"
    assert conv.monotone and conv.asymptotic and conv.passed
    assert conv.gci_fine_max is not None and conv.gci_fine_max < TEST_LIMIT
    assert out.coupling_status is SimStatus.OK and out.status is SimStatus.OK
    assert out.K_rows == ("n", "p") and out.K_columns == ("trim_n", "trim_p")
    assert out.K_metric == K_METRIC and out.K_quantity == "channel_potential"
    assert out.K_rank == 2 and out.alpha_g is not None
    assert np.array_equal(out.K_V_m2_per_C, levels[-1].K_psi_V_m2_per_C)


def test_assemble_v1_levels_1_2_4_not_monotone_on_fixture() -> None:
    """Observed: the diagonal entries are non-monotone over subdivisions 1, 2, 4."""
    levels = [_level(s) for s in (1, 2, 4)]
    out = assemble_validated_coupling(_fine_field(4), levels, 2.0, TEST_LIMIT)
    assert out.coupling_status is SimStatus.NONCONVERGED and out.K_V_m2_per_C is None
    assert out.K_convergence is not None and not out.K_convergence.monotone


def test_assemble_nonconverged_carries_evidence_and_no_K() -> None:
    levels = [_level(s) for s in (1, 2, 4)]
    out = assemble_validated_coupling(_fine_field(4), levels, 2.0, 1e-30)
    assert out.coupling_status is SimStatus.NONCONVERGED and out.K_V_m2_per_C is None
    assert out.K_rows == () and out.K_rank is None and out.alpha_g is None
    assert out.K_convergence is not None and not out.K_convergence.passed
    assert out.K_convergence.limit == 1e-30


def test_assemble_non_monotone_is_nonconverged() -> None:
    a, b, c = (_level(s) for s in (1, 2, 4))
    b2 = replace(b, K_psi_V_m2_per_C=2 * c.K_psi_V_m2_per_C - a.K_psi_V_m2_per_C + 1e-3)
    out = assemble_validated_coupling(_fine_field(4), [a, b2, c], 2.0, 1e9)
    assert out.coupling_status is SimStatus.NONCONVERGED and out.K_V_m2_per_C is None
    assert out.K_convergence is not None and out.K_convergence.gci_fine_max is None


def test_assemble_exactly_converged_synthetic_passes() -> None:
    f = _level(4)
    out = assemble_validated_coupling(
        _fine_field(4), [replace(f, subdivisions=s) for s in (1, 2, 4)], 2.0, 1e-6
    )
    assert out.coupling_status is SimStatus.OK
    assert out.K_convergence is not None and out.K_convergence.gci_fine_max == 0.0


def test_assemble_v2_shared_rank1_cond_inf() -> None:
    levels = [_level(s, shared=True) for s in (4, 8, 16)]
    with pytest.raises(ValueError, match="shared"):
        assemble_validated_coupling(_fine_field(16), levels, 2.0, TEST_LIMIT)
    out = assemble_validated_coupling(
        _fine_field(16), levels, 2.0, TEST_LIMIT, column_map={"shared": "trim_shared"}
    )
    conv = out.K_convergence
    print(f"[fixture] V2 shared K GCI: {conv}")
    assert conv is not None and conv.passed and out.coupling_status is SimStatus.OK
    assert out.K_columns == ("trim_shared",) and out.K_V_m2_per_C is not None
    assert out.K_V_m2_per_C.shape == (2, 1)
    assert out.K_rank == 1 and out.K_condition_number == float("inf")
    assert out.K_singular_values is not None and out.K_singular_values[1] == 0.0


def test_assemble_needs_three_levels_and_failed_field() -> None:
    f = _level(2)
    with pytest.raises(ValueError, match="three"):
        assemble_validated_coupling(_fine_field(2), [f, f], 2.0, 0.1)
    bad = replace(
        _fine_field(4),
        status=SimStatus.FAILED,
        phi_V=None,
        E_V_per_m=None,
        terminal_charge_C_per_m={},
    )
    out = assemble_validated_coupling(bad, [_level(1), _level(2), _level(4)], 2.0, 1.0)
    assert out.coupling_status is SimStatus.FAILED and out.K_V_m2_per_C is None


def test_assemble_rejects_bad_subdivision_sequences() -> None:
    f1, f2, f4 = _level(1), _level(2), _level(4)
    with pytest.raises(ValueError, match="strictly increase"):
        assemble_validated_coupling(_fine_field(4), [f2, f1, f4], 2.0, 0.1)
    with pytest.raises(ValueError, match="strictly increase"):
        assemble_validated_coupling(_fine_field(4), [f2, f2, f4], 2.0, 0.1)
    with pytest.raises(ValueError, match="ratios"):
        assemble_validated_coupling(_fine_field(4), [f1, f2, f4], 3.0, 0.1)
    with pytest.raises(ValueError, match="ratios"):
        assemble_validated_coupling(_fine_field(8), [f1, f4, _level(8)], 2.0, 0.1)


def test_alpha_g_convergence_gates_the_decision() -> None:
    a, b, c = (_level(s) for s in (4, 8, 16))
    ok = assemble_validated_coupling(_fine_field(16), [a, b, c], 2.0, TEST_LIMIT)
    assert ok.coupling_status is SimStatus.OK
    # Non-monotone alpha_g with K untouched must block OK.
    bad = replace(b, alpha_g=c.alpha_g + (c.alpha_g - a.alpha_g) + 1e-3)
    out = assemble_validated_coupling(_fine_field(16), [a, bad, c], 2.0, 1e9)
    assert out.coupling_status is SimStatus.NONCONVERGED and out.K_V_m2_per_C is None


def test_zero_K_entry_gives_evidence_not_error() -> None:
    a, b, c = (_level(s) for s in (4, 8, 16))
    z = [replace(lv, K_psi_V_m2_per_C=np.zeros_like(lv.K_psi_V_m2_per_C)) for lv in (a, b, c)]
    out = assemble_validated_coupling(_fine_field(16), z, 2.0, TEST_LIMIT)
    assert out.K_convergence is not None and out.K_convergence.gci_fine_max is None
    assert out.coupling_status is SimStatus.NONCONVERGED


@pytest.mark.parametrize("sub", range(1, 9))
def test_adapter_normal_equals_trim_to_channel_normal(sub: int) -> None:
    mesh = _mesh(sub)
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    for tier in ("n", "p"):
        got = _film_to_channel_normal(
            mesh.geometry, mesh.geometry.electrode_regions[f"trim_{tier}"]
        )
        assert np.array_equal(got, trim_to_channel_normal(mesh, ids, tier))


def test_multi_segment_electrode_raises() -> None:
    g = _mesh(1).geometry
    with pytest.raises(ValueError, match="per-segment"):
        _film_to_channel_normal(g, (1, 2))


def test_layout_mismatch_returns_failed_none() -> None:
    g = _mesh(1).geometry
    flipped = Geometry(
        g.device_id, g.coords_m[::-1].copy(), g.cells, g.region_ids, g.materials, g.terminals
    )
    res = F1FiniteVolumeBackend(EPS).solve(flipped, Bias(ZERO_V, 300.0), ())
    assert res.status is SimStatus.FAILED and res.phi_V is None
