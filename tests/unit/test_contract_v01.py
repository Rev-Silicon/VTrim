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
    CircuitConfig,
    CircuitResult,
    CompactParams,
    CouplingQuantity,
    FerroelectricResult,
    FieldResult,
    Geometry,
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
from vtrim.ferroelectric.base import NLSKinetics
from vtrim.ferroelectric.preisach import PreisachRelayBackend, RelayMode, save_fe_state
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
    return FieldResult(**base)


def k_kw(cols: tuple[str, ...]) -> dict[str, Any]:
    return dict(
        K_V_m2_per_C=np.ones((2, len(cols))),
        K_rows=("n", "p"),
        K_columns=cols,
        K_quantity=CouplingQuantity.CHANNEL_POTENTIAL,
        K_metric="M1_area_mean_phi",
        coupling_status=SimStatus.OK,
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
    assert CONTRACT_VERSION == "0.1.0"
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
def test_polarization_collection_sizes_and_electrode_regions() -> None:
    for states in ((), (pol("trim_shared"),), (pol("trim_n"), pol("trim_p"))):
        assert len({s.electrode_id for s in states}) == len(states)
    g = Geometry(
        "V1",
        np.zeros((4, 2)),
        np.zeros((1, 4), dtype=np.int64),
        np.zeros(1, dtype=np.int64),
        {0: "Si"},
        {"trim_n": np.array([0])},
        electrode_regions={"trim_n": (0,)},
    )
    assert g.electrode_regions["trim_n"] == (0,)


def test_duplicate_electrode_ids_rejected_by_collection_check() -> None:
    with pytest.raises(ValueError, match="unique"):
        I.require_unique_electrodes((pol("trim_n"), pol("trim_n")))
    I.require_unique_electrodes(())


# ---- item 2 / A1 / A2 / A14: labeled coupling
@pytest.mark.parametrize("cols", [("trim_n", "trim_p"), ("trim_shared",)])
def test_coupling_shapes_v1_and_v2(cols: tuple[str, ...]) -> None:
    f = field_result(**k_kw(cols), alpha_g=np.ones(2), K_rank=len(cols), K_condition_number=1.0)
    assert f.K_V_m2_per_C is not None and f.K_V_m2_per_C.shape == (2, len(cols))


def test_coupling_shape_mismatch_and_missing_labels_rejected() -> None:
    kw = k_kw(("trim_n", "trim_p"))
    kw["K_columns"] = ("trim_shared",)
    with pytest.raises(ValueError, match="K shape"):
        field_result(**kw)
    with pytest.raises(ValueError, match="K_quantity"):
        field_result(**{**k_kw(("a",)), "K_quantity": None})
    with pytest.raises(ValueError, match="coupling_status"):
        field_result(**{**k_kw(("a",)), "coupling_status": None})
    with pytest.raises(ValueError, match="alpha_g"):
        field_result(**k_kw(("a",)), alpha_g=np.ones(3))
    with pytest.raises(ValueError, match="unique"):
        field_result(**{**k_kw(("a", "a"))})
    with pytest.raises(ValueError, match="require"):
        field_result(K_rank=1)  # diagnostics without K


def test_coupling_not_requested_and_inf_condition() -> None:
    f = field_result()
    assert f.K_V_m2_per_C is None and f.coupling_status is None
    g = field_result(**k_kw(("trim_shared",)), K_condition_number=float("inf"))
    assert g.K_condition_number == float("inf")
    with pytest.raises(ValueError, match="NaN"):
        field_result(**k_kw(("a",)), K_condition_number=float("nan"))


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
