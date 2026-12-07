"""F1 K -> dVth mapping (interim, unvalidated). FIXTURE geometry; analytic cases from the note.

Tolerances, fixed BEFORE running:
  * note fixture numbers (quoted to 0.01 mV): atol 5e-6 V; the 11.4 mV F0 example (quoted to
    0.1 mV): atol 5e-5 V;
  * pure algebra / linearity / unit scaling: rtol 1e-12;
  * grid alpha_g by finite difference vs the one-solve extract_coupling value, and across steps
    1e-3 V vs 1e-1 V: rtol 1e-8 (linear problem, round-off only);
  * floating -> clamped as parasitic c_par -> large (1e6 x max C_ff): rtol 1e-4.
"""

from __future__ import annotations

import numpy as np
import pytest

from vtrim.core.interfaces import FloatArray
from vtrim.device.geometry import CrossSectionDimensions, Tier, TrimWall
from vtrim.device.mesh import RectilinearMesh, build_cfet_mesh
from vtrim.electrostatics.coupling import SHARED_CONTROL, extract_coupling
from vtrim.electrostatics.kvth_mapping import (
    MappingRunStatus,
    ReadCondition,
    eliminate_floating,
    flux_weighted_psi_eff,
    map_polarization_to_vth,
    series_floating_factor,
    threshold_map,
)

# Same synthetic V1 fixture as tests/physics/test_coupling.py (copied: tests is not a package).
_EPS_BY_MATERIAL = {"si": 7e-11, "hfo2": 5e-11, "sio2": 2e-11, "hzo": 3e-11}
_NM = 1e-9


def fixture_mesh(
    subdivisions: int, padding_nm: float = 2, isolation_nm: float = 3, upper_tier: Tier = "n"
) -> tuple[RectilinearMesh, FloatArray]:
    dims = CrossSectionDimensions(8 * _NM, 2 * _NM, _NM, _NM, isolation_nm * _NM, padding_nm * _NM)
    mesh = build_cfet_mesh(
        "V1", dims, upper_tier=upper_tier, wall=TrimWall(_NM, 2 * _NM), subdivisions=subdivisions
    )
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    eps = np.vectorize(lambda r: _EPS_BY_MATERIAL.get(mesh.geometry.materials[int(r)], 1e-11))(ids)
    return mesh, eps


pytestmark = pytest.mark.physics

ALPHA = np.array([0.70, 0.60])
K_NOTE = np.array([[0.40, 0.06], [0.08, 0.30]])


def test_note_f1_fixture_signs_and_values() -> None:
    dP = np.array([0.02, -0.01])
    K_vth = threshold_map(K_NOTE, ALPHA, alpha_min=1e-6)
    assert K_vth is not None
    np.testing.assert_allclose(K_NOTE @ dP, [7.4e-3, -1.4e-3], atol=5e-6)  # channel potential
    np.testing.assert_allclose(K_vth @ dP, [-10.57e-3, 2.33e-3], atol=5e-6)
    n_only = K_vth @ np.array([0.02, 0.0])
    np.testing.assert_allclose(n_only[1], -2.67e-3, atol=5e-6)


def test_rigid_positive_psi_lowers_vth_n_and_makes_vth_p_more_negative() -> None:
    # Rigid +psi: K = I (V m^2/C) with dP = +1 C/m^2 on both rows, alpha > 0 -> dVth < 0 for n, p.
    K_vth = threshold_map(np.eye(2), ALPHA, alpha_min=1e-6)
    assert K_vth is not None
    dvth = K_vth @ np.ones(2)
    assert np.all(dvth < 0)
    vth_p = -0.3  # signed
    assert vth_p + dvth[1] < vth_p and abs(vth_p + dvth[1]) > abs(vth_p)


