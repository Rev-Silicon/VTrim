"""Typed data contracts and backend protocols (spec section 12, draft v0.1).

The integration owner (workstream E) freezes these before parallel
implementation. Changing a contract requires owner approval and migration
notes in docs/INTERFACES.md.

Conventions
-----------
* All fields are SI. Arrays carry explicit shape and coordinate order.
* Threshold voltages are *signed*: Vth_p < 0. Never mix with magnitudes.
* Missing or failed values are ``None``, never zero.
* Controllers see ``MeasurementHistory`` only -- no hidden mismatch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]


class ModelLevel(StrEnum):
    F0 = "F0_surrogate"
    F1 = "F1_electrostatic"
    F2 = "F2_transport"
    F3 = "F3_calibrated"


class SimStatus(StrEnum):
    OK = "ok"
    NONCONVERGED = "nonconverged"
    TIMEOUT = "timeout"
    AMBIGUOUS = "ambiguous"
    NO_BRACKET = "no_bracket"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


# ---------------------------------------------------------------- device / field


@dataclass(frozen=True)
class Geometry:
    """Region-tagged 2D cross-section mesh.

    coords_m: (n_nodes, 2) in (x, y) order, metres; frame named in ``coordinate_frame``.
    region_ids: (n_cells,) integer region tag per cell.
    materials: region id -> material id (e.g. "Si", "HZO", "SiO2").
    terminals: terminal tag (e.g. "logic_gate", "trim_n") -> node indices.
    """

    device_id: str
    coords_m: FloatArray
    cells: IntArray
    region_ids: IntArray
    materials: dict[int, str]
    terminals: dict[str, IntArray]
    coordinate_frame: str = "x: width, y: stack height; transport out of plane"


@dataclass(frozen=True)
class Bias:
    """Dirichlet terminal voltages, V, keyed by terminal tag."""

    terminal_V: dict[str, float]
    temperature_K: float = 300.0


@dataclass(frozen=True)
class PolarizationState:
    """Retained ferroelectric state for one electrode segment."""

    electrode_id: str
    model_id: str
    domain_state: npt.NDArray[np.int8]  # s_i in {-1, +1}
    domain_weight: FloatArray  # w_i, sum == 1
    P_C_per_m2: float
    last_update_s: float
    pulse_count: int


@dataclass(frozen=True)
class FieldResult:
    phi_V: FloatArray  # (n_nodes,)
    E_V_per_m: FloatArray  # (n_cells, 2)
    terminal_charge_C_per_m: dict[str, float]
    K_V_m2_per_C: FloatArray | None  # (2, 2): [dVth_n, dVth_p]^T = K [dPn, dPp]^T
    residuals: dict[str, float]
    model_level: ModelLevel
    status: SimStatus = SimStatus.OK


@dataclass(frozen=True)
class LocalField:
    """Field in the HZO region seen by an electrode during a pulse."""

    electrode_id: str
    E_V_per_m: float


@dataclass(frozen=True)
class Pulse:
    electrode_id: str
    voltage_V: float  # signed
    duration_s: float


@dataclass(frozen=True)
class DeviceConfig:
    device_id: str  # B0, B1, B2, V1, V2, UB
    config_sha256: str
    parameters: dict[str, float]  # resolved SI values


@dataclass(frozen=True)
class CompactParams:
    transistor_id: str
    polarity: str  # "n" | "p"
    Vth_V: float | None  # signed
    model_card_ref: str
    fitted: dict[str, float]
    capacitance_F: float | None
    validity_range: dict[str, tuple[float, float]]
    model_level: ModelLevel


# ---------------------------------------------------------------- circuit


@dataclass(frozen=True)
class CircuitConfig:
    circuit_id: str  # transistor_dc, inverter, latch, sense_amp
    VDD_V: float
    VCM_V: float | None
    load_F: float
    temperature_K: float
    transistor_map: dict[str, str]  # netlist device name -> transistor_id


@dataclass(frozen=True)
class Stimulus:
    dVin_V: float | None
    clock_period_s: float | None
    sample_time_s: float | None
    sources: dict[str, str] = field(default_factory=dict)  # name -> SPICE source spec


@dataclass(frozen=True)
class CircuitResult:
    time_s: FloatArray
    node_V: dict[str, FloatArray]
    supply_A: dict[str, FloatArray]
    decision: int | None  # +1, -1, or None if ambiguous / timed out
    status: SimStatus
    logs: dict[str, str]  # stdout, stderr, deck, return_code


# ---------------------------------------------------------------- calibration


@dataclass(frozen=True)
class Observation:
    pulse_id: int | None
    time_s: float
    offset_V: float | None  # None when invalid / no bracket
    uncertainty_V: float | None
    status: SimStatus


@dataclass(frozen=True)
class MeasurementHistory:
    """Observable data only. Never include latent mismatch here."""

    observations: tuple[Observation, ...] = ()
    pulses: tuple[Pulse, ...] = ()


@dataclass(frozen=True)
class PulseBudget:
    max_pulses: int
    max_abs_voltage_V: float
    max_duration_s: float
    max_total_exposure_s: float
    used_pulses: int = 0
    used_exposure_s: float = 0.0


@dataclass(frozen=True)
class ProgrammingAction:
    pulse: Pulse | None
    stop_reason: str | None = None  # success, pulse_limit, saturation, no_improvement, sim_failure


# ---------------------------------------------------------------- backend protocols


@runtime_checkable
class ElectrostaticsBackend(Protocol):
    def solve(
        self, geometry: Geometry, bias: Bias, polarization: PolarizationState
    ) -> FieldResult: ...


@runtime_checkable
class FerroelectricBackend(Protocol):
    def program(
        self,
        state: PolarizationState,
        pulse: Pulse,
        field: LocalField,
        temperature_K: float,
    ) -> PolarizationState: ...


@runtime_checkable
class CompactBackend(Protocol):
    def extract(
        self, device: DeviceConfig, field: FieldResult, state: PolarizationState
    ) -> CompactParams: ...


@runtime_checkable
class CircuitBackend(Protocol):
    def simulate(
        self,
        circuit: CircuitConfig,
        devices: list[CompactParams],
        stimulus: Stimulus,
    ) -> CircuitResult: ...


@runtime_checkable
class Controller(Protocol):
    def choose(self, history: MeasurementHistory, budget: PulseBudget) -> ProgrammingAction: ...
