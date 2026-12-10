"""Typed data contracts and backend protocols (spec section 12, contract v0.1.1).

Frozen by ADR 0003 (accepted 2026-12-04). Changing a contract requires owner
approval, a ``CONTRACT_VERSION`` bump and a migration note in docs/INTERFACES.md.

Conventions
-----------
* All fields are SI. Arrays carry explicit shape and coordinate order.
* Threshold voltages are *signed*: Vth_p < 0. Never mix with magnitudes.
* Missing or failed values are ``None``, never zero.
* Controllers see ``MeasurementHistory`` only -- no hidden mismatch.
* Dataclasses that hold arrays use ``eq=False`` (identity equality), copy their
  arrays on construction and make them read-only; mappings are wrapped in
  ``MappingProxyType`` (ADR 0003 A16).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

CONTRACT_VERSION = "0.2.0"

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

_WEIGHT_SUM_TOL = 1e-12
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
X_QUANTITIES = frozenset({"time_s", "sweep_V"})
LOG_KEYS = frozenset({"stdout", "stderr", "deck", "log", "command"})
# SI unit suffixes allowed on metric keys ("1" is dimensionless), e.g. vm_V, tp_s, gain_1.
METRIC_SUFFIXES = frozenset({"V", "s", "A", "F", "W", "Hz", "K", "C", "J", "Ohm", "1"})


class ModelLevel(StrEnum):
    F0 = "F0_surrogate"
    F1 = "F1_electrostatic"
    F2 = "F2_transport"
    F3 = "F3_calibrated"


class RunPurpose(StrEnum):
    """Why a run was made (RunManifest 0.3.0). Required for every new run; never defaulted.

    ``production`` is gated: ``vtrim run`` refuses it without an explicit lead approval
    reference, and the reference is recorded in the manifest.
    """

    DEVELOPMENT = "development"
    PRELIMINARY = "preliminary"
    PRODUCTION = "production"
    VALIDATION = "validation"
    DEMO = "demo"


class SimStatus(StrEnum):
    OK = "ok"
    NONCONVERGED = "nonconverged"
    TIMEOUT = "timeout"
    AMBIGUOUS = "ambiguous"
    NO_BRACKET = "no_bracket"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class CouplingQuantity(StrEnum):
    """What the columns of K map polarization changes to (ADR 0003 A1)."""

    CHANNEL_POTENTIAL = "channel_potential"
    THRESHOLD_VOLTAGE = "threshold_voltage"


class TransistorPolarity(StrEnum):
    N = "n"
    P = "p"


class StopReason(StrEnum):
    SUCCESS = "success"
    PULSE_LIMIT = "pulse_limit"
    EXPOSURE_LIMIT = "exposure_limit"
    SATURATION = "saturation"
    NO_IMPROVEMENT = "no_improvement"
    MEASUREMENT_INVALID = "measurement_invalid"
    VERIFY_FAILED = "verify_failed"
    SIM_FAILURE = "sim_failure"


# ---------------------------------------------------------------- helpers


def _set(obj: object, name: str, value: object) -> None:
    object.__setattr__(obj, name, value)


def _readonly(a: npt.ArrayLike, dtype: npt.DTypeLike | None = None) -> Any:
    """Copy ``a`` and make the copy read-only (the caller's array is untouched)."""
    out = np.array(a, dtype=dtype, copy=True)
    out.setflags(write=False)
    return out


def _proxy[K, V](m: Mapping[K, V]) -> Mapping[K, V]:
    return MappingProxyType(dict(m))


def _array_proxy(m: Mapping[str, npt.ArrayLike]) -> Mapping[str, FloatArray]:
    return MappingProxyType({k: _readonly(v, np.float64) for k, v in m.items()})


def require_unique_electrodes(states: tuple[PolarizationState, ...]) -> None:
    """Reject a polarization collection with duplicate ``electrode_id`` (ADR 0002 item 1)."""
    ids = [s.electrode_id for s in states]
    if len(set(ids)) != len(ids):
        raise ValueError(f"electrode_id values must be unique, got {ids}")


def _int_array(a: npt.ArrayLike, name: str) -> Any:
    """Read-only copy of an integer-typed array; floats and bools are rejected, not cast."""
    arr = np.asarray(a)
    if arr.dtype.kind not in "iu":
        raise ValueError(f"{name} must have an integer dtype, got {arr.dtype}")
    return _readonly(arr)


def _finite(x: float, name: str) -> None:
    if not math.isfinite(x):
        raise ValueError(f"{name} must be finite, got {x!r}")


# ---------------------------------------------------------------- device / field


@dataclass(frozen=True, eq=False)
class Geometry:
    """Region-tagged 2D cross-section mesh.

    coords_m: (n_nodes, 2) in (x, y) order, metres; frame named in ``coordinate_frame``.
    region_ids: (n_cells,) integer region tag per cell.
    materials: region id -> material id (e.g. "Si", "HZO", "SiO2").
    terminals: terminal tag (e.g. "logic_gate", "trim_n") -> node indices.
    electrode_regions: electrode id -> region ids of its ferroelectric segment(s).
    """

    device_id: str
    coords_m: FloatArray
    cells: IntArray
    region_ids: IntArray
    materials: Mapping[int, str]
    terminals: Mapping[str, IntArray]
    coordinate_frame: str = "x: width, y: stack height; transport out of plane"
    electrode_regions: Mapping[str, tuple[int, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        coords = _readonly(self.coords_m, np.float64)
        cells = _int_array(self.cells, "cells")
        region_ids = _int_array(self.region_ids, "region_ids")
        if coords.ndim != 2 or coords.shape[1] != 2:
            raise ValueError(f"coords_m must have shape (n_nodes, 2), got {coords.shape}")
        if cells.ndim != 2:
            raise ValueError(f"cells must be 2-D (n_cells, nodes_per_cell), got {cells.shape}")
        if region_ids.shape != (cells.shape[0],):
            raise ValueError("region_ids must have shape (n_cells,)")
        known = set(np.unique(region_ids).tolist())
        for eid, regions in self.electrode_regions.items():
            if not set(regions) <= known:
                raise ValueError(f"electrode_regions[{eid!r}] names regions absent from region_ids")
        _set(self, "coords_m", coords)
        _set(self, "cells", cells)
        _set(self, "region_ids", region_ids)
        _set(self, "materials", _proxy(self.materials))
        _set(
            self,
            "terminals",
            MappingProxyType(
                {k: _int_array(v, f"terminal {k!r}") for k, v in self.terminals.items()}
            ),
        )
        _set(
            self,
            "electrode_regions",
            MappingProxyType({k: tuple(v) for k, v in self.electrode_regions.items()}),
        )


@dataclass(frozen=True)
class Bias:
    """Dirichlet terminal voltages, V, keyed by terminal tag. Temperature has no default."""

    terminal_V: Mapping[str, float]
    temperature_K: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.temperature_K) and self.temperature_K > 0.0):
            raise ValueError("Bias.temperature_K must be finite and > 0")
        _set(self, "terminal_V", _proxy(self.terminal_V))


@dataclass(frozen=True, eq=False)
class PolarizationState:
    """Retained, self-contained ferroelectric state for one electrode segment.

    ``P_C_per_m2`` > 0 means polarization along n_tc (film -> channel).
    ``model_id`` names the model only; the population identity is ``population_sha256``.
    ``model_state`` carries any further model-specific state, explicitly serialized.
    """

    electrode_id: str
    model_id: str
    population_sha256: str
    domain_state: npt.NDArray[np.int8]  # s_i in {-1, +1}
    domain_weight: FloatArray  # w_i >= 0, sum == 1
    P_C_per_m2: float
    last_update_s: float
    pulse_count: int
    model_state: Mapping[str, npt.NDArray[np.generic]]

    def __post_init__(self) -> None:
        if not _SHA256_RE.match(self.population_sha256):
            raise ValueError("population_sha256 must be a 64-char lowercase hex digest")
        raw = np.asarray(self.domain_state)
        if raw.dtype.kind not in "iu":
            raise ValueError(f"domain_state must have an integer dtype, got {raw.dtype}")
        if not np.all((raw == 1) | (raw == -1)):
            raise ValueError("domain_state entries must be -1 or +1")
        s = _readonly(raw, np.int8)
        w = _readonly(self.domain_weight, np.float64)
        if s.ndim != 1 or s.size == 0 or w.shape != s.shape:
            raise ValueError("domain_state and domain_weight must be equal-length 1-D, non-empty")
        if not np.all(np.isfinite(w)) or np.any(w < 0.0):
            raise ValueError("domain_weight must be finite and nonnegative")
        if abs(math.fsum(w.tolist()) - 1.0) > _WEIGHT_SUM_TOL:
            raise ValueError("domain_weight must sum to 1")
        _finite(self.P_C_per_m2, "P_C_per_m2")
        _finite(self.last_update_s, "last_update_s")
        if self.pulse_count < 0:
            raise ValueError("pulse_count must be >= 0")
        _set(self, "domain_state", s)
        _set(self, "domain_weight", w)
        _set(
            self,
            "model_state",
            MappingProxyType({k: _readonly(v) for k, v in self.model_state.items()}),
        )


@dataclass(frozen=True)
class MeshConvergence:
    """Mesh-convergence evidence for a quantity (ADR 0003 A18; cf. ``GridConvergence``).

    ``gci_fine_max`` is the largest absolute fine-grid GCI over the quantities named in
    ``quantity`` (joined by '+', e.g. K and alpha_g), each divided by its own largest fine-mesh
    magnitude, so small off-diagonal entries cannot dominate. It is
    defined only when the sequence is ``asymptotic``. ``limit`` comes from the experiment
    config, never from code. The study runs in L3 (see ``FieldResult``).
    """

    quantity: str
    levels: int
    refinement_ratio: float
    monotone: bool
    asymptotic: bool
    gci_fine_max: float | None
    limit: float

    def __post_init__(self) -> None:
        if not self.quantity:
            raise ValueError("MeshConvergence.quantity must be non-empty")
        if isinstance(self.levels, bool) or self.levels < 3:
            raise ValueError("MeshConvergence.levels must be an integer >= 3")
        if not (math.isfinite(self.refinement_ratio) and self.refinement_ratio > 1.0):
            raise ValueError("refinement_ratio must be finite and > 1")
        if not (math.isfinite(self.limit) and self.limit > 0.0):
            raise ValueError("limit must be finite and > 0")
        if self.asymptotic and not self.monotone:
            raise ValueError("an asymptotic sequence is monotone")
        if self.gci_fine_max is not None:
            if not self.asymptotic:
                raise ValueError("gci_fine_max is None unless the sequence is asymptotic")
            if not (math.isfinite(self.gci_fine_max) and self.gci_fine_max >= 0.0):
                raise ValueError("gci_fine_max must be finite and >= 0")

    @property
    def passed(self) -> bool:
        return self.asymptotic and self.gci_fine_max is not None and self.gci_fine_max <= self.limit


@dataclass(frozen=True, eq=False)
class FieldResult:
    """Electrostatic solution plus optional labeled coupling matrix.

    ``K_V_m2_per_C`` has shape ``(len(K_rows), len(K_columns))`` with rows ("n", "p") and
    columns electrode ids. Delta y = K * delta P, y per ``K_quantity``; column sign is
    P . n_tc with n_tc pointing from film to channel. ``K_*`` is None when coupling was not
    requested or could not be produced; ``coupling_status`` None means not requested.

    K is present if and only if ``coupling_status`` is OK, and then ``status`` is OK too and
    ``K_convergence`` is present and ``passed`` (ADR 0003 A18). A K that failed or never had
    its mesh convergence checked is ``coupling_status`` NONCONVERGED (or FAILED/UNAVAILABLE)
    with K None; ``K_convergence`` may then carry the failure evidence, never passing evidence.
    ``phi_V`` and ``E_V_per_m`` are None exactly when ``status`` is not OK (v0.1.1; a failed
    result is null with a status, never zeros), and terminal charges are then empty.
    A backend ``solve`` on one geometry never returns K. L3 runs the mesh study (at least
    three refinement levels from the device mesh builder, the finest being the production
    mesh) and assembles the validated result: the fine-level K plus ``MeshConvergence``.
    An unconverged K may be kept only as an L3 diagnostic artifact (``validated: false``).
    The SVD diagnostics are taken in channel space: ``K_singular_values`` has one entry
    per row, zero-padded and descending, so a single shared control (V2, 2 x 1) has
    sigma_2 = 0, rank 1 and ``K_condition_number`` = ``inf``. ``inf`` holds exactly when
    ``K_rank < len(K_rows)``. A K from an unconverged mesh is deliberately not representable
    as OK. An unconverged K is never placed in a ``FieldResult``; L3 may keep it as a diagnostic
    artifact in the run directory, labeled ``validated: false``. Compact, circuit and
    calibration code consume only ``FieldResult`` and cannot read run-directory files
    (ADR 0004 section 1), so they cannot consume it.
    """

    phi_V: FloatArray | None  # (n_nodes,); None iff status is not OK (v0.1.1)
    E_V_per_m: FloatArray | None  # (n_cells, 2); None iff status is not OK (v0.1.1)
    terminal_charge_C_per_m: Mapping[str, float]
    K_V_m2_per_C: FloatArray | None
    residuals: Mapping[str, float]
    model_level: ModelLevel
    status: SimStatus = SimStatus.OK
    K_rows: tuple[str, ...] = ()
    K_columns: tuple[str, ...] = ()
    K_quantity: CouplingQuantity | None = None
    K_metric: str | None = None  # e.g. "M1_area_mean_phi"
    alpha_g: FloatArray | None = None  # (len(K_rows),) d(psi)/d(V_g)
    K_singular_values: FloatArray | None = None
    K_rank: int | None = None
    K_condition_number: float | None = None
    coupling_status: SimStatus | None = None
    K_convergence: MeshConvergence | None = None

    def __post_init__(self) -> None:
        _set(self, "status", SimStatus(self.status))
        _set(self, "model_level", ModelLevel(self.model_level))
        if self.coupling_status is not None:
            _set(self, "coupling_status", SimStatus(self.coupling_status))
        if self.K_quantity is not None:
            _set(self, "K_quantity", CouplingQuantity(self.K_quantity))
        if self.status is SimStatus.OK:
            if self.phi_V is None or self.E_V_per_m is None:
                raise ValueError("status OK requires phi_V and E_V_per_m")
            phi = _readonly(self.phi_V, np.float64)
            field_E = _readonly(self.E_V_per_m, np.float64)
            if phi.ndim != 1 or field_E.ndim != 2 or field_E.shape[1] != 2:
                raise ValueError("phi_V must be (n_nodes,) and E_V_per_m (n_cells, 2)")
            if not (np.all(np.isfinite(phi)) and np.all(np.isfinite(field_E))):
                raise ValueError("phi_V and E_V_per_m must be finite when status is OK")
            _set(self, "phi_V", phi)
            _set(self, "E_V_per_m", field_E)
        else:
            if self.phi_V is not None or self.E_V_per_m is not None:
                raise ValueError("phi_V and E_V_per_m must be None when status is not OK")
            if self.terminal_charge_C_per_m:
                raise ValueError("terminal charges must be empty when status is not OK")
        _set(self, "terminal_charge_C_per_m", _proxy(self.terminal_charge_C_per_m))
        _set(self, "residuals", _proxy(self.residuals))
        _set(self, "K_rows", tuple(self.K_rows))
        _set(self, "K_columns", tuple(self.K_columns))
        if len(set(self.K_rows)) != len(self.K_rows) or len(set(self.K_columns)) != len(
            self.K_columns
        ):
            raise ValueError("K_rows and K_columns must be unique")
        extras = (
            self.K_quantity,
            self.K_metric,
            self.alpha_g,
            self.K_singular_values,
            self.K_rank,
            self.K_condition_number,
        )
        if self.K_V_m2_per_C is None:
            if any(e is not None for e in extras) or self.K_rows or self.K_columns:
                raise ValueError("K labels and diagnostics require K_V_m2_per_C")
            if self.coupling_status is SimStatus.OK:
                raise ValueError("coupling_status OK requires K_V_m2_per_C (K present iff OK)")
            if self.K_convergence is not None and self.coupling_status is None:
                raise ValueError("K_convergence evidence requires a coupling_status")
            if self.K_convergence is not None and self.K_convergence.passed:
                raise ValueError("passing K_convergence requires K and coupling_status OK")
            return
        # K present: every check below is in channel space (rows n, p), as in coupling.py.
        if self.coupling_status is not SimStatus.OK:
            raise ValueError("K present requires coupling_status == SimStatus.OK")
        if self.status is not SimStatus.OK:
            raise ValueError("K present requires the field status to be SimStatus.OK")
        if self.K_convergence is None or not self.K_convergence.passed:
            raise ValueError("K present requires K_convergence present and passed")
        if not set(self.K_rows) <= {"n", "p"}:
            raise ValueError("K_rows must be a subset of ('n', 'p')")
        k = _readonly(self.K_V_m2_per_C, np.float64)
        if k.shape != (len(self.K_rows), len(self.K_columns)):
            raise ValueError(
                f"K shape {k.shape} != (len(K_rows), len(K_columns)) = "
                f"({len(self.K_rows)}, {len(self.K_columns)})"
            )
        if not np.all(np.isfinite(k)):
            raise ValueError("K must be finite")
        if self.K_quantity is None or not self.K_metric:
            raise ValueError("K requires K_quantity and K_metric")
        n_rows = len(self.K_rows)
        if self.K_singular_values is None or self.K_rank is None or self.K_condition_number is None:
            raise ValueError("K requires K_singular_values, K_rank and K_condition_number")
        sigma = _readonly(self.K_singular_values, np.float64)
        if sigma.shape != (n_rows,):
            raise ValueError("K_singular_values must have shape (len(K_rows),) (zero-padded)")
        if not np.all(np.isfinite(sigma)) or np.any(sigma < 0.0) or np.any(np.diff(sigma) > 0.0):
            raise ValueError("K_singular_values must be finite, nonnegative and descending")
        if isinstance(self.K_rank, bool) or not 0 <= self.K_rank <= min(k.shape):
            raise ValueError("K_rank must be an integer in [0, min(K.shape)]")
        cond = self.K_condition_number
        if math.isnan(cond) or cond < 1.0:
            raise ValueError("K_condition_number must be >= 1 or inf")
        if math.isinf(cond) != (self.K_rank < n_rows):
            raise ValueError("K_condition_number is inf exactly when K_rank < len(K_rows)")
        if self.alpha_g is not None:
            alpha = _readonly(self.alpha_g, np.float64)
            if alpha.shape != (n_rows,) or not np.all(np.isfinite(alpha)):
                raise ValueError("alpha_g must be finite with shape (len(K_rows),)")
            _set(self, "alpha_g", alpha)
        _set(self, "K_V_m2_per_C", k)
        _set(self, "K_singular_values", sigma)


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

    def __post_init__(self) -> None:
        _finite(self.voltage_V, "Pulse.voltage_V")
        if not (math.isfinite(self.duration_s) and self.duration_s > 0.0):
            raise ValueError("Pulse.duration_s must be finite and > 0")


@dataclass(frozen=True)
class FerroelectricResult:
    """Outcome of a programming step. ``state`` is None unless ``status`` is OK."""

    state: PolarizationState | None
    status: SimStatus
    model_level: ModelLevel
    diagnostics: Mapping[str, float | str] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        _set(self, "status", SimStatus(self.status))
        _set(self, "model_level", ModelLevel(self.model_level))
        if (self.state is None) != (self.status is not SimStatus.OK):
            raise ValueError("FerroelectricResult: state is present exactly when status is OK")
        _set(self, "diagnostics", _proxy(self.diagnostics))


@dataclass(frozen=True)
class DeviceConfig:
    device_id: str  # B0, B1, B2, V1, V2, UB
    config_sha256: str
    parameters: Mapping[str, float]  # resolved SI values

    def __post_init__(self) -> None:
        _set(self, "parameters", _proxy(self.parameters))


@dataclass(frozen=True)
class CompactParams:
    """Compact-model parameters for one transistor.

    ``Vth_V`` is derived: nominal + mismatch + trim (signed). Treating trim as a pure Vth
    shift is an F0/F1 assumption. The three terms are all ``None`` together on failure.
    """

    transistor_id: str
    polarity: TransistorPolarity
    Vth_nominal_V: float | None
    dVth_mismatch_V: float | None
    dVth_trim_V: float | None
    model_card_ref: str
    fitted: Mapping[str, float]
    capacitance_F: float | None
    validity_range: Mapping[str, tuple[float, float]]
    model_level: ModelLevel
    status: SimStatus = SimStatus.OK

    def __post_init__(self) -> None:
        _set(self, "status", SimStatus(self.status))
        _set(self, "model_level", ModelLevel(self.model_level))
        terms = (self.Vth_nominal_V, self.dVth_mismatch_V, self.dVth_trim_V)
        n_none = sum(t is None for t in terms)
        if n_none not in (0, 3):
            raise ValueError("Vth_nominal_V, dVth_mismatch_V and dVth_trim_V are None together")
        if (n_none == 3) == (self.status is SimStatus.OK):
            raise ValueError("Vth terms are present exactly when status is OK")
        for t in terms:
            if t is not None:
                _finite(t, "Vth term")
        _set(self, "polarity", TransistorPolarity(self.polarity))
        _set(self, "fitted", _proxy(self.fitted))
        _set(
            self,
            "validity_range",
            MappingProxyType(
                {k: (float(v[0]), float(v[1])) for k, v in self.validity_range.items()}
            ),
        )

    @property
    def Vth_V(self) -> float | None:
        """Signed threshold voltage, or None on failure."""
        if self.Vth_nominal_V is None or self.dVth_mismatch_V is None or self.dVth_trim_V is None:
            return None
        return self.Vth_nominal_V + self.dVth_mismatch_V + self.dVth_trim_V


# ---------------------------------------------------------------- circuit


@dataclass(frozen=True)
class CircuitConfig:
    circuit_id: str  # transistor_dc, inverter, latch, sense_amp
    VDD_V: float
    VCM_V: float | None
    load_F: float
    temperature_K: float
    transistor_map: Mapping[str, str]  # netlist device name -> transistor_id
    simulator_options: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        _set(self, "transistor_map", _proxy(self.transistor_map))
        _set(self, "simulator_options", _proxy(self.simulator_options))


@dataclass(frozen=True)
class Stimulus:
    dVin_V: float | None
    clock_period_s: float | None
    sample_time_s: float | None
    sources: Mapping[str, str] = field(
        default_factory=lambda: MappingProxyType({})
    )  # name -> SPICE source spec
    noise_seed: int | None = None

    def __post_init__(self) -> None:
        if self.noise_seed is not None and (
            isinstance(self.noise_seed, bool) or self.noise_seed < 0
        ):
            raise ValueError("noise_seed must be a nonnegative integer or None")
        _set(self, "sources", _proxy(self.sources))


@dataclass(frozen=True)
class MetricValue:
    """One measured metric. ``value`` is None unless ``status`` is OK."""

    value: float | None
    status: SimStatus

    def __post_init__(self) -> None:
        _set(self, "status", SimStatus(self.status))
        if isinstance(self.value, bool):
            raise ValueError("MetricValue.value must be a float or None, not a bool")
        if self.status is SimStatus.OK:
            if self.value is None or not math.isfinite(self.value):
                raise ValueError("MetricValue with status OK needs a finite value")
        elif self.value is not None:
            raise ValueError("MetricValue with a non-OK status must have value None")


@dataclass(frozen=True, eq=False)
class CircuitResult:
    """One analysis. ``x_values`` is the independent axis named by ``x_quantity``.

    Metric keys carry an SI unit suffix (``vm_V``, ``tp_s``, ``gain_1``). Log keys are flat
    names from ``LOG_KEYS``; the simulator return code is ``return_code``.
    """

    x_values: FloatArray
    x_quantity: str  # "time_s" | "sweep_V"
    node_V: Mapping[str, FloatArray]
    supply_A: Mapping[str, FloatArray]
    decision: int | None  # +1, -1, or None if ambiguous / timed out
    status: SimStatus
    return_code: int | None
    logs: Mapping[str, str]
    model_level: ModelLevel
    metrics: Mapping[str, MetricValue] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        _set(self, "status", SimStatus(self.status))
        _set(self, "model_level", ModelLevel(self.model_level))
        if self.x_quantity not in X_QUANTITIES:
            raise ValueError(f"x_quantity must be one of {sorted(X_QUANTITIES)}")
        if isinstance(self.decision, bool) or self.decision not in (None, 1, -1):
            raise ValueError("decision must be +1, -1 or None")
        bad_logs = set(self.logs) - LOG_KEYS
        if bad_logs:
            raise ValueError(f"unknown log keys {sorted(bad_logs)}; allowed {sorted(LOG_KEYS)}")
        for key, value in self.metrics.items():
            if not isinstance(value, MetricValue):
                raise TypeError(f"metric {key!r} must be a MetricValue")
            stem, _, unit = key.rpartition("_")
            if not stem or unit not in METRIC_SUFFIXES:
                raise ValueError(
                    f"metric key {key!r} needs an SI suffix from {sorted(METRIC_SUFFIXES)}"
                )
        x = _readonly(self.x_values, np.float64)
        if x.ndim != 1:
            raise ValueError("x_values must be 1-D")
        node = _array_proxy(self.node_V)
        supply = _array_proxy(self.supply_A)
        for name, arr in (*node.items(), *supply.items()):
            if arr.shape != x.shape:
                raise ValueError(f"{name!r} has shape {arr.shape}, expected {x.shape}")
        _set(self, "x_values", x)
        _set(self, "node_V", node)
        _set(self, "supply_A", supply)
        _set(self, "logs", _proxy(self.logs))
        _set(self, "metrics", _proxy(self.metrics))


# ---------------------------------------------------------------- calibration


@dataclass(frozen=True)
class Observation:
    pulse_id: int | None
    time_s: float
    offset_V: float | None  # None when invalid / no bracket
    uncertainty_V: float | None
    status: SimStatus
    detail: str | None = None  # human-only diagnostic; controllers never parse it

    def __post_init__(self) -> None:
        _set(self, "status", SimStatus(self.status))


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

    def __post_init__(self) -> None:
        limits = (self.max_abs_voltage_V, self.max_duration_s, self.max_total_exposure_s)
        for v in (*limits, self.used_exposure_s):
            _finite(v, "budget value")
        if self.max_pulses < 0 or any(v < 0.0 for v in limits):
            raise ValueError("budget limits must be nonnegative")
        if self.used_pulses < 0 or self.used_exposure_s < 0.0:
            raise ValueError("budget usage must be nonnegative")
        if self.used_pulses > self.max_pulses or self.used_exposure_s > self.max_total_exposure_s:
            raise ValueError("budget usage exceeds its limit")


@dataclass(frozen=True)
class ProgrammingAction:
    """Exactly one of a pulse or a stop reason."""

    pulse: Pulse | None
    stop_reason: StopReason | None = None

    def __post_init__(self) -> None:
        if (self.pulse is None) == (self.stop_reason is None):
            raise ValueError("ProgrammingAction needs exactly one of pulse or stop_reason")
        if self.stop_reason is not None:
            _set(self, "stop_reason", StopReason(self.stop_reason))


# ---------------------------------------------------------------- backend protocols


@runtime_checkable
class ElectrostaticsBackend(Protocol):
    """Implementations must call ``require_unique_electrodes(polarization)`` first."""

    def solve(
        self, geometry: Geometry, bias: Bias, polarization: tuple[PolarizationState, ...]
    ) -> FieldResult: ...


@runtime_checkable
class FerroelectricBackend(Protocol):
    def program(
        self,
        state: PolarizationState,
        pulse: Pulse,
        field: LocalField,
        temperature_K: float,
    ) -> FerroelectricResult: ...


@runtime_checkable
class CompactBackend(Protocol):
    """Implementations must call ``require_unique_electrodes(polarization)`` first."""

    def extract(
        self,
        device: DeviceConfig,
        field: FieldResult,
        polarization: tuple[PolarizationState, ...],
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