def test_flux_weighted_note_f0_example_pm_11p4_mV() -> None:
    U_T = 0.025852  # kT/q at 300 K
    w = np.array([0.5, 0.5])
    before, after = np.array([0.015, -0.015]), np.array([0.027, -0.027])
    shifts = {}
    for name, s in (("n", 1), ("p", -1)):
        d = flux_weighted_psi_eff(after, w, s=s, thermal_voltage_V=U_T) - flux_weighted_psi_eff(
            before, w, s=s, thermal_voltage_V=U_T
        )
        shifts[name] = -d / 0.70  # dVth = -dpsi_eff / alpha_g
    np.testing.assert_allclose(shifts["n"], -11.4e-3, atol=5e-5)
    np.testing.assert_allclose(shifts["p"], +11.4e-3, atol=5e-5)
    # area mean of the same fixture is zero: the metric choice matters
    assert np.mean(after - before) == pytest.approx(0.0, abs=1e-15)


def test_units_series_circuit_gives_volts() -> None:
    # c in F/m^2, P in C/m^2 -> K in V m^2/C, dVth in V (note series fixture, clamped = -20 mV).
    c_g, c_f, c_i, dP = 0.04, 0.03, 0.06, 0.0012
    c_t = 1 / (1 / c_f + 1 / c_i)
    assert c_t == pytest.approx(0.020, rel=1e-12)
    K = np.array([[(c_t / c_f) / (c_g + c_t)]])
    alpha = np.array([c_g / (c_g + c_t)])
    K_vth = threshold_map(K, alpha, alpha_min=1e-6)
    assert K_vth is not None
    assert (K_vth @ np.array([dP]))[0] == pytest.approx(-0.020, abs=5e-6)
    assert (K_vth @ np.array([2 * dP]))[0] == pytest.approx(-0.040, rel=1e-12)  # linear


@pytest.mark.parametrize(("c_x", "expected_V"), [(0.0, 0.0), (0.01, -6.67e-3)])
def test_floating_series_limit_factor(c_x: float, expected_V: float) -> None:
    c_g, c_f, c_i, dP = 0.04, 0.03, 0.06, 0.0012
    c_t = 1 / (1 / c_f + 1 / c_i)
    K = np.array([[(c_t / c_f) / (c_g + c_t)]])
    alpha = np.array([c_g / (c_g + c_t)])
    # one floating plate: Q_f = D + c_x V_t; A = dpsi/dV_t; psi node is not a conductor (C_fg=0)
    A = np.array([[c_t / (c_g + c_t)]])
    K_eff, a_eff = eliminate_floating(
        K, alpha, A, np.array([[c_t + c_x]]), np.array([0.0]), np.array([[c_t / c_f]])
    )
    assert K_eff[0, 0] / K[0, 0] == pytest.approx(series_floating_factor(c_x, c_t), rel=1e-12)
    np.testing.assert_allclose(a_eff, alpha, rtol=1e-12)
    shift = threshold_map(K_eff, a_eff, alpha_min=1e-6)
    assert shift is not None
    assert shift[0, 0] * dP == pytest.approx(expected_V, abs=5e-6)


def test_null_on_singular_alpha_never_zero() -> None:
    assert threshold_map(K_NOTE, np.array([0.7, 0.0]), alpha_min=1e-6) is None
    assert threshold_map(K_NOTE, np.array([0.7, np.nan]), alpha_min=1e-6) is None
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True, delta_P_C_per_m2=[0.01, 0.0], alpha_min=10.0
    )
    assert rec.status is MappingRunStatus.ALPHA_G_SINGULAR
    assert rec.delta_Vth_V is None and rec.K_Vth_V_m2_per_C is None and rec.alpha_g is None
    assert rec.mapping_status == "unvalidated_mapping" and rec.model_level == "F1"


