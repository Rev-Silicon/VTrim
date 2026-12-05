"""Contract v0.1.0 (ADR 0002 items 1-7, ADR 0003 A1-A3, A7-A17). Fixtures only, no physics."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import jsonschema
import numpy as np
import pytest

from vtrim.core import interfaces as I  # noqa: E741
from vtrim.core.interfaces import (
    CONTRACT_VERSION,
    Bias,
    CircuitBackend,
    CircuitConfig,
    CircuitResult,
    CompactBackend,
    CompactParams,
    CouplingQuantity,
    DeviceConfig,
    ElectrostaticsBackend,
    FerroelectricResult,
    FieldResult,
    Geometry,
    MeshConvergence,
    MetricValue,
    ModelLevel,
    Observation,
    PolarizationState,
    ProgrammingAction,
    Pulse,
    PulseBudget,
    SimStatus,
    Stimulus,
    StopReason,
    TransistorPolarity,
)
from vtrim.core.provenance import Classification
from vtrim.experiments.fe_state_io import save_fe_state
from vtrim.ferroelectric.base import NLSKinetics
from vtrim.ferroelectric.preisach import PreisachRelayBackend, RelayMode
from vtrim.ferroelectric.state import PopulationSpec, sample_population

SHA = "0" * 64
SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "fe_state.schema.json"


def pol(eid: str = "trim_n", n: int = 4) -> PolarizationState:
    return PolarizationState(
        electrode_id=eid,
        model_id="fixture",
        population_sha256=SHA,
        domain_state=np.ones(n, dtype=np.int8),
        domain_weight=np.full(n, 1.0 / n),
        P_C_per_m2=0.1,
        last_update_s=0.0,
        pulse_count=0,
        model_state={},
    )


def field_result(**kw: Any) -> FieldResult:
    base: dict[str, Any] = dict(
        phi_V=np.zeros(3),
        E_V_per_m=np.zeros((2, 2)),
        terminal_charge_C_per_m={},
        K_V_m2_per_C=None,
        residuals={},
        model_level=ModelLevel.F1,
    )
    base.update(kw)
    if SimStatus(base.get("status", SimStatus.OK)) is not SimStatus.OK:
        for k in ("phi_V", "E_V_per_m"):  # v0.1.1: None iff status is not OK
            if k not in kw:
                base[k] = None
    return FieldResult(**base)


def conv(**kw: Any) -> MeshConvergence:
    base: dict[str, Any] = dict(
        quantity="K_psi",
        levels=3,
        refinement_ratio=2.0,
        monotone=True,
        asymptotic=True,
        gci_fine_max=0.001,
        limit=0.01,
    )
    base.update(kw)
    return MeshConvergence(**base)


def k_kw(cols: tuple[str, ...]) -> dict[str, Any]:
    """Valid K fixtures in channel space: V1 (2 x 2, rank 2) and V2 (2 x 1, rank 1, cond inf)."""
    if len(cols) == 1:
        k = np.array([[1.0], [0.5]])
        sigma, rank, cond = np.array([np.linalg.norm(k), 0.0]), 1, float("inf")
    else:
        k = np.diag([2.0, 1.0])
        sigma, rank, cond = np.array([2.0, 1.0]), 2, 2.0
    return dict(
        K_V_m2_per_C=k,
        K_rows=("n", "p"),
        K_columns=cols,
        K_quantity=CouplingQuantity.CHANNEL_POTENTIAL,
        K_metric="M1_area_mean_phi",
        K_singular_values=sigma,
        K_rank=rank,
        K_condition_number=cond,
        alpha_g=np.array([0.4, 0.5]),
        coupling_status=SimStatus.OK,
        K_convergence=conv(),
    )


def circuit(**kw: Any) -> CircuitResult:
    base: dict[str, Any] = dict(
        x_values=np.linspace(0, 1, 3),
        x_quantity="time_s",
        node_V={"out": np.zeros(3)},
        supply_A={},
        decision=None,
        status=SimStatus.OK,
        return_code=0,
        logs={"stdout": ""},
        model_level=ModelLevel.F0,
    )
    base.update(kw)
    return CircuitResult(**base)


def test_version_and_enum_values() -> None:
    assert CONTRACT_VERSION == "0.1.1"
    assert {m.value for m in StopReason} == {
        "success",
        "pulse_limit",
        "exposure_limit",
        "saturation",
        "no_improvement",
        "measurement_invalid",
        "verify_failed",
        "sim_failure",
    }
    assert {m.value for m in CouplingQuantity} == {"channel_potential", "threshold_voltage"}
    assert {m.value for m in TransistorPolarity} == {"n", "p"}
    assert [m.value for m in ModelLevel][0] == "F0_surrogate"
    assert {"time_s", "sweep_V"} == I.X_QUANTITIES


# ---- item 1 / A3: polarization collection, unique electrode ids
@pytest.mark.parametrize(
    "states", [(), (pol("trim_shared"),), (pol("trim_n"), pol("trim_p"))], ids=["0", "1", "2"]
)
def test_unique_electrode_collections_accepted(states: tuple[PolarizationState, ...]) -> None:
    I.require_unique_electrodes(states)


def test_duplicate_electrode_ids_rejected() -> None:
    with pytest.raises(ValueError, match="unique"):
        I.require_unique_electrodes((pol("trim_n"), pol("trim_n")))
    with pytest.raises(ValueError, match="unique"):
        I.require_unique_electrodes((pol("a"), pol("b"), pol("a")))


def geometry(**kw: Any) -> Geometry:
    base: dict[str, Any] = dict(
        device_id="V1",
        coords_m=np.zeros((4, 2)),
        cells=np.zeros((1, 4), dtype=np.int64),
        region_ids=np.zeros(1, dtype=np.int64),
        materials={0: "Si"},
        terminals={"trim_n": np.array([0])},
    )
    base.update(kw)
    return Geometry(**base)


def test_geometry_electrode_regions_and_validation() -> None:
    assert geometry(electrode_regions={"trim_n": (0,)}).electrode_regions["trim_n"] == (0,)
    assert dict(geometry().electrode_regions) == {}
    with pytest.raises(ValueError, match="absent"):
        geometry(electrode_regions={"trim_n": (7,)})
    for bad in (
        dict(coords_m=np.zeros((4, 3))),
        dict(cells=np.zeros(4, dtype=np.int64)),
        dict(region_ids=np.zeros(2, dtype=np.int64)),
        dict(cells=np.zeros((1, 4))),  # float dtype
        dict(region_ids=np.zeros(1)),
        dict(terminals={"t": np.array([0.5])}),
    ):
        with pytest.raises(ValueError):
            geometry(**bad)


# ---- item 2 / A1 / A2 / A14: labeled coupling
@pytest.mark.parametrize("cols", [("trim_n", "trim_p"), ("trim_shared",)])
def test_coupling_shapes_v1_and_v2(cols: tuple[str, ...]) -> None:
    f = field_result(**k_kw(cols))
    assert f.K_V_m2_per_C is not None and f.K_V_m2_per_C.shape == (2, len(cols))
    assert f.K_singular_values is not None and f.K_singular_values.shape == (2,)
    assert f.K_rank == len(cols)


def test_v2_rank_deficient_needs_infinite_condition() -> None:
    with pytest.raises(ValueError, match="inf exactly"):
        field_result(**{**k_kw(("trim_shared",)), "K_condition_number": 1.0})
    with pytest.raises(ValueError, match="inf exactly"):
        field_result(**{**k_kw(("a", "b")), "K_condition_number": float("inf")})


def test_coupling_shape_mismatch_and_missing_labels_rejected() -> None:
    kw = k_kw(("trim_n", "trim_p"))
    kw["K_columns"] = ("trim_shared",)
    with pytest.raises(ValueError, match="K shape"):
        field_result(**kw)
    with pytest.raises(ValueError, match="K_quantity"):
        field_result(**{**k_kw(("a",)), "K_quantity": None})
    with pytest.raises(ValueError, match="alpha_g"):
        field_result(**{**k_kw(("a",)), "alpha_g": np.ones(3)})
    with pytest.raises(ValueError, match="unique"):
        field_result(**{**k_kw(("a", "a"))})
    with pytest.raises(ValueError, match="require"):
        field_result(K_rank=1)  # diagnostics without K
    with pytest.raises(ValueError, match="subset"):
        field_result(**{**k_kw(("a", "b")), "K_rows": ("n", "x")})


@pytest.mark.parametrize(
    "change",
    [
        dict(K_singular_values=np.array([1.0, 2.0])),  # ascending
        dict(K_singular_values=np.array([2.0, -1.0])),
        dict(K_singular_values=np.array([2.0])),  # not zero-padded to rows
        dict(K_singular_values=None),
        dict(K_rank=None),
        dict(K_condition_number=None),
        dict(K_rank=3),
        dict(K_rank=-1),
        dict(K_condition_number=0.5),
        dict(K_condition_number=float("nan")),
        dict(alpha_g=np.array([np.nan, 0.0])),
        dict(K_V_m2_per_C=np.array([[np.inf, 0.0], [0.0, 1.0]])),
    ],
)
def test_coupling_diagnostics_rejected(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        field_result(**{**k_kw(("trim_n", "trim_p")), **change})


def test_coupling_status_iff_k_present() -> None:
    # K present but coupling not OK / not reported
    with pytest.raises(ValueError, match="coupling_status"):
        field_result(**{**k_kw(("a",)), "coupling_status": None})
    with pytest.raises(ValueError, match="coupling_status"):
        field_result(**{**k_kw(("a",)), "coupling_status": SimStatus.FAILED})
    # coupling OK without K
    with pytest.raises(ValueError, match="K present iff OK"):
        field_result(coupling_status=SimStatus.OK)
    # K present while the field solve itself failed
    with pytest.raises(ValueError, match="field status"):
        field_result(**k_kw(("a",)), status=SimStatus.NONCONVERGED)
    # valid: coupling failed / unavailable with K None, or field failed with coupling not requested
    assert field_result(coupling_status=SimStatus.FAILED).K_V_m2_per_C is None
    assert field_result(coupling_status=SimStatus.UNAVAILABLE).coupling_status is not None
    assert field_result(status=SimStatus.NONCONVERGED).status is SimStatus.NONCONVERGED


def test_mesh_convergence_validation_and_passed() -> None:
    assert conv().passed
    assert conv(gci_fine_max=0.01).passed  # equal to the limit passes
    assert not conv(gci_fine_max=0.02).passed
    assert not conv(gci_fine_max=None).passed
    assert not conv(asymptotic=False, gci_fine_max=None).passed
    for bad in (
        dict(levels=2),
        dict(levels=True),
        dict(refinement_ratio=1.0),
        dict(refinement_ratio=float("inf")),
        dict(limit=0.0),
        dict(limit=float("inf")),
        dict(gci_fine_max=-1e-3),
        dict(gci_fine_max=float("nan")),
        dict(asymptotic=False),  # gci must be None unless asymptotic
        dict(monotone=False),  # asymptotic implies monotone
        dict(quantity=""),
    ):
        with pytest.raises(ValueError):
            conv(**bad)


def test_coupling_ok_requires_passed_mesh_convergence() -> None:
    no_conv = {**k_kw(("a", "b")), "K_convergence": None}
    with pytest.raises(ValueError, match="K_convergence"):
        field_result(**no_conv)
    with pytest.raises(ValueError, match="K_convergence"):
        field_result(**{**k_kw(("a", "b")), "K_convergence": conv(gci_fine_max=0.5)})
    with pytest.raises(ValueError, match="K_convergence"):
        field_result(
            **{**k_kw(("a", "b")), "K_convergence": conv(asymptotic=False, gci_fine_max=None)}
        )
    # unconverged: K is not representable; failure evidence rides along with K=None
    bad = conv(gci_fine_max=0.5)
    f = field_result(coupling_status=SimStatus.NONCONVERGED, K_convergence=bad)
    assert f.K_V_m2_per_C is None and f.K_convergence is bad
    with pytest.raises(ValueError, match="coupling_status"):
        field_result(K_convergence=bad)  # evidence without any coupling status
    with pytest.raises(ValueError, match="K present iff OK"):
        field_result(coupling_status=SimStatus.OK, K_convergence=conv())
    # passing evidence without K is contradictory (S5)
    with pytest.raises(ValueError, match="passing K_convergence"):
        field_result(coupling_status=SimStatus.NONCONVERGED, K_convergence=conv())
    # V2 rank-deficient K with passed convergence is valid
    v2 = field_result(**k_kw(("trim_shared",)))
    assert v2.K_condition_number == float("inf") and v2.K_convergence is not None


def test_coupling_not_requested() -> None:
    f = field_result()
    assert f.K_V_m2_per_C is None and f.coupling_status is None


# ---- item 3: self-contained state
def test_polarization_state_validation() -> None:
    p = pol()
    assert p.population_sha256 == SHA and dict(p.model_state) == {}
    bad: list[dict[str, Any]] = [
        dict(population_sha256="abc"),
        dict(domain_state=np.array([1, 0, 1, 1], dtype=np.int8)),
        dict(domain_weight=np.full(4, 0.3)),
        dict(domain_weight=np.array([-0.5, 0.5, 0.5, 0.5])),
        dict(domain_weight=np.full(3, 1 / 3)),
        dict(pulse_count=-1),
        dict(P_C_per_m2=float("nan")),
    ]
    for change in bad:
        with pytest.raises(ValueError):
            dataclasses.replace(p, **change)


# ---- item 4: result wrappers
def test_ferroelectric_result_and_compact_status() -> None:
    ok = FerroelectricResult(pol(), SimStatus.OK, ModelLevel.F0, {"note": "x"})
    assert ok.state is not None
    failed = FerroelectricResult(None, SimStatus.FAILED, ModelLevel.F0)
    assert failed.state is None
    with pytest.raises(ValueError):
        FerroelectricResult(None, SimStatus.OK, ModelLevel.F0)
    with pytest.raises(ValueError):
        FerroelectricResult(pol(), SimStatus.FAILED, ModelLevel.F0)


# ---- A7: CompactParams
def compact(**kw: Any) -> CompactParams:
    base: dict[str, Any] = dict(
        transistor_id="MP1",
        polarity=TransistorPolarity.P,
        Vth_nominal_V=-0.30,
        dVth_mismatch_V=0.01,
        dVth_trim_V=-0.02,
        model_card_ref="fixture",
        fitted={},
        capacitance_F=None,
        validity_range={},
        model_level=ModelLevel.F0,
    )
    base.update(kw)
    return CompactParams(**base)


def test_vth_is_derived_sum_and_none_together() -> None:
    assert compact().Vth_V == pytest.approx(-0.31)
    failed = compact(
        Vth_nominal_V=None, dVth_mismatch_V=None, dVth_trim_V=None, status=SimStatus.FAILED
    )
    assert failed.Vth_V is None
    with pytest.raises(ValueError, match="together"):
        compact(dVth_trim_V=None)
    with pytest.raises(ValueError, match="exactly when"):
        compact(status=SimStatus.FAILED)
    with pytest.raises(ValueError, match="exactly when"):
        compact(Vth_nominal_V=None, dVth_mismatch_V=None, dVth_trim_V=None)
    with pytest.raises(AttributeError):
        compact().Vth_V = 0.0  # type: ignore[misc]


# ---- item 5 / A12: enums enforced
def test_polarity_and_stop_reason_enforced() -> None:
    with pytest.raises(ValueError):
        compact(polarity="x")
    assert compact(polarity="n").polarity is TransistorPolarity.N
    with pytest.raises(ValueError):
        ProgrammingAction(pulse=None, stop_reason="bogus")  # type: ignore[arg-type]
    assert ProgrammingAction(None, "success").stop_reason is StopReason.SUCCESS  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="exactly one"):
        ProgrammingAction(pulse=None)
    with pytest.raises(ValueError, match="exactly one"):
        ProgrammingAction(Pulse("trim_n", 1.0, 1e-6), StopReason.SUCCESS)
    assert ProgrammingAction(Pulse("trim_n", 1.0, 1e-6)).stop_reason is None


def test_pulse_budget_bounds() -> None:
    PulseBudget(3, 3.0, 1e-6, 1e-5, used_pulses=3)
    for kw in (
        dict(max_pulses=-1),
        dict(used_pulses=4),
        dict(used_exposure_s=1.0),
        dict(max_abs_voltage_V=-1.0),
        dict(max_duration_s=float("nan")),
    ):
        args: dict[str, Any] = dict(
            max_pulses=3, max_abs_voltage_V=3.0, max_duration_s=1e-6, max_total_exposure_s=1e-5
        )
        args.update(kw)
        with pytest.raises(ValueError):
            PulseBudget(**args)


# ---- item 6 / A13 / A10 / A17: CircuitResult
def test_circuit_result_x_quantity_logs_return_code() -> None:
    r = circuit(x_quantity="sweep_V", return_code=None, status=SimStatus.UNAVAILABLE)
    assert r.return_code is None
    for bad in ({"x_quantity": "freq_Hz"}, {"logs": {"return_code": "0"}}, {"decision": 2}):
        with pytest.raises(ValueError):
            circuit(**bad)
    with pytest.raises(ValueError, match="shape"):
        circuit(node_V={"out": np.zeros(2)})
    assert circuit().model_level is ModelLevel.F0


def test_metric_value_and_key_suffixes() -> None:
    assert MetricValue(0.5, SimStatus.OK).value == 0.5
    assert MetricValue(None, SimStatus.NO_BRACKET).value is None
    for args in ((None, SimStatus.OK), (0.0, SimStatus.FAILED), (float("nan"), SimStatus.OK)):
        with pytest.raises(ValueError):
            MetricValue(*args)
    ok = {"vm_V": MetricValue(0.5, SimStatus.OK), "gain_1": MetricValue(None, SimStatus.FAILED)}
    assert set(circuit(metrics=ok).metrics) == {"vm_V", "gain_1"}
    for key in ("vm", "tp_ns", "_V", "V"):
        with pytest.raises(ValueError, match="suffix"):
            circuit(metrics={key: MetricValue(1.0, SimStatus.OK)})


# ---- item 7 / A8 / A9 / A11
def test_bias_temperature_required_and_valid() -> None:
    with pytest.raises(TypeError):
        Bias({"logic_gate": 0.0})  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        Bias({}, temperature_K=0.0)
    assert Bias({"g": 0.1}, 300.0).temperature_K == 300.0


def test_config_stimulus_observation_additions() -> None:
    cfg = CircuitConfig("inverter", 1.0, None, 1e-15, 300.0, {"MN1": "n"})
    assert dict(cfg.simulator_options) == {}
    cfg2 = CircuitConfig("inverter", 1.0, None, 1e-15, 300.0, {}, {"reltol": "1e-6"})
    assert cfg2.simulator_options["reltol"] == "1e-6"
    assert Stimulus(None, None, None).noise_seed is None
    assert Stimulus(None, None, None, noise_seed=7).noise_seed == 7
    assert Observation(None, 0.0, None, None, SimStatus.FAILED).detail is None
    assert Observation(None, 0.0, None, None, SimStatus.FAILED, "why").detail == "why"


# ---- A16 hygiene
def test_arrays_read_only_copied_and_eq_does_not_raise() -> None:
    src = np.ones(4, dtype=np.int8)
    p = dataclasses.replace(pol(), domain_state=src)
    assert p.domain_state is not src
    src[0] = -1
    assert p.domain_state[0] == 1  # copied
    with pytest.raises(ValueError):
        p.domain_state[0] = -1
    with pytest.raises(ValueError):
        p.domain_weight[0] = 0.0
    assert (p == p) is True and (p == pol()) is False  # identity equality, no ValueError
    f = field_result(**k_kw(("a",)))
    assert f == f
    with pytest.raises(ValueError):
        f.phi_V[0] = 1.0
    assert f.K_V_m2_per_C is not None
    with pytest.raises(ValueError):
        f.K_V_m2_per_C[0, 0] = 0.0
    r = circuit()
    with pytest.raises(ValueError):
        r.x_values[0] = 1.0
    with pytest.raises(ValueError):
        r.node_V["out"][0] = 1.0
    assert r == r
    g = Geometry(
        "B0",
        np.zeros((4, 2)),
        np.zeros((1, 4), dtype=np.int64),
        np.zeros(1, dtype=np.int64),
        {0: "Si"},
        {"t": np.array([0])},
    )
    with pytest.raises(ValueError):
        g.coords_m[0, 0] = 1.0
    with pytest.raises(ValueError):
        g.terminals["t"][0] = 1


def test_mappings_are_read_only_proxies() -> None:
    from types import MappingProxyType

    p = pol()
    assert isinstance(p.model_state, MappingProxyType)
    with pytest.raises(TypeError):
        p.model_state["x"] = np.zeros(1)  # type: ignore[index]
    source = {"MN1": "n"}
    cfg = CircuitConfig("inverter", 1.0, None, 1e-15, 300.0, source)
    source["MP1"] = "p"
    assert isinstance(cfg.transistor_map, MappingProxyType) and "MP1" not in cfg.transistor_map
    assert isinstance(Bias({"g": 0.0}, 300.0).terminal_V, MappingProxyType)
    assert isinstance(circuit().metrics, MappingProxyType)
    assert isinstance(compact().fitted, MappingProxyType)


# ---- A15: fe_state schema against a real saved file
@pytest.mark.parametrize("with_ec", [True, False])
def test_fe_state_schema_validates_saved_file(tmp_path: Path, with_ec: bool) -> None:
    kin = NLSKinetics(tau_inf_s=1e-7, Ea_V_per_m=2e8, m=4.0, n=2.0, T_ref_K=300.0)
    spec = PopulationSpec(
        n_domains=8,
        Ps_C_per_m2=0.2,
        Ps_sigma_C_per_m2=0.01,
        eta_lognormal_sigma=0.1,
        E_bias_V_per_m=0.0,
        E_bias_sigma_V_per_m=0.0,
        Ec_V_per_m=1e8 if with_ec else None,
        Ec_sigma_V_per_m=1e7 if with_ec else None,
        kinetics=kin,
        classification=Classification.ASSUMED,
        is_fixture=True,
    )
    mode = RelayMode.STATIC_RELAY if with_ec else RelayMode.NLS_DETERMINISTIC
    be = PreisachRelayBackend(sample_population("trim_n", 1, spec), mode)
    path = tmp_path / "fe_state.json"
    save_fe_state(path, be, be.initial_state(-1))
    doc = json.loads(path.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(doc, schema)
    doc["state"]["extra"] = 1
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(doc, schema)


# ---- status / fidelity coercion (review fix 4)
def test_status_and_model_level_strings_are_coerced() -> None:
    assert MetricValue(1.0, "ok").status is SimStatus.OK  # type: ignore[arg-type]
    assert MetricValue(None, "failed").status is SimStatus.FAILED  # type: ignore[arg-type]
    assert Observation(None, 0.0, None, None, "no_bracket").status is SimStatus.NO_BRACKET  # type: ignore[arg-type]
    assert compact(status="ok", model_level="F1_electrostatic").model_level is ModelLevel.F1
    fr = FerroelectricResult(pol(), "ok", "F0_surrogate")  # type: ignore[arg-type]
    assert fr.status is SimStatus.OK and fr.model_level is ModelLevel.F0
    f = field_result(status="ok", model_level="F1_electrostatic", coupling_status="failed")
    assert f.coupling_status is SimStatus.FAILED
    c = circuit(status="ok", model_level="F0_surrogate")
    assert c.status is SimStatus.OK and c.model_level is ModelLevel.F0
    for bad in ("OKAY", "F9"):
        with pytest.raises(ValueError):
            MetricValue(None, bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            circuit(model_level=bad)


# ---- cast-before-validate (review fix 5)
@pytest.mark.parametrize("bad", [np.array([257, 1, 1, 1]), np.array([1.7, 1, 1, 1])])
def test_domain_state_not_cast_before_validation(bad: Any) -> None:
    with pytest.raises(ValueError):
        dataclasses.replace(pol(), domain_state=bad)
    # 257 would wrap to +1 under a blind int8 cast; the float 1.0 must also be refused
    with pytest.raises(ValueError, match="integer dtype"):
        dataclasses.replace(pol(), domain_state=np.ones(4))  # type: ignore[arg-type]
    assert (
        dataclasses.replace(pol(), domain_state=np.array([1, -1, 1, -1])).domain_state.dtype
        == np.int8
    )


# ---- nits
def test_pulse_validation() -> None:
    Pulse("trim_n", -1.0, 1e-6)
    for args in (
        ("t", float("nan"), 1e-6),
        ("t", 1.0, 0.0),
        ("t", 1.0, float("inf")),
        ("t", float("inf"), 1.0),
    ):
        with pytest.raises(ValueError):
            Pulse(*args)


def test_decision_and_metric_value_reject_bool() -> None:
    assert circuit(decision=-1).decision == -1
    with pytest.raises(ValueError):
        circuit(decision=True)
    with pytest.raises(ValueError, match="bool"):
        MetricValue(True, SimStatus.OK)


def test_validity_range_tuples_and_noise_seed() -> None:
    cp = compact(validity_range={"Vgs_V": [0.0, 1.0]})
    assert cp.validity_range["Vgs_V"] == (0.0, 1.0)
    with pytest.raises(ValueError):
        Stimulus(None, None, None, noise_seed=-1)
    with pytest.raises(ValueError):
        Stimulus(None, None, None, noise_seed=True)
    assert Stimulus(None, None, None, noise_seed=0).noise_seed == 0


def test_log_keys_include_command_and_x_values_must_be_1d() -> None:
    assert circuit(logs={"command": "ngspice -b"}).logs["command"] == "ngspice -b"
    with pytest.raises(ValueError, match="1-D"):
        circuit(x_values=np.zeros((3, 1)), node_V={})


# ---- Protocol-conformance fixtures (mypy checks the tuple signatures; FIXTURES only)
class _Electro:
    def __init__(self, outcome: SimStatus) -> None:
        self.outcome = outcome

    def solve(
        self, geometry: Geometry, bias: Bias, polarization: tuple[PolarizationState, ...]
    ) -> FieldResult:
        I.require_unique_electrodes(polarization)
        if self.outcome is SimStatus.OK:
            cols = tuple(s.electrode_id for s in polarization)
            return field_result(**k_kw(cols))
        return field_result(status=self.outcome)


class _Compact:
    def __init__(self, outcome: SimStatus) -> None:
        self.outcome = outcome

    def extract(
        self,
        device: DeviceConfig,
        field: FieldResult,
        polarization: tuple[PolarizationState, ...],
    ) -> CompactParams:
        I.require_unique_electrodes(polarization)
        if self.outcome is SimStatus.OK:
            return compact()
        return compact(
            Vth_nominal_V=None, dVth_mismatch_V=None, dVth_trim_V=None, status=self.outcome
        )


class _Circuit:
    def __init__(self, outcome: SimStatus) -> None:
        self.outcome = outcome

    def simulate(
        self, circuit_cfg: CircuitConfig, devices: list[CompactParams], stimulus: Stimulus
    ) -> CircuitResult:
        if self.outcome is SimStatus.OK:
            return circuit(metrics={"vm_V": MetricValue(0.5, SimStatus.OK)})
        return circuit(
            x_values=np.zeros(0),
            node_V={},
            status=self.outcome,
            return_code=None,
            metrics={"tp_s": MetricValue(None, self.outcome)},
        )


@pytest.mark.parametrize("outcome", [SimStatus.OK, SimStatus.UNAVAILABLE, SimStatus.FAILED])
def test_protocol_conformance_fixture_backends(outcome: SimStatus) -> None:
    es: ElectrostaticsBackend = _Electro(outcome)
    cb: CompactBackend = _Compact(outcome)
    ck: CircuitBackend = _Circuit(outcome)
    geom = geometry()
    states = (pol("trim_n"), pol("trim_p"))
    fr = es.solve(geom, Bias({"logic_gate": 0.0}, 300.0), states)
    cp = cb.extract(DeviceConfig("V1", SHA, {}), fr, states)
    cfg = CircuitConfig("inverter", 1.0, None, 1e-15, 300.0, {"MN1": "n"})
    cr = ck.simulate(cfg, [cp], Stimulus(None, 1e-9, None))
    assert fr.status is outcome and cp.status is outcome and cr.status is outcome
    assert (fr.K_V_m2_per_C is not None) == (outcome is SimStatus.OK)
    assert (cp.Vth_V is not None) == (outcome is SimStatus.OK)
    assert isinstance(es, ElectrostaticsBackend) and isinstance(ck, CircuitBackend)
    with pytest.raises(ValueError, match="unique"):
        es.solve(geom, Bias({}, 300.0), (pol("a"), pol("a")))


def test_metric_values_must_be_metric_value() -> None:
    with pytest.raises(TypeError, match="MetricValue"):
        circuit(metrics={"vm_V": 0.5})


def test_field_arrays_none_iff_status_not_ok() -> None:
    failed = field_result(status=SimStatus.FAILED, phi_V=None, E_V_per_m=None)
    assert failed.phi_V is None and failed.E_V_per_m is None
    with pytest.raises(ValueError, match="status OK requires"):
        field_result(phi_V=None, E_V_per_m=None)
    with pytest.raises(ValueError, match="must be None"):
        field_result(status=SimStatus.FAILED, phi_V=np.zeros(3), E_V_per_m=np.zeros((2, 2)))
    with pytest.raises(ValueError, match="empty"):
        field_result(
            status=SimStatus.FAILED, phi_V=None, E_V_per_m=None, terminal_charge_C_per_m={"a": 1.0}
        )
    with pytest.raises(ValueError, match="finite"):
        field_result(phi_V=np.array([np.nan, 0.0, 0.0]))
