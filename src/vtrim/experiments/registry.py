"""Experiment registry E01-E10 (spec section 9)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from vtrim.core.results import Fidelity
from vtrim.experiments import e01, e03, e07


@dataclass(frozen=True)
class ExperimentSpec:
    experiment_id: str
    title: str
    required_evidence: str
    owner: str
    target: str | None = None  # "module:function" pipeline entry; None = not implemented
    # Labels applied to every manifest of this experiment from the start (all outcomes).
    model_fidelity: Fidelity = Fidelity.F0_SURROGATE
    is_fixture: bool = False
    notes: tuple[str, ...] = ()  # recorded in manifest.warnings
    # Optional "module:function" run-level reducer over per-sample records (None = crashed job).
    aggregate: str | None = None
    # Parameters a run may override (``vtrim run --set/--sweep``): key -> SI unit ("1" = none).
    sweepable: Mapping[str, str] = field(default_factory=dict)


EXPERIMENTS: dict[str, ExperimentSpec] = {
    e.experiment_id: e
    for e in [
        ExperimentSpec(
            "E01",
            "Geometry and electrostatics",
            "Analytic benchmarks, field maps, coupling vs mesh / dimensions",
            "A",
            "vtrim.experiments.e01:run",
            model_fidelity=Fidelity.F1_ELECTROSTATIC,
            is_fixture=True,
            notes=(
                "E01 is an F1 fixture: H-10 V1 geometry, assumed relative permittivities; gate "
                "capacitance and field from a 3-level mesh study; no analytic benchmark here "
                "(see tests); not experiment evidence",
            ),
            sweepable=e01.SWEEPABLE,
        ),
        ExperimentSpec(
            "E02", "FE model", "Major/minor loops, pulse state trace, parameter source", "B"
        ),
        ExperimentSpec(
            "E03",
            "Threshold/coupling",
            "K matrix, signed shifts, range, screening sensitivity",
            "A+C",
            "vtrim.experiments.e03:run",
            model_fidelity=Fidelity.F1_ELECTROSTATIC,
            is_fixture=True,
            notes=(
                "E03 is an F1 fixture: K matrix gated by a mesh-convergence GCI check; assumed "
                "permittivities; K to dVth map is unvalidated_mapping (ADR 0006 route P "
                "pending); not experiment evidence",
            ),
            sweepable=e03.SWEEPABLE,
        ),
        ExperimentSpec(
            "E04",
            "Transistor characterization",
            "Id-Vg / Id-Vd, extraction criterion and fit error",
            "C",
        ),
        ExperimentSpec("E05", "Inverter", "VTC, switching delay, energy, B0/B1 penalty", "C"),
        ExperimentSpec(
            "E06",
            "Sense amplifier",
            "Reference waveforms and offset search validation",
            "C",
            "vtrim.experiments.e06:run",
            is_fixture=True,
            notes=(
                "E06 is an F0 fixture: synthetic level-1 cards, assumed StrongARM topology "
                "(pending H-08) and assumed sizing, load and internal capacitance (A-059); "
                "not experiment evidence",
            ),
        ),
        ExperimentSpec(
            "E07",
            "Calibration",
            "Pulse history, measured residual, failure reasons",
            "D",
            "vtrim.experiments.e07:run",
            is_fixture=True,
            notes=(
                "E07 mapping_status: unvalidated_mapping (K to dVth map not validated; ADR 0006 "
                "route P pending); re-run after the Dec 27 route-P check",
                "E07 fidelity is F1-informed F0: synthetic hysteron trim plant, F0 linear "
                "surrogate offset readout (no ngspice), H-10 proposal inputs (mostly assumed); "
                "sensitivity scenario, not a device prediction and not experiment evidence",
            ),
            aggregate="vtrim.experiments.e07:aggregate",
            sweepable=e07.SWEEPABLE,
        ),
        ExperimentSpec(
            "E08",
            "Paired Monte Carlo",
            "Before/after distributions, confidence intervals, failure rate",
            "E",
        ),
        ExperimentSpec(
            "E09",
            "Reliability sensitivity",
            "Drift, temperature, disturb, endurance scenarios",
            "B",
        ),
        ExperimentSpec(
            "E10", "Baseline comparison", "B0/B1/B2/V1/V2/oracle, metrics and tradeoffs", "E"
        ),
    ]
}