def test_grid_alpha_is_finite_difference_and_record_metadata() -> None:
    mesh, eps = fixture_mesh(4)
    ref = extract_coupling(mesh, eps, subdivisions=4, is_fixture=True)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=4, is_fixture=True, delta_P_C_per_m2=[0.01, -0.005],
        gate_bias_V=0.3, linear_range_dP_C_per_m2=(-0.02, 0.02),
    )  # fmt: skip
    coarse = map_polarization_to_vth(
        mesh, eps, subdivisions=4, is_fixture=True, gate_step_V=1e-1, gate_bias_V=0.3
    )
    assert rec.status is MappingRunStatus.OK and coarse.status is MappingRunStatus.OK
    assert rec.alpha_g is not None and coarse.alpha_g is not None
    np.testing.assert_allclose(rec.alpha_g, ref.alpha_g, rtol=1e-8)
    np.testing.assert_allclose(coarse.alpha_g, rec.alpha_g, rtol=1e-8)
    assert rec.K_Vth_V_m2_per_C is not None and rec.delta_Vth_V is not None
    np.testing.assert_allclose(
        rec.K_Vth_V_m2_per_C, -ref.K_psi_V_m2_per_C / ref.alpha_g[:, None], rtol=1e-8
    )
    # diagonal K > 0 and alpha > 0: positive P toward the channel lowers both signed thresholds
    assert rec.delta_Vth_V[0] < 0
    assert rec.sign_applied == (1, 1) and rec.psi_metric == "area_mean"
    assert rec.gate_set == ("logic_gate",) and rec.bias_point_V["logic_gate"] == 0.3
    assert rec.trim_read_condition is ReadCondition.GROUNDED and rec.agreement is None
    assert rec.is_fixture and rec.classification == "assumed" and rec.extrapolated is False
    assert rec.quantum_limit_flag is True  # fixture Si is 1 nm < 4 nm flag threshold
    assert rec.units["K_Vth_V_m2_per_C"] == "V m^2/C"


def test_clamped_equals_grounded_in_linear_f1() -> None:
    mesh, eps = fixture_mesh(2)
    g = map_polarization_to_vth(mesh, eps, subdivisions=2, is_fixture=True)
    c = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True,
        read_condition=ReadCondition.CLAMPED, trim_voltage_V=0.4,
    )  # fmt: skip
    assert g.K_Vth_V_m2_per_C is not None and c.K_Vth_V_m2_per_C is not None
    np.testing.assert_allclose(c.K_Vth_V_m2_per_C, g.K_Vth_V_m2_per_C, rtol=1e-8)
    assert c.trim_voltage_V == 0.4


def test_floating_on_grid_limits_and_sign() -> None:
    mesh, eps = fixture_mesh(2)
    clamped = map_polarization_to_vth(mesh, eps, subdivisions=2, is_fixture=True)
    kw = dict(subdivisions=2, is_fixture=True, read_condition=ReadCondition.FLOATING)
    floating = map_polarization_to_vth(mesh, eps, **kw)  # type: ignore[arg-type]
    big = map_polarization_to_vth(mesh, eps, parasitic_F_per_m=1.0, **kw)  # type: ignore[arg-type]
    assert floating.status is MappingRunStatus.OK and big.status is MappingRunStatus.OK
    assert clamped.K_Vth_V_m2_per_C is not None
    assert floating.K_Vth_V_m2_per_C is not None and big.K_Vth_V_m2_per_C is not None
    # parasitic capacitance (c_par = 1 F/m, >> 1e6 x the fixture C_ff ~ 1e-10 F/m) pins the plate
    np.testing.assert_allclose(big.K_Vth_V_m2_per_C, clamped.K_Vth_V_m2_per_C, rtol=1e-4)
    # an isolated plate screens part of the polarization: smaller own-tier magnitude, same sign
    f, c = np.diag(floating.K_Vth_V_m2_per_C), np.diag(clamped.K_Vth_V_m2_per_C)
    assert np.all(np.abs(f) < np.abs(c)) and np.all(f * c > 0)


