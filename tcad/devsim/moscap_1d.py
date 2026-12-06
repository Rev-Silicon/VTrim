"""1D MOS capacitor in DEVSIM: equilibrium Poisson with Boltzmann carriers (F0 numerics check).

Layout (x increases from the gate): metal gate contact at x = 0, SiO2 on 0..t_ox, silicon on
t_ox..t_ox+t_si, ohmic body contact at the end. Unknown: Potential = psi, the potential relative
to the intrinsic level and the body Fermi level (see moscap_analytic.py for the conventions).
Equation: d/dx(eps dpsi/dx) = -rho, rho = q (p - n + Nd - Na), n = ni exp(psi/Ut),
p = ni exp(-psi/Ut). No free charge in the oxide.
Boundary conditions: body psi = psi_bulk (exact neutral value; gate-to-body voltage Vg);
gate psi = Vg - (phi_m - phi_i).

Units: parameters are SI (`MosParams`); values cross into DEVSIM's cm / cm^-3 / F/cm system only
inside `MosCap1D.__init__` and the result conversion in `solve`. Every parameter is an assumed
synthetic fixture. Charge signs: `q_gate_C_m2` is oriented so that Qg = -Qs > 0 for Vg > Vfb
(p substrate); this equals the raw DEVSIM contact charge (checked against the analytic charge).
"""

from __future__ import annotations

import importlib.util
import itertools
import math
import uuid
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "moscap_analytic_loaded", HERE / "moscap_analytic.py"
)
assert _spec is not None and _spec.loader is not None
_ana = importlib.util.module_from_spec(_spec)
import sys  # noqa: E402

sys.modules.setdefault("moscap_analytic_loaded", _ana)  # dataclass needs the module registered
_spec.loader.exec_module(_ana)
MosParams = _ana.MosParams

_counter = itertools.count()
M_TO_CM = 1.0e2
C_PER_M2_PER_C_PER_CM2 = 1.0e4  # C/cm^2 -> C/m^2
EPS0_F_PER_CM = _ana.EPS0_F_PER_M / M_TO_CM


def devsim_status() -> tuple[bool, str]:
    try:
        import devsim

        return True, str(devsim.__version__)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


