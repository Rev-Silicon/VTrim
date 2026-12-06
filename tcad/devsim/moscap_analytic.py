"""Analytic 1D MOS-capacitor theory (Boltzmann statistics, full ionisation). Pure Python, SI.

Fidelity: F0 numerical reference. Every parameter in `MosParams` is a synthetic, assumed fixture
(`is_fixture`, `classification: assumed`); none is a measured or literature value.

Conventions (one frame for both substrate types)
  - psi(x) is the electrostatic potential referred to the intrinsic (midgap) level Ei and to the
    body Fermi level: psi = (E_F,body - Ei(x)) / q, so n = ni exp(psi/Ut), p = ni exp(-psi/Ut)
    (Boltzmann). The neutral bulk sits at psi_b = Ut ln(n0/ni): negative for p-type, positive for
    n-type.
  - Band bending ps = psi_surface - psi_b. ps > 0 is depletion/inversion for p-type and
    accumulation for n-type.
  - Qs is the semiconductor charge per area (C/m^2). The gate charge is Qg = -Qs (no oxide
    charge, no interface traps).
  - Gate boundary condition: psi_gate = Vg - (phi_m - phi_i), phi_i = chi + Eg/2 (midgap level
    below vacuum, in volts). Vg is the gate-to-body voltage. n-channel device (p substrate):
    Vfb = phi_m - phi_i + psi_b, Vth > 0. Mirror p-channel (n substrate): Vth < 0 (signed).

Derivation sources
  - First integral of the 1D Poisson-Boltzmann equation, surface charge Qs(ps), Cs = -dQs/dps
    and the depletion-approximation Cmin: S. M. Sze and K. K. Ng, Physics of Semiconductor
    Devices, 3rd ed., ch. 4 (eqs. for the surface field and the MOS C-V); Y. Taur and T. H. Ning,
    Fundamentals of Modern VLSI Devices, 2nd ed., sec. 2.2 (surface potential, 2*phi_F threshold,
    Vg - Vfb = ps - Qs/Cox). Re-derived here; the closed form is also cross-checked by direct ODE
    integration in tests/unit/test_moscap_analytic.py.
  - Independent cross-check of the same formulas (read-only, not copied): the analytic fixtures
    in research/notebooks/transport_reference.py and research/TRANSPORT_BENCHMARKS.md on branch
    test/transport-reference-benchmarks.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

Q_C = 1.602176634e-19
KB_J_PER_K = 1.380649e-23
EPS0_F_PER_M = 8.8541878128e-12


@dataclass(frozen=True)
class MosParams:
    """Synthetic fixture parameters (SI). Not device data."""

    temperature_K: float = 300.0
    net_doping_m3: float = -5.0e22  # Nd - Na; negative = p-type substrate
    ni_m3: float = 1.0e16  # assumed intrinsic density (fixture, not a silicon reference value)
    eps_r_si: float = 11.7
    eps_r_ox: float = 3.9
    t_ox_m: float = 5.0e-9
    t_si_m: float = 1.0e-6
    phi_m_V: float = 4.6  # gate work function / q (assumed)
    phi_i_V: float = 4.61  # chi + Eg/2 = 4.05 + 0.56 (assumed affinity and gap)
    is_fixture: bool = True
    classification: str = "assumed"

    def __post_init__(self) -> None:
        if self.net_doping_m3 == 0 or self.ni_m3 <= 0 or self.t_ox_m <= 0 or self.t_si_m <= 0:
            raise ValueError("unresolved MOS parameters")

    @property
    def ut(self) -> float:
        return KB_J_PER_K * self.temperature_K / Q_C

    @property
    def eps_si(self) -> float:
        return self.eps_r_si * EPS0_F_PER_M

    @property
    def cox(self) -> float:
        return self.eps_r_ox * EPS0_F_PER_M / self.t_ox_m

    def _bulk(self) -> tuple[float, float]:
        """(n0, p0) in the neutral bulk (m^-3), exact for full ionisation."""
        half = abs(self.net_doping_m3) / 2
        major = half + math.sqrt(half * half + self.ni_m3**2)
        minor = self.ni_m3**2 / major
        return (major, minor) if self.net_doping_m3 > 0 else (minor, major)

    @property
    def n0(self) -> float:
        return self._bulk()[0]

    @property
    def p0(self) -> float:
        return self._bulk()[1]

    @property
    def psi_bulk(self) -> float:
        """(E_F - Ei)/q in the neutral bulk, V; signed."""
        return self.ut * math.log(self.n0 / self.ni_m3)

    @property
    def phi_f(self) -> float:
        return abs(self.psi_bulk)

    @property
    def vfb(self) -> float:
        return self.phi_m_V - self.phi_i_V + self.psi_bulk


def _g(u: float, p0: float, n0: float) -> float:
    """p0(e^-u + u - 1) + n0(e^u - u - 1), stable near u = 0."""

    def red(x: float) -> float:  # e^x - 1 - x
        if abs(x) < 1e-4:
            return x * x * (0.5 + x / 6 + x * x / 24)
        return math.expm1(x) - x if x < 700.0 else math.inf  # inf only seen in bisection probes

    return p0 * red(-u) + n0 * red(u)


def qs(ps_V: float, p: MosParams) -> float:
    """Semiconductor charge per area (C/m^2) at band bending ps (V); exact PB first integral."""
    u = ps_V / p.ut
    g = _g(u, p.p0, p.n0)
    return -math.copysign(math.sqrt(2 * p.eps_si * Q_C * p.ut * g), ps_V)


def vg_of_ps(ps_V: float, p: MosParams) -> float:
    """Gate voltage that produces band bending ps: Vg = Vfb + ps - Qs/Cox."""
    return p.vfb + ps_V - qs(ps_V, p) / p.cox


def ps_of_vg(vg_V: float, p: MosParams) -> float:
    """Invert `vg_of_ps` by bisection (monotone increasing); ps lies between 0 and Vg - Vfb."""
    d = vg_V - p.vfb
    lo, hi = min(0.0, d), max(0.0, d)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if vg_of_ps(mid, p) < vg_V:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def cs(ps_V: float, p: MosParams) -> float:
    """Semiconductor differential capacitance -dQs/dps (F/m^2)."""
    u = ps_V / p.ut
    g = _g(u, p.p0, p.n0)
    if abs(u) < 1e-6:
        return p.eps_si / math.sqrt(p.eps_si * p.ut / (Q_C * (p.p0 + p.n0)))
    num = p.p0 * (-math.expm1(-u)) + p.n0 * math.expm1(u)
    return p.eps_si * Q_C * num / math.sqrt(2 * p.eps_si * Q_C * p.ut * g) * math.copysign(1, u)


def c_low_freq(ps_V: float, p: MosParams) -> float:
    """Quasi-static (low-frequency) gate capacitance per area: Cox in series with Cs."""
    return 1.0 / (1.0 / p.cox + 1.0 / cs(ps_V, p))


def vth_exact(p: MosParams) -> float:
    """Threshold at ps = -2 psi_b (= 2 phi_F for p-type) using the exact Qs. Signed."""
    return vg_of_ps(-2.0 * p.psi_bulk, p)


def vth_depletion_approx(p: MosParams) -> float:
    """Textbook Vth = Vfb + 2 phi_F + sqrt(2 eps q |N| 2 phi_F)/Cox, sign-mirrored for n-type."""
    sign = 1.0 if p.net_doping_m3 < 0 else -1.0
    q_dep = math.sqrt(2 * p.eps_si * Q_C * abs(p.net_doping_m3) * 2 * p.phi_f)
    return p.vfb + sign * (2 * p.phi_f + q_dep / p.cox)


def cmin_depletion_approx(p: MosParams) -> float:
    """High-frequency Cmin from the depletion approximation, Wmax = sqrt(4 eps phi_F/(q|N|))."""
    w_max = math.sqrt(4 * p.eps_si * p.phi_f / (Q_C * abs(p.net_doping_m3)))
    return 1.0 / (1.0 / p.cox + w_max / p.eps_si)


def c_low_freq_min(p: MosParams, n: int = 4000) -> tuple[float, float]:
    """(Cmin_LF, ps at the minimum): scan of the exact quasi-static curve over the range of
    band bending between flatband and inversion onset, sign-aware."""
    s = -math.copysign(1.0, p.psi_bulk)
    best = (float("inf"), 0.0)
    for k in range(1, n + 1):
        ps = s * (2.2 * p.phi_f) * k / n
        c = c_low_freq(ps, p)
        if c < best[0]:
            best = (c, ps)
    return best