def test_v2_shared_trim_has_one_controllable_combination() -> None:
    mesh, eps = fixture_mesh(4)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=4, is_fixture=True, controls=SHARED_CONTROL,
        delta_P_C_per_m2=[0.01],
    )  # fmt: skip
    assert rec.status is MappingRunStatus.OK
    assert rec.K_Vth_V_m2_per_C is not None and rec.singular_values_V_m2_per_C is not None
    assert rec.K_Vth_V_m2_per_C.shape == (2, 1) and rec.columns == ("shared",)
    s = rec.singular_values_V_m2_per_C
    assert s[0] > 0 and s[1] == 0.0 and rec.controllable_directions == 1
    np.testing.assert_allclose(s[0], np.linalg.norm(rec.K_Vth_V_m2_per_C), rtol=1e-12)
    # V1 segmented has two controllable directions on the same fixture
    v1 = map_polarization_to_vth(mesh, eps, subdivisions=4, is_fixture=True)
    assert v1.controllable_directions == 2


def test_floating_shared_trim_group_runs() -> None:
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True, controls=SHARED_CONTROL,
        read_condition=ReadCondition.FLOATING, floating_groups={"trim": ("trim_n", "trim_p")},
        delta_P_C_per_m2=[0.01],
    )  # fmt: skip
    assert rec.status is MappingRunStatus.OK and rec.delta_Vth_V is not None
    assert np.all(np.isfinite(rec.delta_Vth_V))


# --- review fixes: input validation, floating groups, A18 provenance --------------------------
# Tolerances: provenance match rtol 1e-6 (module); everything else is exact status/None checks.


def _assert_null(rec: object, status: MappingRunStatus) -> None:
    assert rec.status is status  # type: ignore[attr-defined]
    for name in ("K_Vth_V_m2_per_C", "alpha_g", "delta_Vth_V", "delta_psi_V",
                 "singular_values_V_m2_per_C"):  # fmt: skip
        assert getattr(rec, name) is None
    assert rec.downstream_use_allowed is False  # type: ignore[attr-defined]


@pytest.mark.parametrize("dP", [[np.nan, 0.0], [np.inf, 0.0], [0.01]])
def test_nonfinite_or_misshapen_delta_P_is_invalid_input(dP: list[float]) -> None:
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(mesh, eps, subdivisions=2, is_fixture=True, delta_P_C_per_m2=dP)
    _assert_null(rec, MappingRunStatus.INVALID_INPUT)


@pytest.mark.parametrize(
    "kw",
    [
        {"gate_step_V": 0.0}, {"gate_step_V": np.nan}, {"alpha_min": -1.0},
        {"alpha_min": np.inf}, {"rank_rtol": 0.0}, {"rank_rtol": 2.0},
        {"parasitic_F_per_m": -1.0}, {"gate_bias_V": np.nan}, {"trim_voltage_V": np.inf},
        {"linear_range_dP_C_per_m2": (1.0, -1.0)}, {"linear_range_dP_C_per_m2": (0.0, np.nan)},
        {"quantum_thickness_m": -1e-9}, {"gate_terminal": "nope"},
    ],
)  # fmt: skip
def test_invalid_scalars_are_rejected_up_front(kw: dict[str, object]) -> None:
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(mesh, eps, subdivisions=2, is_fixture=True, **kw)  # type: ignore[arg-type]
    _assert_null(rec, MappingRunStatus.INVALID_INPUT)


def test_overflow_returns_nonfinite_status() -> None:
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True, delta_P_C_per_m2=[1.7e308, 1.7e308]
    )
    _assert_null(rec, MappingRunStatus.NONFINITE)


