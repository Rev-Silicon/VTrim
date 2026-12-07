"""Independent analytical fixtures, with SI inputs and JSON output."""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import acosh, copysign, cosh, exp, expm1, isfinite, log, sqrt
from typing import Literal

Q_C = 1.602176634e-19
KB_J_PER_K = 1.380649e-23
EPS0_F_PER_M = 8.8541878188e-12
KELVIN = 300.0
UT_V = KB_J_PER_K * KELVIN / Q_C
EPS_SI = 11.7 * EPS0_F_PER_M
COX = 3.9 * EPS0_F_PER_M / 4e-9


def reduced_exponential(x: float) -> float:
    return x * x * (0.5 + x / 6.0 + x * x / 24.0) if abs(x) < 1e-4 else expm1(x) - x


def mos_charge(psi_V: float, p0_per_m3: float, n0_per_m3: float) -> float:
    """Exact semi-infinite Boltzmann MOS surface charge per area (p-type body)."""
    u = psi_V / UT_V
    integral = p0_per_m3 * reduced_exponential(-u) + n0_per_m3 * reduced_exponential(u)
    return -copysign(sqrt(2.0 * EPS_SI * Q_C * UT_V * integral), psi_V)


def long_id(vgs: float, vds: float, vt: float, mu: float, polarity: Literal[1, -1]) -> float:
    """Strong inversion gradual-channel reference, with W/L = 2 and zero body bias."""
    if polarity * vds < 0:
        raise ValueError("reverse drain bias is outside the fixture")
    overdrive = max(0.0, polarity * (vgs - vt))
    channel_drop = min(polarity * vds, overdrive)
    return polarity * (2.0 * mu * COX) * channel_drop * (overdrive - channel_drop / 2)


@dataclass(frozen=True)
class Threshold:
    voltage_V: float | None
    status: Literal["ok", "no_bracket", "ambiguous", "failed"]


def threshold(
    sweep: list[tuple[float, float]], target_A: float, polarity: Literal[1, -1]
) -> Threshold:
    """Interpolate a unique signed gate voltage in log(|Id|); input is signed Id."""
    if (
        target_A <= 0
        or not isfinite(target_A)
        or len(sweep) < 2
        or any(polarity * i <= 0 or not isfinite(v) or not isfinite(i) for v, i in sweep)
    ):
        return Threshold(None, "failed")
    points = sorted((polarity * v, log(abs(i))) for v, i in sweep)
    target = log(target_A)
    if any(v1 == v2 for (v1, _), (v2, _) in zip(points, points[1:], strict=False)):
        return Threshold(None, "ambiguous")
    if any(i1 >= i2 for (_, i1), (_, i2) in zip(points, points[1:], strict=False)):
        return Threshold(None, "ambiguous")
    if not points[0][1] <= target <= points[-1][1]:
        return Threshold(None, "no_bracket")
    for (v1, i1), (v2, i2) in zip(points, points[1:], strict=False):
        if i1 <= target <= i2:
            return Threshold(polarity * (v1 + (v2 - v1) * (target - i1) / (i2 - i1)), "ok")
    raise ArithmeticError("validated monotone bracket lost its crossing")


def finite_slab_ratio(thickness_over_debye: float, intervals: int) -> float:
    """Discrete center/surface ratio of a screened slab with equal face biases."""
    if intervals < 2 or intervals % 2 or thickness_over_debye <= 0:
        raise ValueError("provide an even grid and a positive thickness")
    theta = acosh(1 + 0.5 * (thickness_over_debye / intervals) ** 2)
    return 1 / cosh(intervals * theta / 2)


def film_displacement(clamp_V: float, polarization: float) -> tuple[float, float, float]:
    """Metal/FE/passive/metal stack. Return D and fields in FE and passive."""
    film_m, gap_m = 10e-9, 2e-9
    eps_fe, eps_gap = 30 * EPS0_F_PER_M, 3.9 * EPS0_F_PER_M
    displacement = (clamp_V + polarization * film_m / eps_fe) / (film_m / eps_fe + gap_m / eps_gap)
    return displacement, (displacement - polarization) / eps_fe, displacement / eps_gap


def reference() -> dict[str, object]:
    p0, n0 = 1e23, 1e9  # neutral bulk Boltzmann concentrations per m^3
    phi_f = UT_V / 2 * log(p0 / n0)
    mos = []
    for psi in (-0.10, 0.0, 0.20, 2 * phi_f, 0.90):
        qs = mos_charge(psi, p0, n0)
        mos.append({"psi_V": psi, "Vg_minus_Vfb_V": psi - qs / COX, "Qs_C_per_m2": qs})
    debye = sqrt(EPS_SI * UT_V / (Q_C * (p0 + n0)))
    ratio = 6.0
    exact = 1 / cosh(ratio / 2)
    sampled = [finite_slab_ratio(ratio, n) for n in (8, 16, 32)]
    coarse_delta, fine_delta = sampled[0] - sampled[1], sampled[1] - sampled[2]
    order = log(coarse_delta / fine_delta, 2)
    gci = 1.25 * abs(fine_delta) / (abs(sampled[-1]) * (2**order - 1))
    polar_states = []
    for polarization in (-0.01, 0.0, 0.01):
        disp, ef, ei = film_displacement(0.0, polarization)
        polar_states.append(
            {
                "P_C_per_m2": polarization,
                "Qtrim_per_area": disp,
                "Qopposite_per_area": -disp,
                "E_fe_V_per_m": ef,
                "E_passive_V_per_m": ei,
            }
        )
    iv = {}
    extracted = {}
    cases: tuple[tuple[Literal[1, -1], str, float, float], ...] = (
        (1, "n", 0.35, 0.05),
        (-1, "p", -0.37, 0.02),
    )
    for s, label, vt, mu in cases:
        iv[label] = {
            "idvg": [
                [s * vg, s * vd, long_id(s * vg, s * vd, vt, mu, s)]
                for vd in (0.025, 0.35)
                for vg in (0.25, 0.40, 0.55, 0.70)
            ],
            "idvd": [
                [s * vg, s * vd, long_id(s * vg, s * vd, vt, mu, s)]
                for vg in (0.45, 0.60)
                for vd in (0.0, 0.025, 0.1, 0.25, 0.40)
            ],
        }
        target, ideality = 1e-8, 1.2
        sweep = [
            (vt + s * dv, s * target * exp(dv / (ideality * UT_V)))
            for dv in (-0.041, -0.007, 0.009, 0.026)
        ]
        result = threshold(sweep, target, s)
        extracted[label] = {
            "expected_V": vt,
            "voltage_V": result.voltage_V,
            "status": result.status,
        }
    return {
        "is_fixture": True,
        "classification": "assumed",
        "mos_model_level": "F1 analytical mobile-charge reference",
        "iv_model_level": "F0 analytical long-channel reference",
        "cox_F_per_m2": COX,
        "temperature_K": KELVIN,
        "mos": mos,
        "flatband_capacitance_F_per_m2": 1 / (1 / COX + debye / EPS_SI),
        "screening": {
            "debye_length_m": debye,
            "exact_ratio": exact,
            "intervals": [8, 16, 32],
            "center_ratios": sampled,
            "observed_order": order,
            "fine_gci": gci,
        },
        "polarized_stack": polar_states,
        "iv": iv,
        "threshold": extracted,
        "ohmic_current_density_A_per_m2": Q_C * 0.05 * p0 * 0.025 / 1e-6,
    }


if __name__ == "__main__":
    print(json.dumps(reference(), indent=2, allow_nan=False))
