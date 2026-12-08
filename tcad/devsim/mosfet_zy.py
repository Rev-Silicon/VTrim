"""2D z-y drift-diffusion double-gate thin-body MOSFET in DEVSIM (ADR 0006 option (a), step 1).

Fidelity: F0/F1-level verification of the numerics against a long-channel analytic reference; not
device evidence. All parameters are synthetic fixtures (`is_fixture: true`, `classification:
assumed`) from `mosfet_zy_config.json`. Classical only (`quantum_confinement: classical_only`).

Geometry (DEVSIM x = transport direction z, y = stack height; 1 cm out-of-plane depth in DEVSIM)
    y
    ^        +-----------+  top gate contact (Potential = Vg - shift)
    |        | top oxide |
    |  +-----+-----------+-----+
    |  | n+  |  p body   | n+  |   silicon region, thickness t_si, ohmic S (x = 0) and D (x = Ltot)
    |  +-----+-----------+-----+
    |        | bot oxide |
    |        +-----------+  bottom gate contact (tied to the top gate bias)
    +------------------------------> x (z)
Physics: Poisson + electron and hole continuity, Boltzmann statistics, Scharfetter-Gummel fluxes,
constant mobility, SRH optional (off by default), no body contact (floating body, no generation).
Unknown `Potential` = psi referred to the intrinsic level and the source Fermi level, the same frame
as moscap_analytic.py / mosfet_zy_analytic.py. Ohmic contact: psi = V_contact + Ut asinh-like
equilibrium value (devsim simple_physics, Boltzmann). Gate: psi_g = Vg - (phi_m + dphi - phi_i).

Units and signs
  - SI at the interface; values cross into DEVSIM's cm / cm^-3 / F/cm / A/cm system only inside this
    module. DEVSIM contact currents are per cm of out-of-plane depth: A/cm * 100 = A per metre of
    width (`id_A_per_m`). Terminal current is the current flowing from the external circuit INTO the
    terminal (n-device, Vds > 0: Id > 0, Is < 0). p-device: Id < 0, signed Vgs < 0, Vth_p < 0.
  - Route O (ADR 0006): `dphi_gate_V` shifts the gate work function, so Vg_eff = Vg - dVth with
    dVth = +dphi_gate_V. Offset propagation only; not an independent K-to-Vth test.
Device/mesh construction uses structured rectangular grids split into right triangles (no obtuse
elements; `mesh_quality()` reports the maximum angle).
"""

from __future__ import annotations

import importlib.util
import itertools
import math
import sys
import uuid
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent


def _load_sibling(name: str) -> Any:
    key = f"{name}_loaded"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


ana = _load_sibling("mosfet_zy_analytic")
ext = _load_sibling("mosfet_zy_extract")
MosfetParams = ana.MosfetParams

_counter = itertools.count()
M_TO_CM = 1.0e2
NM_TO_CM = 1.0e-7
A_PER_CM_TO_A_PER_M = 1.0e2
EPS0_F_PER_CM = ana.EPS0_F_PER_M / M_TO_CM


def devsim_status() -> tuple[bool, str]:
    try:
        import devsim

        return True, str(devsim.__version__)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def load_config(path: Path | None = None) -> dict[str, Any]:
    import json

    return json.loads((path or HERE / "mosfet_zy_config.json").read_text())


def params_from_config(cfg: dict[str, Any], **overrides: Any) -> Any:
    d = cfg["device"]
    kw = dict(
        temperature_K=d["temperature_K"],
        L_g_m=d["L_g_m"],
        L_sd_m=d["L_sd_m"],
        t_si_m=d["t_si_m"],
        t_ox_m=d["t_ox_m"],
        eps_r_si=d["eps_r_si"],
        eps_r_ox=d["eps_r_ox"],
        body_doping_m3=d["body_doping_m3"],
        sd_doping_m3=d["sd_doping_m3"],
        sd_junction_width_m=d["sd_junction_width_m"],
        ni_m3=d["ni_m3"],
        mu_channel_m2_Vs=d["mu_channel_m2_Vs"],
        mu_minority_m2_Vs=d["mu_minority_m2_Vs"],
        phi_m_V=d["phi_m_V"],
        phi_i_V=d["phi_i_V"],
        srh_tau_s=d["srh_tau_s"],
    )
    kw.update(overrides)
    return MosfetParams(**kw)