class MosCap1D:
    """Build the device once; `solve(vg)` is warm-started from the previous state."""

    def __init__(self, params: Any, mesh_scale: float = 1.0) -> None:
        import devsim as d

        self.p, self._d = params, d
        tag = f"{next(_counter)}_{uuid.uuid4().hex[:8]}"
        self._mesh, self.device = f"mos_mesh_{tag}", f"mos_dev_{tag}"
        try:
            self._build(mesh_scale)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Delete this fixture's device and mesh, even after a partial build."""
        d = self._d
        if self.device in d.get_device_list():
            d.delete_device(device=self.device)
        if self._mesh in d.get_mesh_list():
            d.delete_mesh(mesh=self._mesh)

    def _build(self, mesh_scale: float) -> None:
        from devsim.python_packages.model_create import (
            CreateContactNodeModel,
            CreateContinuousInterfaceModel,
            CreateEdgeModel,
            CreateEdgeModelDerivatives,
            CreateNodeModel,
            CreateNodeModelDerivative,
            CreateSolution,
        )

        p, d, mesh = self.p, self._d, self._mesh
        t_ox, t_si = p.t_ox_m * M_TO_CM, p.t_si_m * M_TO_CM
        nm = 1.0e-7 * mesh_scale  # 1 nm in cm, scaled for refinement
        d.create_1d_mesh(mesh=mesh)
        for pos, ps, name in (
            (0.0, 0.25 * nm, "gate"),
            (t_ox, 0.1 * nm, "int"),
            (t_ox + 30 * nm / mesh_scale, 0.5 * nm, ""),
            (t_ox + 200 * nm / mesh_scale, 4.0 * nm, ""),
            (t_ox + t_si, 40.0 * nm, "body"),
        ):
            d.add_1d_mesh_line(mesh=mesh, pos=pos, ps=ps, tag=name)
        d.add_1d_contact(mesh=mesh, name="gate", tag="gate", material="metal")
        d.add_1d_contact(mesh=mesh, name="body", tag="body", material="metal")
        d.add_1d_region(mesh=mesh, material="Oxide", region="oxide", tag1="gate", tag2="int")
        d.add_1d_region(mesh=mesh, material="Silicon", region="silicon", tag1="int", tag2="body")
        d.add_1d_interface(mesh=mesh, tag="int", name="si_ox")
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=self.device)
        dev = self.device

        for region, eps_r in (("silicon", p.eps_r_si), ("oxide", p.eps_r_ox)):
            d.set_parameter(
                device=dev, region=region, name="Permittivity", value=eps_r * EPS0_F_PER_CM
            )
            CreateSolution(dev, region, "Potential")
            efield = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
            CreateEdgeModel(dev, region, "ElectricField", efield)
            CreateEdgeModelDerivatives(dev, region, "ElectricField", efield, "Potential")
            flux = "Permittivity*ElectricField"
            CreateEdgeModel(dev, region, "PotentialEdgeFlux", flux)
            CreateEdgeModelDerivatives(dev, region, "PotentialEdgeFlux", flux, "Potential")
        # silicon carriers (cm^-3) and charge
        d.set_parameter(device=dev, region="silicon", name="q", value=_ana.Q_C)
        d.set_parameter(device=dev, region="silicon", name="V_t", value=p.ut)
        d.set_parameter(device=dev, region="silicon", name="n_i", value=p.ni_m3 / M_TO_CM**3)
        d.set_parameter(
            device=dev, region="silicon", name="NetDoping", value=p.net_doping_m3 / M_TO_CM**3
        )
        CreateNodeModel(dev, "silicon", "Electrons", "n_i*exp(Potential/V_t)")
        CreateNodeModelDerivative(
            dev, "silicon", "Electrons", "n_i*exp(Potential/V_t)", "Potential"
        )
        CreateNodeModel(dev, "silicon", "Holes", "n_i*exp(-Potential/V_t)")
        CreateNodeModelDerivative(dev, "silicon", "Holes", "n_i*exp(-Potential/V_t)", "Potential")
        charge = "-q*(Holes - Electrons + NetDoping)"
        CreateNodeModel(dev, "silicon", "PotentialNodeCharge", charge)
        CreateNodeModelDerivative(dev, "silicon", "PotentialNodeCharge", charge, "Potential")
        d.equation(
            device=dev,
            region="silicon",
            name="PotentialEquation",
            variable_name="Potential",
            node_model="PotentialNodeCharge",
            edge_model="PotentialEdgeFlux",
            variable_update="log_damp",
        )
        d.equation(
            device=dev,
            region="oxide",
            name="PotentialEquation",
            variable_name="Potential",
            edge_model="PotentialEdgeFlux",
            variable_update="log_damp",
        )
        d.set_parameter(device=dev, name="gate_bc_value", value=0.0)
        d.set_parameter(device=dev, name="body_bc_value", value=p.psi_bulk)
        for contact in ("gate", "body"):
            CreateContactNodeModel(dev, contact, f"{contact}_bc", f"Potential - {contact}_bc_value")
            CreateContactNodeModel(dev, contact, f"{contact}_bc:Potential", "1")
            d.contact_equation(
                device=dev,
                contact=contact,
                name="PotentialEquation",
                node_model=f"{contact}_bc",
                edge_charge_model="PotentialEdgeFlux",
            )
        name = CreateContinuousInterfaceModel(dev, "si_ox", "Potential")
        d.interface_equation(
            device=dev, interface="si_ox", name="PotentialEquation", interface_model=name,
            type="continuous",
        )  # fmt: skip
        d.set_node_values(device=dev, region="silicon", name="Potential", init_from="Potential")
        d.set_node_values(device=dev, region="oxide", name="Potential", init_from="Potential")
        self._init_guess()
        self._vg = float("nan")
        self.x_int_cm = t_ox

    def _init_guess(self) -> None:
        d, p = self._d, self.p
        n_si = len(d.get_node_model_values(device=self.device, region="silicon", name="x"))
        n_ox = len(d.get_node_model_values(device=self.device, region="oxide", name="x"))
        d.set_node_values(
            device=self.device, region="silicon", name="Potential", values=[p.psi_bulk] * n_si
        )
        d.set_node_values(
            device=self.device, region="oxide", name="Potential", values=[p.psi_bulk] * n_ox
        )

    def _solve_at(self, vg: float) -> None:
        d, p = self._d, self.p
        gate_psi = vg - (p.phi_m_V - p.phi_i_V)
        d.set_parameter(device=self.device, name="gate_bc_value", value=gate_psi)
        d.solve(type="dc", absolute_error=1.0e-14, relative_error=1.0e-10, maximum_iterations=60)
        self._vg = vg

    def goto(self, vg: float, max_step: float = 0.1) -> None:
        """Ramp the gate to `vg` in steps of at most `max_step` volts (continuation)."""
        start = 0.0 if math.isnan(self._vg) else self._vg
        n = max(1, math.ceil(abs(vg - start) / max_step))
        for k in range(1, n + 1):
            self._solve_at(start + (vg - start) * k / n)

    def solve(self, vg: float) -> dict[str, float]:
        """Solve at Vg and return SI results. `ps_V` is the band bending psi_s - psi_bulk."""
        self.goto(vg)
        d, dev, p = self._d, self.device, self.p
        x = d.get_node_model_values(device=dev, region="silicon", name="x")
        psi = d.get_node_model_values(device=dev, region="silicon", name="Potential")
        i_s = min(range(len(x)), key=lambda i: abs(x[i] - self.x_int_cm))
        i_body = max(range(len(x)), key=x.__getitem__)
        q_gate = d.get_contact_charge(device=dev, contact="gate", equation="PotentialEquation")
        return {
            "vg_V": vg,
            "ps_V": psi[i_s] - p.psi_bulk,
            "psi_body_contact_minus_bulk_V": psi[i_body] - p.psi_bulk,
            "q_gate_C_m2": q_gate * C_PER_M2_PER_C_PER_CM2,
            "n_nodes": float(len(x)),
        }

    def capacitance(self, vg: float, dv: float = 1.0e-3) -> float:
        """Low-frequency (equilibrium) C = dQg/dVg per area (F/m^2), central difference."""
        hi = self.solve(vg + dv)["q_gate_C_m2"]
        lo = self.solve(vg - dv)["q_gate_C_m2"]
        self.goto(vg)
        return (hi - lo) / (2 * dv)