@pytest.mark.parametrize(
    "groups",
    [{"g": ()}, {"g": ("logic_gate",)}, {"g": ("trim_n", "logic_gate")}, {},
     {"a": ("trim_n",), "b": ("trim_n",)}, {"g": ("missing",)}],
)  # fmt: skip
def test_bad_floating_groups_are_rejected_up_front(groups: dict[str, tuple[str, ...]]) -> None:
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True,
        read_condition=ReadCondition.FLOATING, floating_groups=groups,
    )  # fmt: skip
    _assert_null(rec, MappingRunStatus.INVALID_INPUT)
    assert rec.status_detail


def test_unlisted_trim_is_grounded_in_floating_read() -> None:
    mesh, eps = fixture_mesh(2)
    rec = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True, read_condition=ReadCondition.FLOATING,
        floating_groups={"n": ("trim_n",)},
    )  # fmt: skip
    assert rec.status is MappingRunStatus.OK and rec.floating_groups == {"n": ("trim_n",)}


def test_downstream_use_requires_converged_coupling_provenance() -> None:
    from dataclasses import replace

    from vtrim.core.interfaces import (
        CouplingQuantity,
        FieldResult,
        MeshConvergence,
        ModelLevel,
        SimStatus,
    )

    mesh, eps = fixture_mesh(4)
    plain = map_polarization_to_vth(mesh, eps, subdivisions=4, is_fixture=True)
    assert plain.status is MappingRunStatus.OK
    assert plain.downstream_use_allowed is False
    assert plain.mapping_status == "unvalidated_mapping"
    assert plain.K_psi_V_m2_per_C is not None and plain.alpha_g is not None

    good = MeshConvergence("K_psi_V_m2_per_C+alpha_g", 3, 2.0, True, True, 0.001, 0.02)
    bad = replace(good, gci_fine_max=0.5)
    ref = extract_coupling(mesh, eps, subdivisions=4, is_fixture=True)
    common = dict(
        phi_V=np.zeros(1), E_V_per_m=np.zeros((1, 2)), terminal_charge_C_per_m={},
        residuals={}, model_level=ModelLevel.F1, status=SimStatus.OK,
    )  # fmt: skip
    base = FieldResult(
        **common,  # type: ignore[arg-type]
        K_rows=("n", "p"), K_columns=("trim_n", "trim_p"),
        K_V_m2_per_C=ref.K_psi_V_m2_per_C, K_quantity=CouplingQuantity.CHANNEL_POTENTIAL,
        K_metric="M1_area_mean_phi", alpha_g=ref.alpha_g,
        K_singular_values=ref.singular_values_V_m2_per_C, K_rank=ref.rank,
        K_condition_number=ref.condition_number,
        coupling_status=SimStatus.OK, K_convergence=good,
    )  # fmt: skip
    ok = map_polarization_to_vth(
        mesh, eps, subdivisions=4, is_fixture=True, coupling_provenance=base
    )
    assert ok.downstream_use_allowed is True and ok.mapping_status == "unvalidated_mapping"
    unconverged = FieldResult(
        **common,
        K_V_m2_per_C=None,
        coupling_status=SimStatus.NONCONVERGED,
        K_convergence=bad,  # type: ignore[arg-type]
    )
    mismatched = replace(base, K_V_m2_per_C=2.0 * ref.K_psi_V_m2_per_C)
    for prov in (unconverged, mismatched):
        r = map_polarization_to_vth(
            mesh, eps, subdivisions=4, is_fixture=True, coupling_provenance=prov
        )
        assert r.downstream_use_allowed is False
    fl = map_polarization_to_vth(
        mesh, eps, subdivisions=4, is_fixture=True, coupling_provenance=base,
        read_condition=ReadCondition.FLOATING,
    )  # fmt: skip
    assert fl.downstream_use_allowed is False