def quantum_flags(p: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    """ADR 0006 criterion 8 / ADR 0005 M8: carried on every result, not prose only."""
    lim = cfg["quantum"]["quantum_limit_thickness_m"]
    return {
        "quantum_confinement": cfg["quantum"]["quantum_confinement"],
        "quantum_limit_flag": bool(p.t_si_m < lim),
        "quantum_limit_thickness_m": lim,
    }


class MosfetZY:
    """Build the device once; `solve(vg, vd)` is warm-started from the previous state."""

    def __init__(self, params: Any, mesh_scale: float = 1.0, mobility: str = "constant") -> None:
        """`mobility`: "constant" (frozen fixture) or "philips_surface" (follow-up item d)."""
        import devsim as d
        from devsim.python_packages import simple_physics as sp

        if mobility not in ("constant", "philips_surface"):
            raise ValueError(f"unknown mobility model {mobility!r}")
        if mobility == "philips_surface" and params.polarity != 1:
            raise ValueError("the Philips surface-mobility fixture is defined for the n-device")
        self.mobility = mobility
        # Newton settings. The Philips fixture has an approximate Jacobian (DEVSIM projects the
        # normal field without its current-direction derivative), so it converges linearly and
        # gets a higher iteration cap and deeper bias bisection. The convergence criterion
        # (relative error 1e-10) is unchanged.
        self.max_iterations = 60 if mobility == "constant" else 200
        self.max_depth = 7 if mobility == "constant" else 9
        self.p, self._d, self._sp, self.mesh_scale = params, d, sp, mesh_scale
        tag = f"{next(_counter)}_{uuid.uuid4().hex[:8]}"
        self.mesh_name, self.device = f"mz_mesh_{tag}", f"mz_dev_{tag}"
        try:
            self._build()
        except BaseException:
            self.close()
            raise

    def _build(self) -> None:
        from devsim.python_packages.model_create import CreateNodeModel

        d, sp = self._d, self._sp
        p, mesh, ms = self.p, self.mesh_name, self.mesh_scale
        nm = NM_TO_CM
        ls, lg = p.L_sd_m * M_TO_CM, p.L_g_m * M_TO_CM
        ltot = 2 * ls + lg
        tox, tsi = p.t_ox_m * M_TO_CM, p.t_si_m * M_TO_CM
        y0, y1 = tox, tox + tsi  # silicon y-extent
        ytop = y1 + tox
        self.geometry_cm = {
            "x_total": ltot,
            "y_si": (y0, y1),
            "y_top": ytop,
            "x_gate": (ls, ls + lg),
        }

        d.create_2d_mesh(mesh=mesh)
        air = 1.0 * nm  # inert margin: DEVSIM 2D contacts need a neighbouring (air) region
        ns_ps = lambda s: dict(ns=s * nm * ms, ps=s * nm * ms)  # noqa: E731
        xl = [
            (-air, 1.0, ns_ps),
            (0.0, 5.0, ns_ps),
            (ls - 12 * nm, 1.0, ns_ps),
            (ls, 0.5, ns_ps),
            (ls + 12 * nm, 1.0, ns_ps),
            (ls + 0.5 * lg, 8.0, ns_ps),
            (ls + lg - 12 * nm, 1.0, ns_ps),
            (ls + lg, 0.5, ns_ps),
            (ls + lg + 12 * nm, 1.0, ns_ps),
            (ltot, 5.0, ns_ps),
            (ltot + air, 1.0, ns_ps),
        ]
        for pos, sp_nm, f in xl:  # positions in cm, spacings in nm
            d.add_2d_mesh_line(mesh=mesh, dir="x", pos=pos, **f(sp_nm))
        for pos, sp_nm in (
            (-air, 1.0),
            (0.0, 0.5),
            (y0, 0.5),
            (y1, 0.5),
            (ytop, 0.5),
            (ytop + air, 1.0),
        ):
            d.add_2d_mesh_line(mesh=mesh, dir="y", pos=pos, **ns_ps(sp_nm))
        d.add_2d_region(mesh=mesh, material="Air", region="air")
        d.add_2d_region(
            mesh=mesh, material="Silicon", region="silicon", xl=0.0, xh=ltot, yl=y0, yh=y1
        )
        d.add_2d_region(
            mesh=mesh, material="Oxide", region="bot_ox", xl=ls, xh=ls + lg, yl=0.0, yh=y0
        )
        d.add_2d_region(
            mesh=mesh, material="Oxide", region="top_ox", xl=ls, xh=ls + lg, yl=y1, yh=ytop
        )
        d.add_2d_contact(
            mesh=mesh,
            name="source",
            material="metal",
            region="silicon",
            xl=0.0,
            xh=0.0,
            yl=y0,
            yh=y1,
        )
        d.add_2d_contact(
            mesh=mesh,
            name="drain",
            material="metal",
            region="silicon",
            xl=ltot,
            xh=ltot,
            yl=y0,
            yh=y1,
        )
        d.add_2d_contact(
            mesh=mesh,
            name="gate_bot",
            material="metal",
            region="bot_ox",
            xl=ls,
            xh=ls + lg,
            yl=0.0,
            yh=0.0,
        )
        d.add_2d_contact(
            mesh=mesh,
            name="gate_top",
            material="metal",
            region="top_ox",
            xl=ls,
            xh=ls + lg,
            yl=ytop,
            yh=ytop,
        )
        d.add_2d_interface(
            mesh=mesh,
            name="int_bot",
            region0="silicon",
            region1="bot_ox",
            xl=ls,
            xh=ls + lg,
            yl=y0,
            yh=y0,
        )
        d.add_2d_interface(
            mesh=mesh,
            name="int_top",
            region0="silicon",
            region1="top_ox",
            xl=ls,
            xh=ls + lg,
            yl=y1,
            yh=y1,
        )
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=self.device)
        dev = self.device
        self.regions = ("silicon", "bot_ox", "top_ox")

        # --- parameters (SI -> cm system) ---
        from devsim.python_packages.model_create import CreateSolution

        for region in self.regions:
            CreateSolution(dev, region, "Potential")
        sp.SetSiliconParameters(dev, "silicon", p.temperature_K)
        d.set_parameter(
            device=dev, region="silicon", name="Permittivity", value=p.eps_r_si * EPS0_F_PER_CM
        )
        d.set_parameter(device=dev, region="silicon", name="ElectronCharge", value=ana.Q_C)
        d.set_parameter(device=dev, region="silicon", name="n_i", value=p.ni_m3 / M_TO_CM**3)
        d.set_parameter(device=dev, region="silicon", name="V_t", value=p.ut)
        d.set_parameter(
            device=dev, region="silicon", name="kT", value=ana.KB_J_PER_K * p.temperature_K
        )
        d.set_parameter(device=dev, region="silicon", name="n1", value=p.ni_m3 / M_TO_CM**3)
        d.set_parameter(device=dev, region="silicon", name="p1", value=p.ni_m3 / M_TO_CM**3)
        mu_n = p.mu_channel_m2_Vs if p.polarity == 1 else p.mu_minority_m2_Vs
        mu_p = p.mu_channel_m2_Vs if p.polarity == -1 else p.mu_minority_m2_Vs
        d.set_parameter(device=dev, region="silicon", name="mu_n", value=mu_n * 1.0e4)
        d.set_parameter(device=dev, region="silicon", name="mu_p", value=mu_p * 1.0e4)
        tau = p.srh_tau_s if p.srh_tau_s is not None else 1.0
        d.set_parameter(device=dev, region="silicon", name="taun", value=tau)
        d.set_parameter(device=dev, region="silicon", name="taup", value=tau)
        for region in ("bot_ox", "top_ox"):
            sp.SetOxideParameters(dev, region, p.temperature_K)
            d.set_parameter(
                device=dev, region=region, name="Permittivity", value=p.eps_r_ox * EPS0_F_PER_CM
            )

        # --- doping (net donors, cm^-3): smooth S/D junctions of width w ---
        w = p.sd_junction_width_m * M_TO_CM
        g = f"(1/(1+exp((x-{ls!r})/{w!r})) + 1/(1+exp(-(x-{ls + lg!r})/{w!r})))"
        if (ltot - ls) / w > 600.0:
            # exp() overflows in DEVSIM beyond ~709 junction widths (long gates, item b at 900 nm).
            # 1/(1+exp(z)) = (1 - tanh(z/2))/2 exactly; the original form is kept for L = 300 nm so
            # the frozen record is reproduced bit for bit.
            g = f"(0.5*(1-tanh(0.5*(x-{ls!r})/{w!r})) + 0.5*(1-tanh(-0.5*(x-{ls + lg!r})/{w!r})))"
        nsd, nb = p.sd_doping_m3 / M_TO_CM**3, p.body_doping_m3 / M_TO_CM**3
        net = f"{p.polarity}*({nsd!r}*{g} - {nb!r}*(1-{g}))"
        CreateNodeModel(dev, "silicon", "NetDoping", net)

        # --- stage 1: potential only (initial guess) ---
        sp.CreateSiliconPotentialOnly(dev, "silicon")
        for region in ("bot_ox", "top_ox"):
            sp.CreateOxidePotentialOnly(dev, region)
        for c in ("source", "drain"):
            sp.CreateSiliconPotentialOnlyContact(dev, "silicon", c)
        sp.CreateOxideContact(dev, "bot_ox", "gate_bot")
        sp.CreateOxideContact(dev, "top_ox", "gate_top")
        for itf in ("int_bot", "int_top"):
            sp.CreateSiliconOxideInterface(dev, itf)
        # build at gate psi = 0 (zero-bias reference), i.e. Vg = gate_shift; ramp to Vg afterwards
        self._vg = p.gate_shift_V
        self._vd = 0.0
        self._set_bias(self._vg, 0.0)
        self._solve_raw(po=True)

        # --- stage 2: drift-diffusion ---
        from devsim.python_packages.model_create import CreateNodeModel as cnm

        d.set_node_values(device=dev, region="silicon", name="Potential", init_from="Potential")
        CreateSolution(dev, "silicon", "Electrons")
        CreateSolution(dev, "silicon", "Holes")
        d.set_node_values(
            device=dev, region="silicon", name="Electrons", init_from="IntrinsicElectrons"
        )
        d.set_node_values(device=dev, region="silicon", name="Holes", init_from="IntrinsicHoles")
        if p.srh_tau_s is not None:
            sp.CreateSRH(dev, "silicon")
        else:
            for nme in ("USRH", "ElectronGeneration", "HoleGeneration"):
                cnm(dev, "silicon", nme, "0")
        sp.CreateSiliconDriftDiffusion(dev, "silicon")
        for c in ("source", "drain"):
            sp.CreateSiliconDriftDiffusionAtContact(dev, "silicon", c)
        self._solve_raw()
        if self.mobility == "philips_surface":
            self._install_philips_surface()
            self._solve_raw()

    def _install_philips_surface(self) -> None:
        """Electron mobility = Philips/Lucent surface terms + constant bulk (follow-up item d).

        Same call sequence as the upstream DEVSIM example examples/mobility/gmsh_mos2d_kla.py
        (Philips_Surface_Mobility with the field normal to current flow; element electron current
        replaces the edge current), but with the fixture constant mu_n as the bulk term and no
        velocity saturation. Default DEVSIM parameters, unmodified. Holes stay constant.
        """
        from devsim.python_packages.Klaassen import (
            Philips_Surface_Mobility,
            Set_Mobility_Parameters,
        )
        from devsim.python_packages.model_create import CreateElementModel2d, CreateNodeModel
        from devsim.python_packages.mos_physics import (
            CreateElementContactElectronContinuityEquation,
            CreateElementElectronContinuityEquation,
            CreateElementElectronCurrent2d,
            CreateNormalElectricFieldFromCurrentFlow,
        )

        dev, r = self.device, "silicon"
        Set_Mobility_Parameters(dev, r)
        # ionised impurity totals (cm^-3) for the surface terms; floors avoid 0^negative powers
        CreateNodeModel(dev, r, "N_D", "max(NetDoping, 1e10)")
        CreateNodeModel(dev, r, "N_A", "max(-NetDoping, 1e10)")
        CreateElementModel2d(dev, r, "mu_bulk_e", "mu_n")
        for var in ("Potential", "Electrons", "Holes"):
            for k in ("@en0", "@en1", "@en2"):
                CreateElementModel2d(dev, r, f"mu_bulk_e:{var}{k}", "0")
        CreateNormalElectricFieldFromCurrentFlow(dev, r, "ElectronCurrent")
        CreateNormalElectricFieldFromCurrentFlow(dev, r, "HoleCurrent")
        Philips_Surface_Mobility(dev, r, "Enormal_ElectronCurrent", "Enormal_HoleCurrent")
        CreateElementElectronCurrent2d(dev, r, "ElementElectronCurrent", "mu_e_0")
        CreateElementElectronContinuityEquation(dev, r, "ElementElectronCurrent")
        for c in ("source", "drain"):
            CreateElementContactElectronContinuityEquation(dev, c, "ElementElectronCurrent")

    def resolve(self, relative_error: float, maximum_iterations: int = 100) -> bool:
        """Re-solve the current bias with another Newton tolerance (numerical-resolution control).

        True if DEVSIM reports convergence. On failure the state is restored.
        """
        state = self._save()
        try:
            self._d.solve(
                type="dc",
                absolute_error=1.0e10,
                relative_error=relative_error,
                maximum_iterations=maximum_iterations,
            )
        except self._d.error:
            self._restore(state)
            return False
        return True

    def quasi_fermi_V(self, x_m: float) -> dict[str, float]:
        """Electron quasi-Fermi potential phi_n = psi - Ut ln(n / ni) at the silicon node nearest
        to (x, film mid-height). Same potential frame as the analytic module (source Fermi level
        at 0 V for an ohmic source), so phi_n -> contact bias at an ohmic contact."""
        d, dev, p = self._d, self.device, self.p
        x = np.array(d.get_node_model_values(device=dev, region="silicon", name="x"))
        y = np.array(d.get_node_model_values(device=dev, region="silicon", name="y"))
        psi = np.array(d.get_node_model_values(device=dev, region="silicon", name="Potential"))
        n = np.array(d.get_node_model_values(device=dev, region="silicon", name="Electrons"))
        y0, y1 = self.geometry_cm["y_si"]
        tx, ty = x_m * M_TO_CM, 0.5 * (y0 + y1)
        # scale both axes by the film thickness so the nearest node is a mid-height node
        k = int(np.argmin(((x - tx) / (y1 - y0)) ** 2 + ((y - ty) / (y1 - y0)) ** 2))
        ni = p.ni_m3 / M_TO_CM**3
        return {
            "phi_n_V": float(psi[k] - p.ut * math.log(float(n[k]) / ni)),
            "x_m": float(x[k]) / M_TO_CM,
            "y_m": float(y[k]) / M_TO_CM,
        }

    def close(self) -> None:
        """Release this fixture's device and mesh, including a partially built fixture."""
        if self.device in self._d.get_device_list():
            self._d.delete_device(device=self.device)
        if self.mesh_name in self._d.get_mesh_list():
            self._d.delete_mesh(mesh=self.mesh_name)

    # ------------------------------------------------------------------ solver plumbing
    def _set_bias(self, vg: float, vd: float) -> None:
        d, p, dev = self._d, self.p, self.device
        psi_g = vg - p.gate_shift_V
        for c, v in (("gate_top", psi_g), ("gate_bot", psi_g), ("drain", vd), ("source", 0.0)):
            d.set_parameter(device=dev, name=self._sp.GetContactBiasName(c), value=v)

    def _solve_raw(self, po: bool = False) -> None:
        self._d.solve(
            type="dc",
            absolute_error=1.0e-10 if po else 1.0e10,
            relative_error=1.0e-12 if po else 1.0e-10,
            maximum_iterations=self.max_iterations,
        )

    def _save(self) -> dict[tuple[str, str], list[float]]:
        d, dev = self._d, self.device
        out = {}
        for region in self.regions:
            names = ["Potential"] + (["Electrons", "Holes"] if region == "silicon" else [])
            for nme in names:
                out[(region, nme)] = list(
                    d.get_node_model_values(device=dev, region=region, name=nme)
                )
        return out

    def _restore(self, state: dict[tuple[str, str], list[float]]) -> None:
        for (region, nme), vals in state.items():
            self._d.set_node_values(device=self.device, region=region, name=nme, values=vals)

    def _try(self, vg: float, vd: float) -> bool:
        self._set_bias(vg, vd)
        try:
            self._solve_raw()
        except self._d.error:
            return False
        self._vg, self._vd = vg, vd
        return True

    def advance(self, vg: float, vd: float, depth: int = 0, max_depth: int | None = None) -> bool:
        """Move to (vg, vd) by Newton with recursive bias bisection on failure. True on success."""
        max_depth = self.max_depth if max_depth is None else max_depth
        state = self._save()
        v0 = (self._vg, self._vd)
        if self._try(vg, vd):
            return True
        self._restore(state)
        self._vg, self._vd = v0
        if depth >= max_depth:
            self._set_bias(*v0)
            return False
        mid = (0.5 * (v0[0] + vg), 0.5 * (v0[1] + vd))
        nxt = depth + 1
        first = self.advance(*mid, nxt, max_depth)
        return bool(first and self.advance(vg, vd, nxt, max_depth))

    def goto(self, vg: float, vd: float, max_step: float = 0.1) -> bool:
        n = max(1, math.ceil(max(abs(vg - self._vg), abs(vd - self._vd)) / max_step))
        v0 = (self._vg, self._vd)
        for k in range(1, n + 1):
            tgt = (v0[0] + (vg - v0[0]) * k / n, v0[1] + (vd - v0[1]) * k / n)
            if not self.advance(*tgt):
                return False
        return True

    # ------------------------------------------------------------------ outputs
    def currents_A_per_m(self) -> dict[str, float]:
        d, dev = self._d, self.device
        out = {}
        for c in ("source", "drain"):
            ie = d.get_contact_current(device=dev, contact=c, equation="ElectronContinuityEquation")
            ih = d.get_contact_current(device=dev, contact=c, equation="HoleContinuityEquation")
            out[c] = (ie + ih) * A_PER_CM_TO_A_PER_M
        return out

    def point(self) -> dict[str, float]:
        cur = self.currents_A_per_m()
        return {
            "vg_V": self._vg,
            "vd_V": self._vd,
            "id_A_per_m": cur["drain"],
            "is_A_per_m": cur["source"],
        }

    def mesh_quality(self) -> dict[str, float]:
        """Node/element counts and the largest interior angle over all silicon triangles (deg)."""
        d, dev = self._d, self.device
        x = np.array(d.get_node_model_values(device=dev, region="silicon", name="x"))
        y = np.array(d.get_node_model_values(device=dev, region="silicon", name="y"))
        tris = np.array(d.get_element_node_list(device=dev, region="silicon"))
        worst = 0.0
        for tri in tris:
            pts = np.stack([x[tri], y[tri]], axis=1)
            for i in range(3):
                a, b, c = pts[i], pts[(i + 1) % 3], pts[(i + 2) % 3]
                v1, v2 = b - a, c - a
                cosang = float(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2)))
                worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, cosang)))))
        return {
            "n_nodes_silicon": float(len(x)),
            "n_triangles_silicon": float(len(tris)),
            "max_angle_deg": worst,
        }