def _bisect(f: Any, lo: float, hi: float, tol: float) -> float:
    """Root of an increasing function f on [lo, hi] by bisection (each f call solves DEVSIM)."""
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return 0.5 * (lo + hi)


def study(params: Any, vgs: list[float], mesh_scale: float = 1.0) -> dict[str, Any]:
    """Sweep Vg, extract Vfb and Vth from DEVSIM solves, and tabulate the analytic references.

    Extraction (no analytic input): Vfb = Vg where the gate charge is zero; Vth = Vg where the
    band bending equals -2 psi_bulk (2 phi_F, signed). Both are bracketed by the sweep and
    refined by bisection on DEVSIM solves to 1e-5 V.
    """
    mos = MosCap1D(params, mesh_scale)
    try:
        return _study(mos, vgs)
    finally:
        mos.close()


def _study(mos: MosCap1D, vgs: list[float]) -> dict[str, Any]:
    a, p = _ana, mos.p
    order = sorted(vgs, key=lambda v: abs(v))
    pos = [v for v in order if v >= 0.0]
    neg = [v for v in order if v < 0.0]
    rows: dict[float, dict[str, float]] = {}
    for branch in (pos, neg):  # outward from Vg = 0 in each direction, warm-started
        mos.goto(0.0)
        for vg in branch:
            r = mos.solve(vg)
            r["c_F_m2"] = mos.capacitance(vg)
            rows[vg] = r
    table = []
    for vg in sorted(rows):
        r = rows[vg]
        ps_a = a.ps_of_vg(vg, p)
        r.update(
            ps_analytic_V=ps_a,
            q_gate_analytic_C_m2=-a.qs(ps_a, p),
            c_analytic_F_m2=a.c_low_freq(ps_a, p),
        )
        table.append(r)

    def bracket(key: Any) -> tuple[float, float]:
        v = sorted(rows)
        for lo, hi in zip(v, v[1:], strict=False):
            if key(rows[lo]) < 0 <= key(rows[hi]):
                return lo, hi
        raise ValueError("no sign change in sweep")

    def qg(vg: float) -> float:
        return mos.solve(vg)["q_gate_C_m2"]

    target = -2.0 * p.psi_bulk

    def dps(vg: float) -> float:
        return mos.solve(vg)["ps_V"] - target

    vfb = _bisect(qg, *bracket(lambda r: r["q_gate_C_m2"]), 1e-5)
    vth = _bisect(dps, *bracket(lambda r: r["ps_V"] - target), 1e-5)
    c_min = min(table, key=lambda r: r["c_F_m2"])
    c_min_a, ps_min_a = a.c_low_freq_min(p)
    return {
        "table": table,
        "vfb_devsim_V": vfb,
        "vfb_analytic_V": p.vfb,
        "vth_devsim_V": vth,
        "vth_analytic_exact_V": a.vth_exact(p),
        "vth_depletion_approx_V": a.vth_depletion_approx(p),
        "cox_F_m2": p.cox,
        "c_min_devsim_F_m2": c_min["c_F_m2"],
        "c_min_analytic_lf_F_m2": c_min_a,
        "c_min_depletion_hf_F_m2": a.cmin_depletion_approx(p),
        "n_nodes": table[0]["n_nodes"],
    }