def test_provenance_rejects_label_quantity_metric_and_column_order_mismatches() -> None:
    from dataclasses import replace

    from vtrim.core.interfaces import (
        CouplingQuantity,
        FieldResult,
        MeshConvergence,
        ModelLevel,
        SimStatus,
    )

    mesh, eps = fixture_mesh(4)
    ref = extract_coupling(mesh, eps, subdivisions=4, is_fixture=True)
    good = MeshConvergence("K_psi_V_m2_per_C+alpha_g", 3, 2.0, True, True, 0.001, 0.02)
    ok_field = FieldResult(
        phi_V=np.zeros(1), E_V_per_m=np.zeros((1, 2)), terminal_charge_C_per_m={}, residuals={},
        model_level=ModelLevel.F1, status=SimStatus.OK, K_rows=("n", "p"),
        K_columns=("trim_n", "trim_p"), K_V_m2_per_C=ref.K_psi_V_m2_per_C,
        K_quantity=CouplingQuantity.CHANNEL_POTENTIAL, K_metric="M1_area_mean_phi",
        alpha_g=ref.alpha_g, K_singular_values=ref.singular_values_V_m2_per_C, K_rank=ref.rank,
        K_condition_number=ref.condition_number, coupling_status=SimStatus.OK, K_convergence=good,
    )  # fmt: skip

    def allowed(f: FieldResult) -> bool:
        r = map_polarization_to_vth(
            mesh, eps, subdivisions=4, is_fixture=True, coupling_provenance=f
        )
        return r.downstream_use_allowed

    assert allowed(ok_field) is True
    assert allowed(replace(ok_field, K_columns=("a", "b"))) is False  # mislabelled
    assert allowed(replace(ok_field, K_columns=("trim_p", "trim_n"))) is False  # order
    assert allowed(replace(ok_field, K_quantity=CouplingQuantity.THRESHOLD_VOLTAGE)) is False
    assert allowed(replace(ok_field, K_metric="other_metric")) is False
    other_conv = replace(good, quantity="something_else")
    assert allowed(replace(ok_field, K_convergence=other_conv)) is False


def test_failed_records_are_strict_json_even_with_nan_metadata() -> None:
    import json
    from dataclasses import asdict

    mesh, eps = fixture_mesh(2)
    bad_kwargs: list[dict[str, object]] = [
        {"gate_bias_V": np.nan}, {"trim_voltage_V": np.inf, "read_condition": "clamped"},
        {"parasitic_F_per_m": np.nan, "read_condition": "floating"},
        {"gate_step_V": np.nan}, {"delta_P_C_per_m2": [np.nan, 0.0]},
    ]  # fmt: skip
    for kw in bad_kwargs:
        rec = map_polarization_to_vth(mesh, eps, subdivisions=2, is_fixture=True, **kw)  # type: ignore[arg-type]
        assert rec.status is MappingRunStatus.INVALID_INPUT
        json.dumps(asdict(rec), allow_nan=False)
    ok = map_polarization_to_vth(mesh, eps, subdivisions=2, is_fixture=True)
    assert ok.bias_point_V["logic_gate"] == 0.0
    nan_rec = map_polarization_to_vth(
        mesh, eps, subdivisions=2, is_fixture=True, gate_bias_V=np.nan
    )
    assert nan_rec.bias_point_V["logic_gate"] is None


def test_min_thickness_uses_each_contiguous_sheet_not_a_sum() -> None:
    from vtrim.electrostatics.kvth_mapping import _min_sheet_thickness_m

    mesh, _ = fixture_mesh(4)
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    assert _min_sheet_thickness_m(mesh, ids) == pytest.approx(2e-9, rel=1e-9)  # fixture Si 2 nm
    # Split a sheet into two separated runs: the min must be one run, not their sum.
    rid = [r for r, n in mesh.region_names.items() if n == "channel_n"]
    rows = np.flatnonzero(np.isin(ids, rid).any(axis=1))
    other = int(ids[0, 0])  # a non-channel region
    ids2 = ids.copy()
    ids2[rows[len(rows) // 2]] = other
    dy = np.diff(mesh.y_edges_m)
    assert len(rows) > 2
    assert _min_sheet_thickness_m(mesh, ids2) < dy[rows].sum()
