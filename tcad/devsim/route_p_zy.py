"""Route P: HZO trim film with fixed polarization inside the z-y DEVSIM MOSFET (ADR 0006 option (a)).

Fidelity: classical 2D drift-diffusion, film = linear dielectric + fixed polarization; labelled
F1-informed F0 until ADR 0005 M6 holds. All values are fixtures (`is_fixture: true`,
`classification: assumed`). Criteria are frozen in `route_p_config.json` and
`docs/software/ROUTE_P.md` (committed before any run). `mosfet_zy*.py` is imported, never edited.

Stack (silicon outward, per gate side): IL oxide / HZO film / gate contact on the outer film face.
Polarization P > 0 points along n_tc (film to channel): top film P_y = -dP, bottom film P_y = +dP.
Bound charge sigma = P.n_out on each film face arises only from the displacement edge flux
D.t = eps E.t + P.t (as verified in DEVSIM_POLARIZED_STACK.md); no separate surface charge.
Units: SI at the interface; DEVSIM cm system inside. 1 uC/cm^2 = 1e-2 C/m^2.
Mapping: dVth = -K_psi dP / alpha_g, psi = flux-weighted electrostatic potential at mid-gate.
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
UC_CM2_TO_C_M2 = 1.0e-2
C_M2_TO_C_CM2 = 1.0e-4


def _load(name: str) -> Any:
    key = f"{name}_rp"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


zy = _load("mosfet_zy")
ext = zy.ext
ana = zy.ana


def load_rp_config(path: Path | None = None) -> dict[str, Any]:
    return json.loads((path or HERE / "route_p_config.json").read_text())


# ------------------------------------------------------------------------------------ device
class RoutePDevice(zy.MosfetZY):
    """MosfetZY with optional HZO films between the IL oxide and the gate contacts."""

    def __init__(
        self,
        params: Any,
        *,
        films: tuple[str, ...] = ("top", "bottom"),
        t_fe_m: float = 3.0e-9,
        eps_r_fe: float = 30.0,
        dP_C_m2: float = 0.0,
        pol_term: bool = True,
        mesh_scale: float = 1.0,
    ) -> None:
        if not all(f in ("top", "bottom") for f in films):
            raise ValueError("films must be a subset of ('top', 'bottom')")
        self.films, self.t_fe_m, self.eps_r_fe = tuple(films), t_fe_m, eps_r_fe
        self.dP_C_m2, self.pol_term = dP_C_m2, pol_term
        super().__init__(params, mesh_scale)

    # polarization along +y in C/cm^2 for each film (n_tc: film -> channel)
    def _py_C_cm2(self, side: str) -> float:
        return (-1.0 if side == "top" else 1.0) * self.dP_C_m2 * C_M2_TO_C_CM2

    def _film_potential(self, region: str, side: str) -> None:
        from devsim.python_packages.model_create import (
            CreateEdgeModel,
            CreateEdgeModelDerivatives,
        )

        d, dev = self._d, self.device
        d.edge_from_node_model(device=dev, region=region, node_model="y")
        CreateEdgeModel(dev, region, "YDirection", "(y@n1 - y@n0)*EdgeInverseLength")
        efield = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
        CreateEdgeModel(dev, region, "ElectricField", efield)
        CreateEdgeModelDerivatives(dev, region, "ElectricField", efield, "Potential")
        flux = "Permittivity*ElectricField" + (
            " + Polarization*YDirection" if self.pol_term else ""
        )
        for name in ("PotentialEdgeFlux", "contactcharge_edge"):
            CreateEdgeModel(dev, region, name, flux)
            CreateEdgeModelDerivatives(dev, region, name, flux, "Potential")
        d.equation(
            device=dev,
            region=region,
            name="PotentialEquation",
            variable_name="Potential",
            edge_model="PotentialEdgeFlux",
            variable_update="default",
        )

    def _build(self) -> None:
        from devsim.python_packages.model_create import CreateNodeModel, CreateSolution

        d, sp = self._d, self._sp
        p, mesh, ms = self.p, self.mesh_name, self.mesh_scale
        nm = zy.NM_TO_CM
        cm = zy.M_TO_CM
        ls, lg = p.L_sd_m * cm, p.L_g_m * cm
        ltot = 2 * ls + lg
        til, tsi = p.t_ox_m * cm, p.t_si_m * cm
        tfb = self.t_fe_m * cm if "bottom" in self.films else 0.0
        tft = self.t_fe_m * cm if "top" in self.films else 0.0
        yb1 = tfb
        y0 = tfb + til
        y1 = y0 + tsi
        yt1 = y1 + til
        ytop = yt1 + tft
        self.geometry_cm = {
            "x_total": ltot,
            "y_si": (y0, y1),
            "y_top": ytop,
            "x_gate": (ls, ls + lg),
            "x_mid": ls + 0.5 * lg,
            "y_layers": (0.0, yb1, y0, y1, yt1, ytop),
        }
        d.create_2d_mesh(mesh=mesh)
        air = 1.0 * nm
        xl = [
            (-air, 1.0),
            (0.0, 5.0),
            (ls - 12 * nm, 1.0),
            (ls, 0.5),
            (ls + 12 * nm, 1.0),
            (ls + 0.5 * lg, 8.0),
            (ls + lg - 12 * nm, 1.0),
            (ls + lg, 0.5),
            (ls + lg + 12 * nm, 1.0),
            (ltot, 5.0),
            (ltot + air, 1.0),
        ]
        for pos, s in xl:
            d.add_2d_mesh_line(mesh=mesh, dir="x", pos=pos, ns=s * nm * ms, ps=s * nm * ms)
        ylines = [(-air, 1.0), (0.0, 0.5)]
        if tfb:
            ylines.append((yb1, 0.5))
        ylines += [(y0, 0.5), (y1, 0.5)]
        if tft:
            ylines.append((yt1, 0.5))
        ylines += [(ytop, 0.5), (ytop + air, 1.0)]
        for pos, s in ylines:
            d.add_2d_mesh_line(mesh=mesh, dir="y", pos=pos, ns=s * nm * ms, ps=s * nm * ms)
        d.add_2d_region(mesh=mesh, material="Air", region="air")
        d.add_2d_region(
            mesh=mesh, material="Silicon", region="silicon", xl=0.0, xh=ltot, yl=y0, yh=y1
        )
        g = {"xl": ls, "xh": ls + lg}
        d.add_2d_region(mesh=mesh, material="Oxide", region="bot_ox", yl=yb1, yh=y0, **g)
        d.add_2d_region(mesh=mesh, material="Oxide", region="top_ox", yl=y1, yh=yt1, **g)
        regions = ["silicon", "bot_ox", "top_ox"]
        if tfb:
            d.add_2d_region(mesh=mesh, material="Oxide", region="bot_fe", yl=0.0, yh=yb1, **g)
            regions.append("bot_fe")
        if tft:
            d.add_2d_region(mesh=mesh, material="Oxide", region="top_fe", yl=yt1, yh=ytop, **g)
            regions.append("top_fe")
        for name, x in (("source", 0.0), ("drain", ltot)):
            d.add_2d_contact(
                mesh=mesh, name=name, material="metal", region="silicon",
                xl=x, xh=x, yl=y0, yh=y1,
            )  # fmt: skip
        gb_reg, gt_reg = ("bot_fe" if tfb else "bot_ox"), ("top_fe" if tft else "top_ox")
        d.add_2d_contact(
            mesh=mesh, name="gate_bot", material="metal", region=gb_reg, yl=0.0, yh=0.0, **g
        )
        d.add_2d_contact(
            mesh=mesh, name="gate_top", material="metal", region=gt_reg, yl=ytop, yh=ytop, **g
        )
        d.add_2d_interface(mesh=mesh, name="int_bot", region0="silicon", region1="bot_ox",
                           yl=y0, yh=y0, **g)  # fmt: skip
        d.add_2d_interface(mesh=mesh, name="int_top", region0="silicon", region1="top_ox",
                           yl=y1, yh=y1, **g)  # fmt: skip
        fe_itf = []
        if tfb:
            d.add_2d_interface(mesh=mesh, name="fe_bot", region0="bot_ox", region1="bot_fe",
                               yl=yb1, yh=yb1, **g)  # fmt: skip
            fe_itf.append("fe_bot")
        if tft:
            d.add_2d_interface(mesh=mesh, name="fe_top", region0="top_ox", region1="top_fe",
                               yl=yt1, yh=yt1, **g)  # fmt: skip
            fe_itf.append("fe_top")
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=self.device)
        dev = self.device
        self.regions = tuple(regions)
        self.fe_regions = tuple(r for r in regions if r.endswith("_fe"))

        for region in self.regions:
            CreateSolution(dev, region, "Potential")
        sp.SetSiliconParameters(dev, "silicon", p.temperature_K)
        eps0 = zy.EPS0_F_CM if hasattr(zy, "EPS0_F_CM") else zy.EPS0_F_PER_CM
        d.set_parameter(device=dev, region="silicon", name="Permittivity", value=p.eps_r_si * eps0)
        d.set_parameter(device=dev, region="silicon", name="ElectronCharge", value=ana.Q_C)
        d.set_parameter(device=dev, region="silicon", name="n_i", value=p.ni_m3 / cm**3)
        d.set_parameter(device=dev, region="silicon", name="V_t", value=p.ut)
        d.set_parameter(
            device=dev, region="silicon", name="kT", value=ana.KB_J_PER_K * p.temperature_K
        )
        d.set_parameter(device=dev, region="silicon", name="n1", value=p.ni_m3 / cm**3)
        d.set_parameter(device=dev, region="silicon", name="p1", value=p.ni_m3 / cm**3)
        mu_n = p.mu_channel_m2_Vs if p.polarity == 1 else p.mu_minority_m2_Vs
        mu_p = p.mu_channel_m2_Vs if p.polarity == -1 else p.mu_minority_m2_Vs
        d.set_parameter(device=dev, region="silicon", name="mu_n", value=mu_n * 1.0e4)
        d.set_parameter(device=dev, region="silicon", name="mu_p", value=mu_p * 1.0e4)
        tau = p.srh_tau_s if p.srh_tau_s is not None else 1.0
        d.set_parameter(device=dev, region="silicon", name="taun", value=tau)
        d.set_parameter(device=dev, region="silicon", name="taup", value=tau)
        for region in ("bot_ox", "top_ox"):
            sp.SetOxideParameters(dev, region, p.temperature_K)
            d.set_parameter(device=dev, region=region, name="Permittivity",
                            value=p.eps_r_ox * eps0)  # fmt: skip
        for region in self.fe_regions:
            sp.SetOxideParameters(dev, region, p.temperature_K)
            d.set_parameter(device=dev, region=region, name="Permittivity",
                            value=self.eps_r_fe * eps0)  # fmt: skip
            side = "top" if region == "top_fe" else "bottom"
            d.set_parameter(device=dev, region=region, name="Polarization",
                            value=self._py_C_cm2(side))  # fmt: skip

        w = p.sd_junction_width_m * cm
        gg = f"(1/(1+exp((x-{ls!r})/{w!r})) + 1/(1+exp(-(x-{ls + lg!r})/{w!r})))"
        nsd, nb = p.sd_doping_m3 / cm**3, p.body_doping_m3 / cm**3
        CreateNodeModel(dev, "silicon", "NetDoping",
                        f"{p.polarity}*({nsd!r}*{gg} - {nb!r}*(1-{gg}))")  # fmt: skip

        sp.CreateSiliconPotentialOnly(dev, "silicon")
        for region in ("bot_ox", "top_ox"):
            sp.CreateOxidePotentialOnly(dev, region)
        for region in self.fe_regions:
            self._film_potential(region, "top" if region == "top_fe" else "bottom")
        for c in ("source", "drain"):
            sp.CreateSiliconPotentialOnlyContact(dev, "silicon", c)
        sp.CreateOxideContact(dev, gb_reg, "gate_bot")
        sp.CreateOxideContact(dev, gt_reg, "gate_top")
        for itf in ("int_bot", "int_top", *fe_itf):
            sp.CreateSiliconOxideInterface(dev, itf)
        self._vg = p.gate_shift_V
        self._vd = 0.0
        self._set_bias(self._vg, 0.0)
        self._solve_raw(po=True)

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
                CreateNodeModel(dev, "silicon", nme, "0")
        sp.CreateSiliconDriftDiffusion(dev, "silicon")
        for c in ("source", "drain"):
            sp.CreateSiliconDriftDiffusionAtContact(dev, "silicon", c)
        self._solve_raw()

    # ---------------------------------------------------------------- diagnostics
    def _column(self, region: str) -> tuple[np.ndarray, np.ndarray]:
        d, dev = self._d, self.device
        x = np.array(d.get_node_model_values(device=dev, region=region, name="x"))
        y = np.array(d.get_node_model_values(device=dev, region=region, name="y"))
        v = np.array(d.get_node_model_values(device=dev, region=region, name="Potential"))
        sel = np.abs(x - self.geometry_cm["x_mid"]) < 1.0e-10
        order = np.argsort(y[sel])
        return y[sel][order], v[sel][order]

    def psi_metrics(self) -> dict[str, float]:
        """Flux-weighted psi_eff (s = polarity) and area-mean psi on the mid-gate column."""
        y, psi = self._column("silicon")
        s, ut = float(self.p.polarity), self.p.ut
        a = s * psi / ut
        m = a.max()
        w = np.exp(a - m)
        mean_w = float(np.trapezoid(w, y) / (y[-1] - y[0]))
        eff = s * ut * (math.log(mean_w) + m)
        return {
            "psi_eff_V": eff,
            "psi_area_mean_V": float(np.trapezoid(psi, y) / (y[-1] - y[0])),
            "psi_spread_Ut": float((psi.max() - psi.min()) / ut),
        }

    def contact_charge_and_free(self) -> dict[str, float]:
        """Summed contact charge and free silicon charge, both C per cm of depth."""
        d, dev = self._d, self.device
        qc = sum(
            d.get_contact_charge(device=dev, contact=c, equation="PotentialEquation")
            for c in ("source", "drain", "gate_top", "gate_bot")
        )
        n = np.array(d.get_node_model_values(device=dev, region="silicon", name="Electrons"))
        h = np.array(d.get_node_model_values(device=dev, region="silicon", name="Holes"))
        nd = np.array(d.get_node_model_values(device=dev, region="silicon", name="NetDoping"))
        vol = np.array(d.get_node_model_values(device=dev, region="silicon", name="NodeVolume"))
        q_free = float(ana.Q_C * np.sum((h - n + nd) * vol))
        return {"contact_sum": float(qc), "free": q_free}

    def d_continuity(self) -> dict[str, float]:
        """eps_il E_il vs eps_fe E_fe + P_y on each film face at mid-gate (relative to |D|)."""
        d, dev = self._d, self.device
        out: dict[str, float] = {}
        for side, il, fe in (("top", "top_ox", "top_fe"), ("bottom", "bot_ox", "bot_fe")):
            if fe not in self.fe_regions:
                continue
            ey = []
            for r in (il, fe):
                y, v = self._column(r)
                ey.append(-(v[-1] - v[0]) / (y[-1] - y[0]))
            eps_il = d.get_parameter(device=dev, region=il, name="Permittivity")
            eps_fe = d.get_parameter(device=dev, region=fe, name="Permittivity")
            d_il = eps_il * ey[0]
            d_fe = eps_fe * ey[1] + self._py_C_cm2(side)
            out[side] = abs(d_il - d_fe) / max(abs(d_il), abs(d_fe), 1e-30)
        return out


# ------------------------------------------------------------------------------ extraction
def make_params(
    zcfg: dict[str, Any],
    rcfg: dict[str, Any],
    polarity: int,
    til: float | None = None,
    dphi: float = 0.0,
) -> Any:
    p = zy.params_from_config(zcfg, t_ox_m=til or rcfg["stack"]["t_il_m"], dphi_gate_V=dphi)
    return p if polarity == 1 else p.mirrored()


def _cur(curve: dict[str, Any]) -> np.ma.MaskedArray:
    s = curve["currents_A_per_m"]
    return s["id_A_per_m"] if s else np.ma.masked_all(len(curve["sweep_V"]))


def vth_from_curve(curve: dict[str, Any], zcfg: dict[str, Any], polarity: int) -> dict[str, Any]:
    nz = zcfg["normalisation"]
    cur = _cur(curve)
    if int((~np.ma.getmaskarray(cur)).sum()) < 2:
        return {"status": "FAILED", "Vth_V": None, "reason": "fewer than two valid points"}
    return ext.extract_vth_constant_current(
        curve["sweep_V"], cur, polarity=polarity,
        i0_per_w_over_l_A=nz["I0_per_W_over_L_A"], w_eff_m=nz["W_eff_m"],
        l_g_m=zcfg["device"]["L_g_m"], cfg_hash=ext.config_hash(zcfg),
    )  # fmt: skip


def grid_stage1(rcfg: dict[str, Any], polarity: int) -> list[float]:
    s = rcfg["extraction"]["stage1_locate"]
    n = int(round((s["vg_stop_V"] - s["vg_start_V"]) / s["vg_step_V"])) + 1
    return [polarity * round(s["vg_start_V"] + k * s["vg_step_V"], 12) for k in range(n)]


def grid_stage2(rcfg: dict[str, Any], polarity: int, vth1: float) -> tuple[float, list[float]]:
    s = rcfg["extraction"]["stage2_window"]
    c = round(vth1 / s["step_V"]) * s["step_V"]
    n = s["points"]
    if polarity == 1:
        g = [c - s["half_width_V"] + s["step_V"] * k for k in range(n)]
    else:
        g = [c + s["half_width_V"] - s["step_V"] * k for k in range(n)]
    return c, [round(v, 12) for v in g]


class Case:
    """One geometry (films, polarity, mesh level); builds devices on demand."""

    def __init__(
        self,
        zcfg: dict[str, Any],
        rcfg: dict[str, Any],
        films: tuple[str, ...],
        polarity: int,
        mesh_scale: float = 1.0,
        til: float | None = None,
        pol_term: bool = True,
        dphi: float = 0.0,
    ) -> None:
        self.zcfg, self.rcfg, self.films, self.pol = zcfg, rcfg, films, polarity
        self.mesh_scale, self.til, self.pol_term, self.dphi = mesh_scale, til, pol_term, dphi
        self.vd = polarity * rcfg["read_condition"]["vd_V"]
        self.center: float | None = None
        self.window: list[float] | None = None
        self.vth1: float | None = None

    def device(self, dP_uC: float, pol_term: bool | None = None, dphi: float | None = None) -> Any:
        st = self.rcfg["stack"]
        p = make_params(self.zcfg, self.rcfg, self.pol, self.til,
                        self.dphi if dphi is None else dphi)  # fmt: skip
        return RoutePDevice(
            p, films=self.films, t_fe_m=st["t_fe_m"], eps_r_fe=st["eps_r_fe"],
            dP_C_m2=dP_uC * UC_CM2_TO_C_M2,
            pol_term=self.pol_term if pol_term is None else pol_term,
            mesh_scale=self.mesh_scale,
        )  # fmt: skip

    def sweep(self, dev: Any, grid: list[float]) -> dict[str, Any]:
        return zy.sweep_id_vg(dev, grid, self.vd)

    def locate(self) -> dict[str, Any]:
        dev = self.device(0.0)
        try:
            cur = self.sweep(dev, grid_stage1(self.rcfg, self.pol))
        finally:
            dev.close()
        r = vth_from_curve(cur, self.zcfg, self.pol)
        if r["Vth_V"] is not None:
            self.vth1 = r["Vth_V"]
            self.center, self.window = grid_stage2(self.rcfg, self.pol, r["Vth_V"])
        return {"status": r["status"], "vth_stage1_V": r["Vth_V"], "centre_V": self.center}

    def vth(
        self,
        dP_uC: float,
        pol_term: bool | None = None,
        dphi: float | None = None,
        diag: bool = False,
    ) -> dict[str, Any]:
        if self.window is None:
            return {"status": "NOT_LOCATED", "Vth_V": None}
        t0 = time.time()
        dev = self.device(dP_uC, pol_term, dphi)
        try:
            cur = self.sweep(dev, self.window)
            r = vth_from_curve(cur, self.zcfg, self.pol)
            out = {
                "status": r["status"], "Vth_V": r["Vth_V"],
                "n_gap_points": int(sum(s != "OK" for s in cur["point_status"])),
                "seconds": round(time.time() - t0, 1),
            }  # fmt: skip
            if diag and cur["status"] != "FAILED":
                out["d_continuity_rel"] = dev.d_continuity()
            return out
        finally:
            dev.close()

    def _psi_at(self, dev: Any, vg: float) -> dict[str, float] | None:
        if not (dev.goto(vg, 0.0) and dev.goto(vg, self.vd)):
            return None
        return dev.psi_metrics()

    def k_alpha(self, vg_read: float) -> dict[str, Any]:
        """alpha_g and K_psi by central differences at (Vg_read, Vd); same device as transport."""
        m, k_uc = self.rcfg["mapping"], self.rcfg["polarization"]["k_step_uC_cm2"]
        out: dict[str, Any] = {"vg_read_V": vg_read, "vd_V": self.vd}
        dev = self.device(0.0)
        try:
            base = self._psi_at(dev, vg_read)
            if base is None:
                return {**out, "status": "NONCONVERGED"}
            snap0 = dev.contact_charge_and_free()
            res: dict[float, dict[str, float]] = {0.0: base}
            for h in (0.005, 0.010, -0.005, -0.010):
                if not dev.goto(vg_read + h, self.vd):
                    return {**out, "status": "NONCONVERGED"}
                res[h] = dev.psi_metrics()
                if h == 0.010:
                    snap_dvg = dev.contact_charge_and_free()
            a10 = (res[0.010]["psi_eff_V"] - res[-0.010]["psi_eff_V"]) / 0.020
            a5 = (res[0.005]["psi_eff_V"] - res[-0.005]["psi_eff_V"]) / 0.010
            a10_am = (res[0.010]["psi_area_mean_V"] - res[-0.010]["psi_area_mean_V"]) / 0.020
        finally:
            dev.close()
        ps = {}
        snap_p = None
        for sgn in (+1, -1):
            d2 = self.device(sgn * k_uc)
            try:
                r = self._psi_at(d2, vg_read)
                if r is None:
                    return {**out, "status": "NONCONVERGED"}
                ps[sgn] = r
                if sgn == 1:
                    snap_p = d2.contact_charge_and_free()
            finally:
                d2.close()
        k_si = 2 * k_uc * UC_CM2_TO_C_M2
        K = (ps[1]["psi_eff_V"] - ps[-1]["psi_eff_V"]) / k_si
        K_am = (ps[1]["psi_area_mean_V"] - ps[-1]["psi_area_mean_V"]) / k_si
        rel_unc = abs(a10 - a5) / abs(a10) if a10 != 0 else 1.0e300
        ok = abs(a10) > m["alpha_min"] and rel_unc <= m["alpha_max_relative_uncertainty"]
        return {
            **out, "status": "OK" if ok else "ALPHA_UNRESOLVED",
            "alpha_g": a10, "alpha_g_step5mV": a5, "alpha_rel_uncertainty": rel_unc,
            "K_psi_V_m2_per_C": K, "alpha_g_area_mean": a10_am, "K_psi_area_mean": K_am,
            "psi_spread_Ut": base["psi_spread_Ut"],
            "area_mean_valid": base["psi_spread_Ut"] <= m["area_mean_spread_threshold_Ut"],
            "gauss": {"snap0": snap0, "snap_dVg": snap_dvg, "snap_dP": snap_p},
        }  # fmt: skip


def map_dvth(K: float | None, alpha: float | None, dP_uC: float, status: str) -> float | None:
    """F1-informed map dVth = -K dP / alpha_g (sign_applied = +1); null unless status OK."""
    if status != "OK" or K is None or alpha is None or alpha == 0:
        return None
    v = -K * dP_uC * UC_CM2_TO_C_M2 / alpha
    return v if math.isfinite(v) else None


def gci(f_coarse: float, f_med: float, f_fine: float, r: float, fs: float,
        clip: tuple[float, float]) -> dict[str, Any]:  # fmt: skip
    d32, d21 = f_coarse - f_med, f_med - f_fine
    if d21 == 0.0 and d32 == 0.0:
        return {"status": "converged_exact", "p": None, "gci_V": 0.0}
    monotone = d21 != 0.0 and d32 / d21 > 0.0
    if monotone:
        p = min(max(math.log(d32 / d21) / math.log(r), clip[0]), clip[1])
        status = "ok"
    else:
        p, status = clip[0], "non_monotone"
    return {"status": status, "p": p, "gci_V": fs * abs(d21) / (r**p - 1.0)}


def tol_ok(measured: float | None, ref: float | None, absv: float, rel: float) -> bool | None:
    if measured is None or ref is None:
        return None
    return abs(measured) <= max(absv, rel * abs(ref))


# --------------------------------------------------------------------------------- groups
def run_group(name: str, zcfg: dict[str, Any], rcfg: dict[str, Any]) -> dict[str, Any]:
    """Run one group; backend errors become a recorded status (never zero, never a pickling crash)."""
    t0 = time.time()
    try:
        return _run_group(name, zcfg, rcfg)
    except BaseException as exc:
        return {
            "group": name,
            "error": f"{type(exc).__name__}: {exc}",
            "seconds": round(time.time() - t0, 1),
        }


def _run_group(name: str, zcfg: dict[str, Any], rcfg: dict[str, Any]) -> dict[str, Any]:
    t0 = time.time()
    lv = rcfg["polarization"]
    levels = sorted(set(lv["levels_gating_uC_cm2"] + lv["levels_probe_uC_cm2"]))
    out: dict[str, Any] = {"group": name}

    def standard(case: Case, lvls: list[float], with_ka: bool = True, diag: bool = False) -> None:
        out["locate"] = case.locate()
        out["vth"] = {}
        for x in lvls:
            out["vth"][str(x)] = case.vth(x, diag=diag and x != 0.0)
        v0 = out["vth"].get("0.0", {}).get("Vth_V")
        if with_ka and v0 is not None:
            out["k_alpha"] = case.k_alpha(v0)

    if name == "n_both":
        c = Case(zcfg, rcfg, ("top", "bottom"), 1)
        standard(c, levels, diag=True)
        out["vth"]["term_off"] = c.vth(0.0, pol_term=False)
        v0 = out["vth"]["0.0"].get("Vth_V")
        v1 = out["vth"]["1.0"].get("Vth_V")
        if v0 is not None and v1 is not None:
            out["route_O"] = c.vth(0.0, dphi=v1 - v0)
    elif name == "n_top":
        standard(Case(zcfg, rcfg, ("top",), 1), [0.0, 1.0])
    elif name == "n_bottom":
        standard(Case(zcfg, rcfg, ("bottom",), 1), [0.0, 1.0])
    elif name == "p_both":
        standard(Case(zcfg, rcfg, ("top", "bottom"), -1), [-1.0, 0.0, 1.0])
    elif name == "control":
        c = Case(zcfg, rcfg, (), 1, til=1.5e-9)
        out["locate"] = c.locate()
        out["route_p_builder"] = c.vth(0.0)
        zdev = zy.MosfetZY(make_params(zcfg, rcfg, 1, 1.5e-9))
        try:
            curve = zy.sweep_id_vg(zdev, c.window, c.vd) if c.window else None
        finally:
            zdev.close()
        out["mosfet_zy"] = (
            vth_from_curve(curve, zcfg, 1) if curve else {"status": "NOT_LOCATED", "Vth_V": None}
        )
    elif name == "n_top_diag":  # post-hoc diagnostic, NOT pre-registered, not gated
        standard(Case(zcfg, rcfg, ("top",), 1), [-1.0, -0.5, 0.0, 0.5, 1.0, 2.0])
    elif name in ("mesh_coarse", "mesh_fine"):
        # DEVIATION 1 (see ROUTE_P.md): exact 2/3 raises a DEVSIM mesh FPE; use 4 decimals (0.6667)
        ms = round(rcfg["cases"]["mesh_levels"]["mesh_scale"][0 if name == "mesh_coarse" else 2], 4)
        standard(Case(zcfg, rcfg, ("top", "bottom"), 1, mesh_scale=ms), [0.0, 1.0], with_ka=False)
    else:
        raise ValueError(name)
    out["seconds"] = round(time.time() - t0, 1)
    return out


GROUPS = ("n_both", "n_top", "n_bottom", "p_both", "control", "mesh_coarse", "mesh_fine")


def _dv(g: dict[str, Any], x: float) -> float | None:
    v = g.get("vth", {})
    a, b = v.get("0.0", {}).get("Vth_V"), v.get(str(x), {}).get("Vth_V")
    return None if a is None or b is None else b - a


def _chk(
    cid: str, passed: bool | None, measured: Any, limit: Any, note: str = ""
) -> dict[str, Any]:
    return {"id": cid, "status": "NOT_EVALUATED" if passed is None else ("PASS" if passed else "FAIL"),
            "measured": measured, "limit": limit, "note": note}  # fmt: skip


def evaluate(res: dict[str, Any], rcfg: dict[str, Any]) -> list[dict[str, Any]]:  # noqa: C901
    t = rcfg["tolerances"]
    n, top, bot, p, ctl = (
        res.get(k, {}) for k in ("n_both", "n_top", "n_bottom", "p_both", "control")
    )
    chk: list[dict[str, Any]] = []

    # A1
    on, off = (
        n.get("vth", {}).get("0.0", {}).get("Vth_V"),
        n.get("vth", {}).get("term_off", {}).get("Vth_V"),
    )
    d = None if on is None or off is None else abs(on - off)
    chk.append(
        _chk(
            "A1_zero_P_identity",
            None if d is None else d <= t["zero_P_identity_V"],
            d,
            t["zero_P_identity_V"],
        )
    )
    # A2
    a, b = ctl.get("route_p_builder", {}).get("Vth_V"), ctl.get("mosfet_zy", {}).get("Vth_V")
    d = None if a is None or b is None else abs(a - b)
    chk.append(
        _chk(
            "A2_no_film_control",
            None if d is None else d <= t["no_film_control_V"],
            d,
            t["no_film_control_V"],
        )
    )
    # A3 sign
    sg = {x: _dv(n, x) for x in (-1.0, -0.5, 0.5, 1.0)}
    ok = None if any(v is None for v in sg.values()) else all(v * x < 0 for x, v in sg.items())
    chk.append(_chk("A3_sign", ok, sg, "sign(dVth) = -sign(dP)"))
    # A4
    odd = {}
    for x in (0.5, 1.0):
        pp, mm = sg[x], sg[-x]
        odd[str(x)] = None if pp is None or mm is None else abs(pp + mm)
        odd[str(x) + "_ok"] = (
            None
            if pp is None or mm is None
            else abs(pp + mm) <= max(t["odd_abs_V"], t["odd_rel"] * abs(pp))
        )
    vals = [odd["0.5_ok"], odd["1.0_ok"]]
    chk.append(
        _chk(
            "A4_odd_symmetry",
            None if None in vals else all(vals),
            odd,
            [t["odd_abs_V"], t["odd_rel"]],
        )
    )
    # A5
    lin = {}
    for s in (1.0, -1.0):
        d1, d2 = _dv(n, s), _dv(n, 0.5 * s)
        lin[str(s)] = None if d1 is None or d2 is None else abs(d1 - 2 * d2)
        lin[str(s) + "_ok"] = (
            None
            if d1 is None or d2 is None
            else abs(d1 - 2 * d2) <= max(t["linearity_abs_V"], t["linearity_rel"] * abs(d1))
        )
    d2p, d1p = _dv(n, 2.0), _dv(n, 1.0)
    lin["probe_2.0_informational"] = None if d2p is None or d1p is None else abs(d2p - 2 * d1p)
    vals = [lin["1.0_ok"], lin["-1.0_ok"]]
    chk.append(
        _chk(
            "A5_linearity",
            None if None in vals else all(vals),
            lin,
            [t["linearity_abs_V"], t["linearity_rel"]],
        )
    )
    # A6
    mir = {}
    for x in (1.0, -1.0):
        dp, dn = _dv(p, x), _dv(n, -x)
        mir[str(x)] = None if dp is None or dn is None else abs(dp + dn)
    vals = [None if v is None else v <= t["mirror_np_abs_V"] for v in mir.values()]
    chk.append(_chk("A6_np_mirror", None if None in vals else all(vals), mir, t["mirror_np_abs_V"]))
    # A7 differential Gauss
    ka = n.get("k_alpha", {}).get("gauss")
    if ka:

        def resid(sa: dict[str, float], sb: dict[str, float], s: float) -> tuple[float, float]:
            dq, df = sb["contact_sum"] - sa["contact_sum"], sb["free"] - sa["free"]
            return abs(dq - s * df), abs(dq)

        best = min((1.0, -1.0), key=lambda s: resid(ka["snap0"], ka["snap_dVg"], s)[0])
        rc, mc = resid(ka["snap0"], ka["snap_dVg"], best)
        rp, mp = resid(ka["snap0"], ka["snap_dP"], best)
        ctl_ok = mc > 0 and rc / mc <= t["gauss_differential_rel"]
        p_ok = mp > 0 and rp / mp <= t["gauss_differential_rel"]
        chk.append(_chk("A7_gauss_differential", bool(ctl_ok and p_ok),
                        {"s": best, "control_rel": rc / mc if mc else None, "dP_rel": rp / mp if mp else None},
                        t["gauss_differential_rel"]))  # fmt: skip
    else:
        chk.append(_chk("A7_gauss_differential", None, None, t["gauss_differential_rel"]))
    # A8
    dc = [n.get("vth", {}).get(k, {}).get("d_continuity_rel") for k in ("1.0", "-1.0")]
    if all(dc):
        vals_ = [v for dd in dc for v in dd.values()]
        chk.append(
            _chk("A8_d_continuity", max(vals_) <= t["d_continuity_rel"], dc, t["d_continuity_rel"])
        )
    else:
        chk.append(_chk("A8_d_continuity", None, dc, t["d_continuity_rel"]))
    # A9
    dt, db = _dv(top, 1.0), _dv(bot, 1.0)
    chk.append(_chk("A9_top_bottom_mirror", tol_ok(None if dt is None or db is None else dt - db, dt,
                    t["top_bottom_mirror_abs_V"], t["top_bottom_mirror_rel"]), [dt, db], None))  # fmt: skip
    # A10
    dn = _dv(n, 1.0)
    chk.append(_chk("A10_superposition", tol_ok(None if None in (dn, dt, db) else dn - dt - db, dn,
                    t["superposition_abs_V"], t["superposition_rel"]), [dn, dt, db], None))  # fmt: skip

    # A11 / A12 mapping
    def mapping(g: dict[str, Any], lvls: list[float]) -> dict[str, Any]:
        ka_ = g.get("k_alpha", {})
        rows = {}
        for x in lvls:
            dtr = _dv(g, x)
            dmap = map_dvth(
                ka_.get("K_psi_V_m2_per_C"), ka_.get("alpha_g"), x, ka_.get("status", "NONE")
            )
            resid_ = None if dtr is None or dmap is None else dtr - dmap
            rows[str(x)] = {"dVth_transport_V": dtr, "dVth_map_V": dmap, "residual_V": resid_,
                            "pass": tol_ok(resid_, dmap, t["map_abs_V"], t["map_rel"])}  # fmt: skip
        return rows

    for cid, g, lv_ in (("A11_mapping_agreement_n_both", n, [-1.0, -0.5, 0.5, 1.0]),
                        ("A11_mapping_agreement_n_top", top, [1.0]),
                        ("A11_mapping_agreement_n_bottom", bot, [1.0]),
                        ("A12_mapping_agreement_p", p, [-1.0, 1.0])):  # fmt: skip
        rows = mapping(g, lv_)
        ps = [r["pass"] for r in rows.values()]
        chk.append(_chk(cid, None if None in ps else all(ps), rows, [t["map_abs_V"], t["map_rel"]]))
    # A13 GCI
    mc_, mf_ = res.get("mesh_coarse", {}), res.get("mesh_fine", {})
    f = (_dv(mc_, 1.0), _dv(n, 1.0), _dv(mf_, 1.0))
    if None in f:
        chk.append(_chk("A13_gci", None, list(f), None))
    else:
        r_ = rcfg["cases"]["mesh_levels"]["refinement_ratio"]
        gi = gci(f[0], f[1], f[2], r_, t["gci_safety_factor"], tuple(t["gci_order_clip"]))
        lim = max(t["gci_abs_V"], t["gci_rel"] * abs(f[2]))
        chk.append(_chk("A13_gci", gi["gci_V"] <= lim, {"dVth_levels_V": list(f), **gi}, lim))
    # A14
    stat = [
        (k, v.get("status"), v.get("n_gap_points"))
        for k, g in res.items()
        if isinstance(g, dict)
        for v in g.get("vth", {}).values()
    ]
    bad = [s for s in stat if s[1] != "OK" or s[2]]
    chk.append(_chk("A14_all_statuses_ok", not bad, bad, 0))
    return chk


def run_all(
    jobs: int, groups: tuple[str, ...] = GROUPS, merge: Path | None = None
) -> dict[str, Any]:
    import multiprocessing as mp

    zcfg = zy.load_config()
    rcfg = load_rp_config()
    t0 = time.time()
    res: dict[str, Any] = json.loads(merge.read_text())["groups"] if merge else {}
    with ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn")) as ex:
        futs = {g: ex.submit(run_group, g, zcfg, rcfg) for g in groups}
        for g, f in futs.items():
            try:
                res[g] = f.result()
            except BaseException as exc:  # recorded, never zero
                res[g] = {"group": g, "error": f"{type(exc).__name__}: {exc}"}
    checks = evaluate(res, rcfg)
    ok, ver = zy.devsim_status()
    return {
        "is_fixture": True, "classification": "assumed", "model_level": "F1-informed F0",
        "quantum_confinement": "classical_only",
        "backend": {"name": "devsim", "available": ok, "version": ver},
        "route_p_config_sha256": ext.config_hash(rcfg), "mosfet_zy_config_sha256": ext.config_hash(zcfg),
        "groups": res, "checks": checks, "wall_seconds": round(time.time() - t0, 1),
        "mapping_scope_note": rcfg["claims_scope"],
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument(
        "--merge", type=Path, default=None, help="existing report whose other groups are kept"
    )
    a = ap.parse_args(argv)
    rep = run_all(a.jobs, tuple(a.groups.split(",")), a.merge)
    a.json.write_text(json.dumps(rep, indent=1, default=str, allow_nan=False))
    for c in rep["checks"]:
        print(f"{c['id']:36s} {c['status']}")
    print("wall_seconds", rep["wall_seconds"])
    return 0 if all(c["status"] == "PASS" for c in rep["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
