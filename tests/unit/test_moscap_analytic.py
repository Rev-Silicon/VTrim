"""Pure-Python checks of the analytic MOS theory (no DEVSIM needed). F0 numerics, fixtures."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "tcad" / "devsim" / "moscap_analytic.py"
_spec = importlib.util.spec_from_file_location("moscap_analytic_t", _PATH)
assert _spec is not None and _spec.loader is not None
ana = importlib.util.module_from_spec(_spec)
sys.modules["moscap_analytic_t"] = ana
_spec.loader.exec_module(ana)

P = ana.MosParams()
N = ana.MosParams(net_doping_m3=+5.0e22, phi_m_V=4.62)  # mirrored n-substrate fixture


@pytest.mark.physics
@pytest.mark.parametrize("ps", [-0.1, 0.1, 0.3, 0.6])
def test_qs_closed_form_matches_ode_integration(ps: float) -> None:
    """Shoot psi'' = -rho/eps from the surface with E_s = -Qs/eps; psi must relax to the bulk
    and the integrated charge must equal Qs (independent of the first-integral algebra)."""
    from scipy.integrate import solve_ivp

    p = P
    qs = ana.qs(ps, p)

    def rho(b: float) -> float:  # b = band bending
        u = b / p.ut
        return ana.Q_C * (p.p0 * (math.exp(-u) - 1) - p.n0 * (math.exp(u) - 1))

    def rhs(_x: float, y: list[float]) -> list[float]:
        return [y[1], -rho(y[0]) / p.eps_si, rho(y[0])]

    # Gauss: eps*b'(0) = Qs (integrate b'' = -rho/eps over x>0 with b'(inf) = 0).
    sol = solve_ivp(rhs, [0, 2.5e-7], [ps, qs / p.eps_si, 0.0], rtol=1e-11, atol=1e-14)
    assert abs(sol.y[0, -1]) < 5e-3  # relaxes to the neutral bulk (a wrong Es would diverge)
    assert sol.y[2, -1] == pytest.approx(qs, rel=1e-3)  # integrated charge equals Qs


@pytest.mark.physics
def test_vg_is_monotone_and_inverts() -> None:
    for p in (P, N):
        grid = [(-0.3 + 0.02 * k) * (1 if p.net_doping_m3 < 0 else -1) for k in range(60)]
        vgs = [ana.vg_of_ps(x, p) for x in grid]
        assert all((b - a) * (grid[1] - grid[0]) > 0 for a, b in zip(vgs, vgs[1:], strict=False))
        assert ana.ps_of_vg(vgs[17], p) == pytest.approx(grid[17], abs=1e-9)


@pytest.mark.physics
def test_flatband_capacitance_and_limits() -> None:
    lam = math.sqrt(P.eps_si * P.ut / (ana.Q_C * (P.p0 + P.n0)))
    assert ana.cs(1e-9, P) == pytest.approx(P.eps_si / lam, rel=1e-6)
    assert ana.c_low_freq(-1.0, P) == pytest.approx(P.cox, rel=1e-3)  # deep accumulation
    assert ana.c_low_freq(1.2, P) == pytest.approx(P.cox, rel=2e-2)  # quasi-static inversion


@pytest.mark.physics
def test_mirror_symmetry_and_signs() -> None:
    assert ana.vth_exact(P) > 0 > ana.vth_exact(N)
    assert ana.vth_exact(N) == pytest.approx(-ana.vth_exact(P), abs=1e-12)
    assert N.vfb == pytest.approx(-P.vfb, abs=1e-12)
    assert ana.qs(0.3, P) == pytest.approx(-ana.qs(-0.3, N), rel=1e-12)
    assert ana.c_low_freq(0.3, P) == pytest.approx(ana.c_low_freq(-0.3, N), rel=1e-12)


@pytest.mark.physics
def test_fixture_labels_and_unresolved_parameters_fail() -> None:
    assert P.is_fixture and P.classification == "assumed"
    with pytest.raises(ValueError):
        ana.MosParams(net_doping_m3=0.0)