# ---------------------------------------------------------------------------------- sweeps
def sweep_id_vg(dev: MosfetZY, vg_grid: list[float], vd: float) -> dict[str, Any]:
    """Id-Vg at fixed vd with explicit per-point status; never drops a point (ADR 0005 I1)."""
    n = len(vg_grid)
    status = ["NONCONVERGED"] * n
    cols = {k: np.zeros(n) for k in ("id_A_per_m", "is_A_per_m")}
    mask = np.ones(n, dtype=bool)
    ok0 = dev.goto(vg_grid[0], 0.0) and dev.goto(vg_grid[0], vd)
    for i, vg in enumerate(vg_grid):
        good = ok0 if i == 0 else dev.advance(vg, vd)
        if good:
            pt = dev.point()
            if not all(math.isfinite(pt[k]) for k in cols):
                status[i] = "FAILED"
                continue
            for k in cols:
                cols[k][i] = pt[k]
            mask[i] = False
            status[i] = "OK"
    return _curve("vg", vg_grid, {"vd_V": vd}, cols, mask, status, dev)


def sweep_id_vd(dev: MosfetZY, vd_grid: list[float], vg: float) -> dict[str, Any]:
    n = len(vd_grid)
    status = ["NONCONVERGED"] * n
    cols = {k: np.zeros(n) for k in ("id_A_per_m", "is_A_per_m")}
    mask = np.ones(n, dtype=bool)
    ok = dev.goto(vg, vd_grid[0])
    for i, vd in enumerate(vd_grid):
        good = dev.advance(vg, vd) if i > 0 else ok
        if good:
            pt = dev.point()
            if not all(math.isfinite(pt[k]) for k in cols):
                status[i] = "FAILED"
                continue
            for k in cols:
                cols[k][i] = pt[k]
            mask[i] = False
            status[i] = "OK"
    return _curve("vd", vd_grid, {"vg_V": vg}, cols, mask, status, dev)


def _curve(
    swept: str,
    grid: list[float],
    fixed: dict[str, float],
    cols: dict[str, np.ndarray],
    mask: np.ndarray,
    status: list[str],
    dev: MosfetZY,
) -> dict[str, Any]:
    """IVCurve-like dict (ADR 0005 section 2 names). Series are masked arrays; gaps explicit."""
    n_ok = int((~mask).sum())
    curve_status = "OK" if n_ok == len(grid) else ("NONCONVERGED" if n_ok > 0 else "FAILED")
    series = {k: np.ma.array(v, mask=mask) for k, v in cols.items()} if n_ok > 0 else None
    return {
        "swept_terminal": "gate" if swept == "vg" else "drain",
        "sweep_V": np.array(grid, dtype=float),
        "direction": "up",
        "fixed_bias_V": {**fixed, "source_V": 0.0, "body": "floating (no contact)"},
        "currents_A_per_m": series,
        "temperature_K": dev.p.temperature_K,
        "status": curve_status,
        "point_status": tuple(status),
        "model_level": "F0",
        "is_fixture": True,
        "classification": "assumed",
        "backend": {"name": "devsim", "version": devsim_status()[1]},
        "fidelity_note": "F0 numerical verification with assumed fixture parameters",
    }
