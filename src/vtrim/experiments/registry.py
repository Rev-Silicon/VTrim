"""Experiment registry E01-E10 (spec section 9)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from vtrim.core.results import Fidelity
from vtrim.experiments import e01, e02, e03, e04, e05, e07, e08, e09, e10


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
    # Config parameter_ids of assumed inputs, recorded in manifest.parameter_sources.
    parameter_sources: tuple[str, ...] = ()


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
            parameter_sources=(
                "si.relative_permittivity",
                "hfo2.relative_permittivity",
                "sio2.relative_permittivity",
                "hzo.relative_permittivity",
            ),
        ),
        ExperimentSpec(
            "E02",
            "FE model",
            "Major/minor loops, pulse state trace, parameter source",
            "B",
            "vtrim.experiments.e02:run",
            is_fixture=True,
            notes=(
                "E02 is an F0 fixture: relay model on the configured HZO Ec+, Ec-, Ps, thickness "
                "and kinetics sets, all assumed (H-10, Q-FE-05); uniform film field V / t_FE, no "
                "depolarization; not experiment evidence",
                "E02 switching kinetics: sets A (Merz/KAI) and B (inferred NLS form, no "
                "distribution width) are separate scenarios, never mixed; extrapolation flagged",
                "E02 property checks (metrics check.*) fail the job when one fails; a run with a "
                "vacuous check is PARTIAL (not exercised, no verdict); a check that "
                "needs set A is None (unavailable) when only set B is selected",
            ),
            sweepable=e02.SWEEPABLE,
            parameter_sources=(
                "hzo.coercive_field_positive",
                "hzo.coercive_field_negative",
                "hzo.saturation_polarization",
                "hzo.thickness_nominal",
                "hzo.switching_kinetics.alessandri2018_merz.tau_inf",
                "hzo.switching_kinetics.alessandri2018_merz.activation_field",
                "hzo.switching_kinetics.alessandri2018_merz.field_exponent",
                "hzo.switching_kinetics.alessandri2018_merz.stretch_exponent",
                "hzo.switching_kinetics.kondratyuk2022_lorentzian_nls.t_inf",
                "hzo.switching_kinetics.kondratyuk2022_lorentzian_nls.field_scale",
            ),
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
            parameter_sources=(
                "si.relative_permittivity",
                "hfo2.relative_permittivity",
                "sio2.relative_permittivity",
                "hzo.relative_permittivity",
            ),
        ),
        ExperimentSpec(
            "E04",
            "Transistor characterization",
            "Id-Vg / Id-Vd, extraction criterion and fit error",
            "C",
            "vtrim.experiments.e04:run",
            is_fixture=True,
            notes=(
                "E04 label: F1 predictive-PDK card, relative only (ASAP7 RVT FinFET card on "
                "BSIM-CMG 111 OSDI; not CFET, not calibrated, R-09); manifest fidelity is kept "
                "at the lowest rung because the ladder has no compact-card level",
                "E04 trim enters as DELVTRAND (A-065; n: -1, p: +1 V/V, verified, Q-CIR-01) or "
                "mode=series_gate (DC-equivalent only); input card=level1 is the F0 synthetic "
                "reference path (no subthreshold current, no Ioff); not experiment evidence",
            ),
            sweepable=e04.SWEEPABLE,
        ),
        ExperimentSpec(
            "E05",
            "Inverter",
            "VTC, switching delay, energy, B0/B1 penalty",
            "C",
            "vtrim.experiments.e05:run",
            is_fixture=True,
            notes=(
                "E05 label: F1 predictive-PDK card, relative only (ASAP7 RVT FinFET inverter, "
                "BSIM-CMG 111 OSDI; not CFET, not calibrated, R-09)",
                "E05 delay carries the capmod caveat (cards set capmod=0, a 107-only switch; "
                "111 includes accumulation charge; size not quantified): use relative to t=0 only",
                "E05 per-device signed shifts via DELVTRAND (A-065); load is an assumed input "
                "with no default (delays are None without it); B0/B1 penalty not built here",
            ),
            sweepable=e05.SWEEPABLE,
        ),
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
                "E07 mapping option (input `mapping`: auto|k_map|m1_table; default auto): auto "
                "keeps "
                "the K-map for wall variants (all of E07/V1/V2/B2); m1_table forces the DEVSIM M1 "
                "lookup (data/mappings/m1_dvth_table.json; F1-informed F0, DEVSIM-derived, "
                "unvalidated for walls) as a labelled what-if; the mapping used is recorded in "
                "every sample's labels and mapping_choice",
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
            "vtrim.experiments.e08:run",
            is_fixture=True,
            notes=(
                "E08 mapping_status: unvalidated_mapping, inherited from E07 (route P, #52, "
                "did not pass for single-sided films)",
                "E08 V1/V2 inherit the small-signal F1 K-map error (about 13% at +1 uC/cm2 for "
                "single-sided gate-stack films, #52). M1 (#56, #60) covers no variant geometry "
                "(all walls; 3D wall pilot PR #62); reach and tolerance are built from R, so "
                "the mapping rescales the pass/fail threshold itself",
                "E08 mapping option as E07 (`mapping`); V2 is linear with the K-map ratio "
                "k_shared/k_n applied to the M1 leverage under m1_table (no M1 analogue for a "
                "cross-tier shared electrode); the mapping per variant is "
                "recorded in labels.mapping_by_variant",
                "E08 UB is trivially 0 / 100%: |m| > R is a 3.3 sigma event at sigma = 0.3 R and "
                "UB's post value has no read noise; not a result",
                "E08 fidelity is F1-informed F0: paired variants on E07's synthetic trim plant, "
                "F0 linear surrogate offset readout (no ngspice); not a device prediction and "
                "not experiment evidence",
                "E08 mismatch scale is an assumed A_VT scenario (A-036, Q-DEV-01), never a "
                "measured value",
            ),
            aggregate="vtrim.experiments.e08:aggregate",
            sweepable=e08.SWEEPABLE,
        ),
        ExperimentSpec(
            "E09",
            "Reliability sensitivity",
            "Drift, temperature, disturb, endurance scenarios",
            "B",
            "vtrim.experiments.e09:run",
            is_fixture=True,
            notes=(
                "E09 mapping_status: unvalidated_mapping, inherited from E07/E08; scenarios are "
                "assumed sensitivity inputs (A-018), not fitted models; no lifetime claim",
                "E09 retention is a fractional polarization loss; elapsed time is a label, there "
                "is no kinetic law (Q-FE-07)",
                "E09 read disturb is quasi-static unless read_pulse_s, n_reads, kinetics_set are "
                "given: then the time-dependent part runs under the Merz/KAI and/or inferred-form "
                "NLS scenario set (A-062, never mixed, extrapolation flagged); otherwise it is "
                "unavailable (None, not zero)",
                "E09 temperature and endurance scenarios are not implemented",
                "E09 fidelity is F1-informed F0 on E07's synthetic trim plant; not a device "
                "prediction and not experiment evidence",
            ),
            aggregate="vtrim.experiments.e09:aggregate",
            sweepable=e09.SWEEPABLE,
        ),
        ExperimentSpec(
            "E10",
            "Baseline comparison",
            "B0/B1/B2/V1/V2/oracle, metrics and tradeoffs",
            "E",
            "vtrim.experiments.e10:run",
            is_fixture=True,
            notes=(
                "E10 reuses E08's paired draws; mapping_status unvalidated_mapping inherited; "
                "F1-informed F0 fixture, not experiment evidence; NO pass/fail verdict (H-06 "
                "thresholds open; tolerance is E08's assumed TOL_FRAC * R)",
                "E10 iso-offset area uses an ASSUMED Pelgrom form (A-061); programming energy "
                "and area proxy are unavailable (None); programming time needs the explicit "
                "pulse_width_s input",
                "E10 delay, energy, leakage: only with the explicit inv_load_F input, from an "
                "ASAP7 inverter table (F1 predictive-PDK card, relative only; A-065, A-066: "
                "offset mapped to dVth of the NMOS; capmod caveat on delay and energy; "
                "out-of-table offsets are None); None otherwise, with a status label",
            ),
            aggregate="vtrim.experiments.e10:aggregate",
            sweepable=e10.SWEEPABLE,
        ),
    ]
}
