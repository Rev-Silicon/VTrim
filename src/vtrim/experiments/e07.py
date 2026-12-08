"""E07 pipeline target: closed-loop trim calibration on the UNVALIDATED F1-informed K -> dVth map.

Labels (carried in every job's ``data`` and, via the registry, in every manifest):
``mapping_status = unvalidated_mapping`` (ADR 0006 route P not passed; re-run E07 after the
Dec 27 route-P check), fidelity F1-informed F0, ``is_fixture`` true, offset readout
``f0_linear_surrogate`` (ngspice is not used; the E06 offset search is not wired here).
Parameters are H-10 PROPOSAL inputs, mostly ``assumed``; outputs are sensitivity-sweep scenario
results, not device predictions and not experiment evidence.

Plant (all of it lives here, outside ``vtrim.calibration``; the controller never sees it):

* latent mismatch ``dVth_mismatch`` ~ N(0, sigma_mm), hidden except in the labelled oracle;
* trim state P_n from a Preisach-style relay population (symmetric thresholds u_i spread
  uniformly over [V_LO, V_HI], d_i = -u_i, no imprint, no device-to-device variability, pulse
  duration criterion NOT modelled: F0). A pulse of voltage v sets s_i = +1 for u_i <= v and
  s_i = -1 for d_i >= v; P = P_MAX * mean(s_i); history and minor loops follow from the relays;
* trim shift ``dVth_trim = K_Vth[n, trim_n] * P`` with K_Vth from
  :func:`vtrim.electrostatics.kvth_mapping.map_polarization_to_vth` (n tier row, trim_n column,
  the other electrode held at P = 0);
* readout ``offset = dVth_mismatch + dVth_trim + noise`` (unity-gain input-referred surrogate,
  Gaussian noise, sigma ``NOISE_FRAC * R``), reported with ``uncertainty_V = sigma``.

Scenario scale: voltages are expressed relative to the trim range ``R = |K_Vth[n,trim_n]| P_MAX``
(the largest |dVth_trim| the actuator can reach), so no absolute offset target is hard-coded.
``SIGMA_MM_FRAC``, ``NOISE_FRAC`` and ``TOL_FRAC`` are assumed scenario inputs.

Gate: the run proceeds only if the mapping reports ``downstream_use_allowed`` True, which needs a
mesh-converged coupling ``FieldResult`` (``assemble_validated_coupling``). Otherwise every job
fails with the case ``refused: downstream_use_not_allowed`` and null metrics (never zero).

Mapping selection (categorical input ``mapping``, declared in ``SWEEPABLE``, default ``auto``;
``vtrim run E07 --set mapping=m1_table``): ``k_map`` is the F1 small-signal
map above; ``m1_table`` is the DEVSIM large-signal constant-psi_eff lookup
(``vtrim.electrostatics.m1_table``, label "F1-informed F0, DEVSIM-derived, unvalidated for
walls"); ``auto`` uses ``m1_table`` only for variants whose geometry class is ``gate_stack`` and
only if the table loads (hash pinned), otherwise ``k_map``. Every variant of this repo (E07's
n-tier trim, V1, V2, B2) is a ``wall`` (configs/devices), outside the M1 scope, so ``auto`` keeps
``k_map`` everywhere; ``m1_table`` forces M1 onto the wall plant as an explicit, labelled what-if
(``m1_table_applied_to_wall_unvalidated``). Forced ``m1_table`` refuses to run if the table does
not load (missing, invalid or hash mismatch). Under M1 the trim polarization amplitude is clamped to
the table grid (+-2 uC/cm^2, the table never extrapolates), dVth_trim = M1(P) is nonlinear and
asymmetric, and the trim range ``R`` is the smaller of the two one-sided reaches. Scenario
voltages, noise and tolerance are fractions of ``R``, so a K-map run is unchanged by the clamp.

Per-sample metric names (SI suffix last): ``converged`` (1.0/0.0), ``pulses``, ``exposure_s``,
``final_offset_V`` (independent verify read after the stop; None if the read is invalid),
``oracle_residual_V`` (labelled UB: uses the hidden mismatch). A sample that does not converge is
listed in ``failed_cases`` with its stop reason; its measured final offset is kept, not zeroed.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from vtrim.calibration.controller import CFISPPConfig, CFISPPController
from vtrim.core.interfaces import (
    Bias,
    Controller,
    FieldResult,
    MeasurementHistory,
    Observation,
    Pulse,
    PulseBudget,
    SimStatus,
    StopReason,
)
from vtrim.device.mesh import RectilinearMesh
from vtrim.electrostatics import m1_table as m1t
from vtrim.electrostatics.backends.f1_fv import F1FiniteVolumeBackend
from vtrim.electrostatics.coupling import extract_coupling
from vtrim.electrostatics.coupling_study import assemble_validated_coupling
from vtrim.electrostatics.kvth_mapping import KVthMappingResult, map_polarization_to_vth
from vtrim.electrostatics.m1_table import DEFAULT_PATH, LoadStatus, M1Load, M1Table, parse_table
from vtrim.execution.executor import TargetOutput
from vtrim.experiments._electrostatics import (
    EPS0 as _EPS0,
)
from vtrim.experiments._electrostatics import (
    EPS_R,
    LEVELS,
    REFINEMENT_RATIO,
    build_mesh,
)
from vtrim.experiments._electrostatics import (
    GCI_LIMIT as GCI_LIMIT,
)
from vtrim.experiments.sweep import resolve_inputs

# Labels recorded in every result.
MAPPING_STATUS = "unvalidated_mapping"
OFFSET_READOUT = "f0_linear_surrogate"
LABELS = {
    "mapping_status": MAPPING_STATUS,
    "fidelity": "F1-informed F0",
    "is_fixture": True,
    "offset_readout": OFFSET_READOUT,
    "parameters": "H-10 proposal inputs (mostly assumed); sensitivity scenario, not a prediction",
    "rerun": "re-run after the Dec 27 route-P check",
}

# Geometry, permittivities and the mesh-study levels live in _electrostatics (shared with E01/E03).

# Trim plant (assumed scenario inputs).
P_MAX_C_PER_M2 = 0.14  # hzo.remanent_polarization (assumed, H-10)
V_LO, V_HI = 1.0, 3.0  # relay switching-voltage span, V (assumed)
N_RELAYS = 400
SIGMA_MM_FRAC = 0.3  # mismatch sigma / R
NOISE_FRAC = 0.005  # readout noise sigma / R
TOL_FRAC = 0.04  # stop tolerance / R (>= 3 sigma noise guard)
# Mapping selection: categorical input ``mapping`` (``--set mapping=...``), default ``auto``.
MAPPING_DEFAULT = "auto"
MAPPING_CHOICES = ("auto", "k_map", "m1_table")
M1_GEOMETRY = "n_top"  # n tier, single film (top and bottom are identical in the table)
M1_LABEL = "F1-informed F0, DEVSIM-derived, unvalidated for walls"
# Geometry class per variant, from configs/devices descriptions ("Ferroelectric wall" for V1/V2;
# B2 "uses the same wall footprint"). M1 covers z-y gate-stack films only (docs G3_SINGLE_FILM.md).
VARIANT_GEOMETRY = {"E07": "wall", "V1": "wall", "V2": "wall", "B2": "wall"}


# Sweepable assumed scenario inputs (key -> SI unit); the defaults are the constants above.
SWEEPABLE: dict[str, str] = {
    "sigma_mm_frac": "1",  # mismatch sigma / R
    "noise_frac": "1",  # readout noise sigma / R; 0 is the deliberate noiseless limit
    "tol_frac": "1",  # stop tolerance / R
    "p_max_C_per_m2": "C/m^2",  # saturation polarization of the relay population
    "mapping": "enum:" + "|".join(MAPPING_CHOICES),  # trim mapping, categorical (docstring)
}
DEFAULTS: dict[str, float] = {
    "sigma_mm_frac": SIGMA_MM_FRAC,
    "noise_frac": NOISE_FRAC,
    "tol_frac": TOL_FRAC,
    "p_max_C_per_m2": P_MAX_C_PER_M2,
}
# Controller and budget (assumed scenario inputs).
V_START, DV_COARSE, DV_MIN, SHRINK, V_MAX = 1.0, 0.25, 0.01, 2.0, 3.5
PULSE_S = 1e-7
BUDGET = PulseBudget(
    max_pulses=60,
    max_abs_voltage_V=V_MAX,
    max_duration_s=PULSE_S,
    max_total_exposure_s=60 * PULSE_S,
)
ELECTRODE = "trim_n"


# ----------------------------------------------------------------------------- mapping


@dataclass(frozen=True)
class MappingBundle:
    mapping: KVthMappingResult
    gci_fine_max: float | None
    converged: bool


def _mesh(sub: int) -> tuple[RectilinearMesh, Any]:
    return build_mesh(sub)


@functools.lru_cache(maxsize=1)
def build_mapping() -> MappingBundle:
    """Mesh study (``LEVELS``), assembled coupling FieldResult, then the K -> dVth map."""
    levels = []
    for sub in LEVELS:
        mesh, eps = _mesh(sub)
        levels.append(extract_coupling(mesh, eps, subdivisions=sub, is_fixture=True))
    mesh, eps = _mesh(LEVELS[-1])
    terminals = dict.fromkeys(mesh.geometry.terminals, 0.0)
    fine = F1FiniteVolumeBackend(
        {m: EPS_R.get(m, 3.9) * _EPS0 for m in mesh.geometry.materials.values()}
    )
    base = fine.solve(mesh.geometry, Bias(terminals, 300.0), ())
    field: FieldResult = assemble_validated_coupling(base, levels, REFINEMENT_RATIO, GCI_LIMIT)
    mapping = map_polarization_to_vth(
        mesh, eps, subdivisions=LEVELS[-1], is_fixture=True, coupling_provenance=field
    )
    conv = field.K_convergence
    return MappingBundle(
        mapping, None if conv is None else conv.gci_fine_max, conv is not None and conv.passed
    )


@dataclass(frozen=True)
class MappingChoice:
    """Which trim mapping a variant uses. ``used`` is k_map, m1_table or refused."""

    option: str
    used: str
    mapping_status: str
    reason: str
    geometry_class: str
    table: M1Table | None = None

    def record(self) -> dict[str, Any]:
        return {
            "option": self.option, "used": self.used, "mapping_status": self.mapping_status,
            "reason": self.reason, "geometry_class": self.geometry_class,
            "m1_table_sha256": None if self.table is None else self.table.content_sha256,
            "m1_label": None if self.table is None else M1_LABEL,
        }  # fmt: skip


def load_m1_table(path: Path | None = None, expected_sha256: str | None = None) -> M1Load:
    """Read the M1 table file and check it (missing, invalid or hash mismatch are statuses)."""
    p = path or DEFAULT_PATH
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return M1Load(LoadStatus.MISSING, f"{p} not found")
    except OSError as exc:
        return M1Load(LoadStatus.INVALID, f"{type(exc).__name__}: {exc}")
    return parse_table(text, expected_sha256)


@functools.lru_cache(maxsize=8)
def _load_cached(path: str | None, pin: str | None) -> M1Load:
    return load_m1_table(None if path is None else Path(path), pin)


def resolve_mapping(
    option: str, variant: str, *, table_path: Path | None = None, table_pin: str | None = None
) -> MappingChoice:
    """Select k_map or m1_table for ``variant`` (see the module docstring)."""
    cls = VARIANT_GEOMETRY.get(variant, "wall")
    if option not in MAPPING_CHOICES:
        return MappingChoice(option, "refused", "refused", f"unknown mapping {option!r}", cls)
    if option == "k_map":
        return MappingChoice(option, "k_map", MAPPING_STATUS, "requested k_map", cls)
    if option == "auto" and cls != "gate_stack":
        why = "wall variant: the M1 table covers z-y gate-stack films only; K-map kept"
        return MappingChoice(option, "k_map", MAPPING_STATUS, why, cls)
    pin = m1t.M1_TABLE_SHA256 if table_pin is None else table_pin  # key includes the pin
    ld = _load_cached(None if table_path is None else str(table_path), pin)
    if ld.status is not LoadStatus.OK:
        why = f"m1_table not loaded ({ld.status.value}: {ld.detail})"
        if option == "auto":
            return MappingChoice(option, "k_map", MAPPING_STATUS, why + "; K-map kept", cls)
        return MappingChoice(option, "refused", "refused", "refused: " + why, cls)
    status = "m1_table_applied_to_wall_unvalidated" if cls == "wall" else "m1_table_gate_stack"
    why = (
        "M1 table on a wall variant: outside the G3 scope, labelled what-if"
        if cls == "wall"
        else ("gate-stack variant: M1 table")
    )
    return MappingChoice(option, "m1_table", status, why, cls, ld.table)


@dataclass(frozen=True)
class PlantModel:
    """Trim law handed to :class:`TrimPlant`: linear K-map or the M1 lookup."""

    k_eff_V_m2_per_C: float
    p_max_C_per_m2: float
    reach_V: float  # R: the trim range all scenario fractions refer to
    dvth_fn: Callable[[float], float] | None
    p_max_requested_C_per_m2: float = P_MAX_C_PER_M2
    reach_plus_V: float | None = None  # |dVth| at +P_MAX (None: linear, equal to R)
    reach_minus_V: float | None = None  # |dVth| at -P_MAX

    @property
    def clamped(self) -> bool:
        return self.p_max_C_per_m2 < self.p_max_requested_C_per_m2

    def record(self) -> dict[str, Any]:
        """Plant bookkeeping for the output (the P clamp and the trim ranges, never silent)."""
        rp = self.reach_V if self.reach_plus_V is None else self.reach_plus_V
        rm = self.reach_V if self.reach_minus_V is None else self.reach_minus_V
        out: dict[str, Any] = {
            "p_max_requested_C_per_m2": self.p_max_requested_C_per_m2,
            "p_max_effective_C_per_m2": self.p_max_C_per_m2,
            "p_max_clamped": self.clamped,
            "R_V": self.reach_V,
            "R_plus_V": rp,
            "R_minus_V": rm,
            "R_definition": "min(R_plus, R_minus); linear K-map: |k| P_max",
        }
        if self.clamped:
            out["note"] = (
                f"P_max clamped {self.p_max_requested_C_per_m2:g} -> {self.p_max_C_per_m2:g} "
                "C/m^2 to the M1 table grid (no extrapolation)"
            )
        return out


def k_map_model(k: float, p_max: float = P_MAX_C_PER_M2) -> PlantModel:
    return PlantModel(k, p_max, abs(k) * p_max, None, p_max)


def m1_model(
    table: M1Table, geometry: str = M1_GEOMETRY, p_max_input: float = P_MAX_C_PER_M2
) -> PlantModel:
    """M1 trim law: P clamped to the table grid, R = the smaller one-sided reach."""
    rng = table.grid_range_C_per_m2(geometry)
    if rng is None:
        raise ValueError(f"geometry {geometry} not in the M1 table")
    p_max = min(p_max_input, -rng[0], rng[1])

    def fn(p: float) -> float:
        r = table.lookup(geometry, p)
        if r.dVth_V is None:
            raise ValueError(f"M1 lookup {r.status.value}: {r.detail}")  # never a default value
        return r.dVth_V

    reach = min(abs(fn(p_max)), abs(fn(-p_max)))
    r_plus, r_minus = abs(fn(p_max)), abs(fn(-p_max))
    return PlantModel(-reach / p_max, p_max, reach, fn, p_max_input, r_plus, r_minus)  # k_eff<0


# ----------------------------------------------------------------------------- plant


class TrimPlant:
    """Synthetic trim plant. The latent mismatch is private; only ``measure`` exposes data."""

    def __init__(
        self,
        k_n_V_m2_per_C: float,
        mismatch_V: float,
        sigma_V: float,
        seed: int,
        p_max_C_per_m2: float = P_MAX_C_PER_M2,
        *,
        dvth_fn: Callable[[float], float] | None = None,
        reach_V: float | None = None,
    ) -> None:
        self._p_max = p_max_C_per_m2
        self._dvth_fn = dvth_fn  # None: linear K-map, dVth = k P; else M1 lookup dVth(P)
        self._reach_V = abs(k_n_V_m2_per_C) * p_max_C_per_m2 if reach_V is None else reach_V
        self._k = k_n_V_m2_per_C
        self._mismatch_V = mismatch_V  # latent: never passed to a controller
        self._sigma_V = sigma_V
        u = V_LO + (V_HI - V_LO) * (np.arange(N_RELAYS) + 0.5) / N_RELAYS
        self._up, self._down = u, -u
        self._s = np.where(np.arange(N_RELAYS) % 2 == 0, -1, 1).astype(np.int8)  # P(0) ~ 0
        self._noise = np.random.default_rng([seed, 2])
        self.exposure_s = 0.0
        self.n_pulses = 0

    @property
    def P_C_per_m2(self) -> float:
        return float(self._p_max * self._s.mean())

    @property
    def dVth_trim_V(self) -> float:
        if self._dvth_fn is not None:
            return self._dvth_fn(self.P_C_per_m2)
        return self._k * self.P_C_per_m2

    def apply(self, pulse: Pulse) -> None:
        v = pulse.voltage_V
        self._s = np.where(v >= self._up, 1, np.where(v <= self._down, -1, self._s)).astype(np.int8)
        self.exposure_s += pulse.duration_s
        self.n_pulses += 1

    def measure(self, pulse_id: int | None) -> Observation:
        e = self._mismatch_V + self.dVth_trim_V + float(self._noise.normal(0.0, self._sigma_V))
        return Observation(pulse_id, self.exposure_s, e, self._sigma_V, SimStatus.OK)

    def oracle_residual_V(self) -> float:
        """Labelled UB: best |offset| a perfect continuous actuator could reach (uses latent)."""
        return max(abs(self._mismatch_V) - self._reach_V, 0.0)


@dataclass(frozen=True)
class CalibrationRun:
    stop_reason: str
    converged: bool
    pulses: int
    exposure_s: float
    final_offset_V: float | None
    history: MeasurementHistory


def calibrate(
    plant: TrimPlant, controller: Controller, budget: PulseBudget, tol_V: float
) -> CalibrationRun:
    """Closed loop: measure, ask the controller, pulse, measure, ... then an independent verify."""
    hist = MeasurementHistory((plant.measure(None),), ())
    reason: str
    while True:
        used = replace(budget, used_pulses=plant.n_pulses, used_exposure_s=plant.exposure_s)
        action = controller.choose(hist, used)
        if action.pulse is None:
            assert action.stop_reason is not None
            reason = action.stop_reason.value
            break
        p = action.pulse
        # the runner, not the controller, is the last line of defence on the budget
        if abs(p.voltage_V) > budget.max_abs_voltage_V or p.duration_s > budget.max_duration_s:
            reason = "budget_violation"
            break
        plant.apply(p)
        hist = MeasurementHistory(
            (*hist.observations, plant.measure(len(hist.pulses))), (*hist.pulses, p)
        )
    verify = plant.measure(None)  # fresh independent read, no active pulse (A-031)
    final = verify.offset_V
    ok = reason == StopReason.SUCCESS.value
    if ok and (final is None or abs(final) > tol_V):
        reason, ok = StopReason.VERIFY_FAILED.value, False
    return CalibrationRun(reason, ok, plant.n_pulses, plant.exposure_s, final, hist)


# ----------------------------------------------------------------------------- target


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    """One Monte Carlo sample; ``seed`` is ``sample_seed(master, index)``.

    ``inputs`` may override the assumed scenario parameters in ``SWEEPABLE`` (SI; dimensionless
    fractions relative to the trim range R) and the categorical ``mapping``; unknown keys raise
    (job FAILED).
    """
    numeric = dict(inputs)
    option = str(numeric.pop("mapping", MAPPING_DEFAULT))
    p = resolve_inputs(
        numeric,
        DEFAULTS,
        positive=("sigma_mm_frac", "tol_frac", "p_max_C_per_m2"),
        bounds={"tol_frac": (0.0, 1.0)},
    )
    choice = resolve_mapping(option, "E07")
    labels = {
        **LABELS,
        "mapping_status": choice.mapping_status,
        "mapping_used": choice.used,
        "mapping_option": option,
    }
    names = (
        "converged", "pulses", "exposure_s", "final_offset_V", "oracle_residual_V",
        "final_offset_over_R",
    )  # fmt: skip
    base: dict[str, Any] = {
        "labels": labels, "inputs": {**p, "mapping": option},
        "mapping_choice": choice.record(),
    }  # fmt: skip
    if choice.used == "refused":
        refused = {**base, "sample": {"stop_reason": "refused"}}
        return TargetOutput(dict.fromkeys(names), {}, (choice.reason,), refused)
    if choice.used == "m1_table":
        assert choice.table is not None
        model = m1_model(choice.table, p_max_input=p["p_max_C_per_m2"])
        base["mapping"] = {"mapping_status": choice.mapping_status, "m1_label": M1_LABEL}
    else:
        bundle = build_mapping()
        m = bundle.mapping
        base["mapping"] = {
            "status": m.status.value,
            "mapping_status": m.mapping_status,
            "downstream_use_allowed": m.downstream_use_allowed,
            "provenance_detail": m.provenance_detail,
            "gci_fine_max": bundle.gci_fine_max,
            "gci_limit": GCI_LIMIT,
            "levels": list(LEVELS),
        }
        if not m.downstream_use_allowed or m.K_Vth_V_m2_per_C is None:
            why = f"refused: downstream_use_not_allowed ({m.status.value}: {m.provenance_detail})"
            return TargetOutput(
                dict.fromkeys(names), {}, (why,), {**base, "sample": {"stop_reason": "refused"}}
            )
        model = k_map_model(float(m.K_Vth_V_m2_per_C[0, 0]), p["p_max_C_per_m2"])
    reach = model.reach_V
    base["mapping_choice"] = {**base["mapping_choice"], "plant": model.record()}
    if model.clamped:
        base["labels"] = {**base["labels"], "p_max_clamp": model.record()["note"]}
    rng = np.random.default_rng([seed, 1])
    mismatch = float(rng.normal(0.0, p["sigma_mm_frac"] * reach))
    plant = TrimPlant(
        model.k_eff_V_m2_per_C, mismatch, p["noise_frac"] * reach, seed, model.p_max_C_per_m2,
        dvth_fn=model.dvth_fn, reach_V=reach,
    )  # fmt: skip
    tol = p["tol_frac"] * reach
    cfg = CFISPPConfig(
        ELECTRODE, tol, V_START, DV_COARSE, SHRINK, DV_MIN, V_MAX, PULSE_S, p["noise_frac"] * reach,
        sens_sign_prior=None,
    )  # fmt: skip
    res = calibrate(plant, CFISPPController(cfg), BUDGET, tol)
    oracle = plant.oracle_residual_V()
    metrics: dict[str, float | None] = {
        "converged": 1.0 if res.converged else 0.0,
        "pulses": float(res.pulses),
        "exposure_s": res.exposure_s,
        "final_offset_V": res.final_offset_V,
        "oracle_residual_V": oracle,
        "final_offset_over_R": None if res.final_offset_V is None else res.final_offset_V / reach,
    }
    sample = {
        "stop_reason": res.stop_reason,
        "converged": res.converged,
        "mapping_used": choice.used,
        "trim_range_V": reach,
        "tolerance_V": tol,
        "tolerance_over_R": tol / reach,
        "latent_mismatch_V_post_hoc_oracle_only": mismatch,
        "pulse_voltages_V": [p.voltage_V for p in res.history.pulses],
        "observed_offsets_V": [o.offset_V for o in res.history.observations],
    }
    failed = () if res.converged else (f"nonconverged: {res.stop_reason}",)
    return TargetOutput(metrics, {}, failed, {**base, "sample": sample})


# ----------------------------------------------------------------------------- aggregate


def _stats(prefix: str, x: Sequence[float]) -> dict[str, float | None]:
    if not x:
        return {f"{prefix}.{k}": None for k in ("mean", "median", "p95", "max")}
    a = np.asarray(x, dtype=float)
    return {
        f"{prefix}.mean": float(a.mean()),
        f"{prefix}.median": float(np.median(a)),
        f"{prefix}.p95": float(np.percentile(a, 95)),
        f"{prefix}.max": float(a.max()),
    }


def aggregate(samples: Sequence[dict[str, Any] | None]) -> dict[str, float | None]:
    """Run-level metrics over ALL requested samples; ``None`` entries are crashed jobs.

    Failures stay in every denominator. ``abs_final_offset_V.*`` covers samples with a valid
    final read (converged or not); ``abs_final_offset_V_converged.*`` only converged samples;
    a crashed or refused sample has no residual and is counted in ``n_no_residual``.
    """
    n = len(samples)
    rows = [s for s in samples if s is not None and "metrics" in s]
    conv = [r for r in rows if r["metrics"].get("converged") == 1.0]
    resid = [
        abs(r["metrics"]["final_offset_V"])
        for r in rows
        if r["metrics"].get("final_offset_V") is not None
    ]
    resid_c = [
        abs(r["metrics"]["final_offset_V"])
        for r in conv
        if r["metrics"].get("final_offset_V") is not None
    ]
    pulses = [r["metrics"]["pulses"] for r in rows if r["metrics"].get("pulses") is not None]
    pulses_c = [r["metrics"]["pulses"] for r in conv if r["metrics"].get("pulses") is not None]
    out: dict[str, float | None] = {
        "n_samples": float(n),
        "n_converged": float(len(conv)),
        "convergence_rate": len(conv) / n if n else None,
        "n_no_residual": float(n - len(resid)),
    }
    out.update(_stats("abs_final_offset_V", resid))
    rr = [
        abs(r["metrics"]["final_offset_over_R"])
        for r in rows
        if r["metrics"].get("final_offset_over_R") is not None
    ]
    out.update(_stats("abs_final_offset_over_R", rr))  # normalized: comparable across mappings
    trs = [r["trim_range_V"] for r in rows if "trim_range_V" in r]
    out["trim_range_V.mean"] = float(np.mean(trs)) if trs else None
    out.update(_stats("abs_final_offset_V_converged", resid_c))
    out.update(_stats("pulses", pulses))
    out.update(_stats("pulses_converged", pulses_c))
    for reason in sorted({r.get("stop_reason", "unknown") for r in rows}):
        out[f"n_stop.{reason}"] = float(sum(1 for r in rows if r.get("stop_reason") == reason))
    out["n_crashed"] = float(sum(1 for s in samples if s is None))
    if math.isnan(sum(v for v in out.values() if v is not None)):  # defensive: never emit NaN
        raise ValueError("NaN in aggregate metrics")
    return out
