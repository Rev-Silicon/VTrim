"""Long-channel double-gate thin-body MOSFET reference (gradual channel approximation). SI units.

Fidelity: F0 numerical reference. Every parameter in `MosfetParams` is a synthetic, assumed fixture
(`is_fixture`, `classification: assumed`); none is a measured or literature value.

Model (re-derived; see docs/software/DEVSIM_MOSFET_ZY.md)
  - Symmetric double gate, body thickness t_si, gate oxide t_ox on each side. y runs from the body
    centre (y = 0, symmetry plane, dpsi/dy = 0) to the Si/oxide interface (y = h = t_si/2).
  - psi is the electrostatic potential relative to the intrinsic level and to the source Fermi
    level (same frame as moscap_analytic.py). n-device: electron quasi-Fermi potential V(z) runs
    from 0 (source) to Vds (drain); hole quasi-Fermi potential is 0 (floating body, no hole
    current, no generation).  n = ni exp((psi - V)/Ut), p = ni exp(-psi/Ut).
  - Vertical Poisson, d/dy(eps dpsi/dy) = -q (p - n + C), C = Nd - Na, has the first integral
        (eps/2) (dpsi/dy)^2 = F(psi) = q [ Ut n_c expm1(D/Ut) + Ut p_c expm1(-D/Ut) - C D ],
    D = psi - psi_c, n_c, p_c the centre densities. Distance from the centre: y = int dpsi/psi'.
  - Gate relation (D continuity at the interface, no interface charge):
        Vg - (phi_m - phi_i) = psi_s + (eps_si/eps_ox) t_ox psi'(h).
  - Inversion charge per unit width (both halves): Qn = 2 q int_0^h n dy.
  - Gradual channel approximation with constant mobility, no recombination:
        Id = (mu / L) int_0^Vds Qn(Vg, V) dV      [A per metre of width, drift and diffusion].
  Sources: Y. Taur and T. H. Ning, Fundamentals of Modern VLSI Devices, 2nd ed., ch. 3 (Pao-Sah
  integral, GCA) and ch. 5 (double-gate MOSFET), and the textbook thin-body double-gate surface
  potential formulation; S. M. Sze and K. K. Ng, Physics of Semiconductor Devices, 3rd ed., sec.
  6.2 (current in the gradual channel approximation). Independent cross-check of the style of
  reference (read-only, not copied): research/notebooks/transport_reference.py and
  research/TRANSPORT_BENCHMARKS.md on branch test/transport-reference-benchmarks.
  Validity: L >> natural length lambda = sqrt(eps_si t_si t_ox / (2 eps_ox) (1 + eps_ox t_si /
  (4 eps_si t_ox))) so lateral (z) field variation is negligible; classical (no quantum
  confinement); Boltzmann statistics; constant mobility; no velocity saturation.
  Ideal subthreshold swing of the thin-body double gate with a (nearly) fully depleted body:
  SS = (kT/q) ln10 (1 + C_dep/C_ox) with C_dep -> 0, i.e. 59.6 mV/dec at 300 K; `ss_exact`
  evaluates the full model.
  p-device: exact mirror, Id_p(Vg, Vd) = -Id_n(-Vg, -Vd) for the mirrored parameter set.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.integrate import quad
from scipy.optimize import brentq

Q_C = 1.602176634e-19
KB_J_PER_K = 1.380649e-23
EPS0_F_PER_M = 8.8541878128e-12

_GL_X, _GL_W = np.polynomial.legendre.leggauss(64)
_GL_X = 0.5 * (_GL_X + 1.0)  # nodes on (0, 1)
_GL_W = 0.5 * _GL_W


@dataclass(frozen=True)
class MosfetParams:
    """Synthetic fixture parameters (SI). Not device data. Polarity +1 = n-MOSFET."""

    polarity: int = 1
    temperature_K: float = 300.0
    L_g_m: float = 3.0e-7
    L_sd_m: float = 6.0e-8
    t_si_m: float = 1.0e-8
    t_ox_m: float = 1.5e-9
    eps_r_si: float = 11.7
    eps_r_ox: float = 3.9
    body_doping_m3: float = 1.0e21  # |Na| (n-device) or |Nd| (p-device)
    sd_doping_m3: float = 1.0e26
    sd_junction_width_m: float = 1.0e-9
    ni_m3: float = 1.0e16
    mu_channel_m2_Vs: float = 0.05  # majority-channel carrier (electron in the n-device)
    mu_minority_m2_Vs: float = 0.02
    phi_m_V: float = 4.6
    phi_i_V: float = 4.61
    dphi_gate_V: float = 0.0  # route O gate work-function offset (added to phi_m)
    srh_tau_s: float | None = None
    is_fixture: bool = True
    classification: str = "assumed"

    def __post_init__(self) -> None:
        if self.polarity not in (1, -1):
            raise ValueError("polarity must be +1 or -1")
        for name in ("L_g_m", "t_si_m", "t_ox_m", "body_doping_m3", "ni_m3", "temperature_K"):
            if getattr(self, name) <= 0:
                raise ValueError(f"unresolved MOSFET parameter {name}")

    @property
    def ut(self) -> float:
        return KB_J_PER_K * self.temperature_K / Q_C

    @property
    def net_body_m3(self) -> float:
        """Nd - Na in the body: negative for the n-device."""
        return -self.polarity * self.body_doping_m3

    @property
    def gate_shift_V(self) -> float:
        return self.phi_m_V + self.dphi_gate_V - self.phi_i_V

    def mirrored(self) -> MosfetParams:
        """The p-device exactly mirroring this n-device (potential, doping, mobilities flip)."""
        if self.polarity != 1:
            raise ValueError("mirror an n-device")
        from dataclasses import replace

        return replace(
            self,
            polarity=-1,
            phi_m_V=2.0 * self.phi_i_V - self.phi_m_V,
            dphi_gate_V=-self.dphi_gate_V,
            mu_channel_m2_Vs=self.mu_channel_m2_Vs,
            mu_minority_m2_Vs=self.mu_minority_m2_Vs,
        )


def natural_length_m(p: MosfetParams) -> float:
    """Double-gate natural length used only to state the long-channel regime (see module doc)."""
    r = p.eps_r_si / p.eps_r_ox
    return math.sqrt(
        0.5 * r * p.t_si_m * p.t_ox_m * (1.0 + p.eps_r_ox * p.t_si_m / (4 * p.eps_r_si * p.t_ox_m))
    )


def ss_ideal_mV_per_dec(p: MosfetParams) -> float:
    """(kT/q) ln10 in mV/dec: the C_dep/C_ox -> 0 limit of the thin-body double gate."""
    return 1.0e3 * p.ut * math.log(10.0)


def cox_per_gate_F_m2(p: MosfetParams) -> float:
    return p.eps_r_ox * EPS0_F_PER_M / p.t_ox_m


def _f_and_y_integrand(psi_c: float, v: float, p: MosfetParams, s: float, u: np.ndarray):
    """First-integral F and dy/du at psi = psi_c + s u^2 for the n-device equations."""
    ut = p.ut
    n_c = p.ni_m3 * math.exp((psi_c - v) / ut)
    p_c = p.ni_m3 * math.exp(-psi_c / ut)
    d = s * u * u
    f = Q_C * (ut * n_c * np.expm1(d / ut) + ut * p_c * np.expm1(-d / ut) - p.net_body_m3 * d)
    eps_si = p.eps_r_si * EPS0_F_PER_M
    f = np.maximum(f, 1e-300)
    dpsi = np.sqrt(2.0 * f / eps_si)  # |dpsi/dy|
    return n_c, f, dpsi


def _s_of_center(psi_c: float, v: float, p: MosfetParams) -> float:
    ut = p.ut
    n_c = p.ni_m3 * math.exp((psi_c - v) / ut)
    p_c = p.ni_m3 * math.exp(-psi_c / ut)
    rho_c = Q_C * (p_c - n_c + p.net_body_m3)
    return 1.0 if rho_c <= 0.0 else -1.0


def _y_of_u(psi_c: float, v: float, p: MosfetParams, s: float, big_u: float) -> float:
    u = big_u * _GL_X
    _, _, dpsi = _f_and_y_integrand(psi_c, v, p, s, u)
    return float(big_u * np.sum(_GL_W * 2.0 * u / dpsi))


def _surface(psi_c: float, v: float, p: MosfetParams) -> tuple[float, float, float]:
    """Return (psi_s, signed psi'(h), Qn per width) for centre potential psi_c, channel bias v."""
    h = 0.5 * p.t_si_m
    s = _s_of_center(psi_c, v, p)
    u_max = math.sqrt(3.0)
    if _y_of_u(psi_c, v, p, s, u_max) < h:
        # centre potential so large that the half-body cannot be spanned within 3 V: unphysical
        # bracket edge, report the edge value (the outer root-finder never selects it)
        big_u = u_max
    else:
        big_u = brentq(
            lambda uu: _y_of_u(psi_c, v, p, s, uu) - h, 1e-12, u_max, xtol=1e-16, rtol=1e-13
        )
    u = big_u * _GL_X
    n_c, f, dpsi = _f_and_y_integrand(psi_c, v, p, s, u)
    d = s * u * u
    n_prof = n_c * np.exp(d / p.ut)
    qn = 2.0 * Q_C * float(big_u * np.sum(_GL_W * n_prof * 2.0 * u / dpsi))
    psi_s = psi_c + s * big_u * big_u
    _, f_s, dpsi_s = _f_and_y_integrand(psi_c, v, p, s, np.array([big_u]))
    return psi_s, s * float(dpsi_s[0]), qn


def _gate_voltage(psi_c: float, v: float, p: MosfetParams) -> float:
    psi_s, dpsi_s, _ = _surface(psi_c, v, p)
    return psi_s + (p.eps_r_si / p.eps_r_ox) * p.t_ox_m * dpsi_s


def inversion_charge(vg: float, v: float, p: MosfetParams) -> float:
    """Qn (C per metre of width, electrons, positive) at gate bias vg, channel potential v."""
    vg_eff = vg - p.gate_shift_V
    psi_c = brentq(lambda pc: _gate_voltage(pc, v, p) - vg_eff, -1.5, 3.0, xtol=1e-14, rtol=1e-13)
    return _surface(psi_c, v, p)[2]


def center_potential(vg: float, v: float, p: MosfetParams) -> float:
    vg_eff = vg - p.gate_shift_V
    return brentq(lambda pc: _gate_voltage(pc, v, p) - vg_eff, -1.5, 3.0, xtol=1e-14, rtol=1e-13)


def id_n(vg: float, vds: float, p: MosfetParams) -> float:
    """Drain current (A per metre of width) of the n-device (polarity +1), GCA, vds >= 0."""
    if p.polarity != 1:
        raise ValueError("id_n expects the n-device")
    if vds == 0.0:
        return 0.0
    sign = 1.0 if vds > 0 else -1.0
    # integrate in v with log-spaced breakpoints: Qn(v) falls like exp(-v/Ut) in subthreshold
    pts = [k * 0.1 * p.ut * 3 for k in range(1, 8)]
    pts = [x for x in pts if x < abs(vds)]
    val, _ = quad(
        lambda v: inversion_charge(vg, sign * v, p),
        0.0,
        abs(vds),
        points=pts or None,
        epsabs=0.0,
        epsrel=1e-9,
        limit=200,
    )
    return sign * p.mu_channel_m2_Vs / p.L_g_m * val


def id_gca(vg: float, vds: float, p: MosfetParams) -> float:
    """Signed drain current into the drain terminal (A/m), n or p device (p by exact mirror)."""
    if p.polarity == 1:
        return id_n(vg, vds, p)
    from dataclasses import replace

    n_dev = replace(
        p,
        polarity=1,
        phi_m_V=2.0 * p.phi_i_V - p.phi_m_V,
        dphi_gate_V=-p.dphi_gate_V,
    )
    return -id_n(-vg, -vds, n_dev)


def ss_exact_mV_per_dec(vg: float, vds: float, p: MosfetParams, dv: float = 5e-3) -> float:
    """Local swing 1/(dlog10 Id/dVg) in mV/dec from the full model (central difference)."""
    hi = abs(id_gca(vg + dv, vds, p))
    lo = abs(id_gca(vg - dv, vds, p))
    return 1.0e3 * 2 * dv / (math.log10(hi) - math.log10(lo))
