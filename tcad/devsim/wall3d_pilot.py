"""3D wall pilot, Tier P (3D Poisson, frozen quasi-Fermi levels) on the Kuhn path.

Fidelity: F0 numerics, frozen-QF proxy, NOT transport. Fixture parameters (`is_fixture: true`,
`classification: assumed`). Every definition, level and tolerance is frozen in
`wall3d_pilot_config.json` (sha256 in WALL3D_PILOT.md), committed before the first run; this module
only implements it. It computes no I-V and makes no G3 transport claim.

Observable: `psi_eff = Ut ln( sum_i w_i exp(psi_i/Ut) / sum_i w_i )` over the silicon nodes of the
plane z = L_g/2 (n device, s = +1). `dVth_3D` = Vg* - Vg_read, with Vg* the gate bias that restores
the baseline psi_eff(Vg_read; no perturbation) on the same mesh (secant, 15 iterations, 1e-6 V).
Perturbations: V1 route-P polarization dP (bound surface charge +dP on the channel-side face of the
HZO film, lumped on the face nodes with the dual face area), or B2 trim voltage dV_trim.
Units: DEVSIM cm, V, C/cm^2 inside; dP in uC/cm^2 and nm at the boundary.
Run (WSL): python tcad/devsim/wall3d_pilot.py --variant v1 --json docs/software/wall3d_pilot_v1.json
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
import uuid
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "wall3d_pilot_config.json"
FROZEN_SHA256 = "46528c6202e7a2c9e6e5524c4617c381e66727ae73f4ef9d5320baa5651edf40"
NM = 1.0e-7  # nm -> cm


def _probe() -> Any:
    key = "wall3d_probe_pilot"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / "wall3d_probe.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def load_config() -> tuple[dict[str, Any], str]:
    """Read the frozen config; returns (config, sha256 of the LF-normalised bytes)."""
    raw = CONFIG_PATH.read_bytes().replace(b"\r\n", b"\n")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def g3_pass(measured: float | None, ref: float) -> bool | None:
    """|measured - ref| <= max(1 mV, 5 % |ref|); None if the measurement is missing."""
    if measured is None:
        return None
    return abs(measured - ref) <= max(1.0e-3, 0.05 * abs(ref))


def _dual_widths(coords: list[float]) -> dict[float, float]:
    """Trapezoid dual width of each coordinate of a sorted 1D grid (end nodes get half)."""
    u = sorted(set(round(c, 12) for c in coords))
    out: dict[float, float] = {}
    for i, c in enumerate(u):
        lo = (u[i] - u[i - 1]) / 2 if i > 0 else 0.0
        hi = (u[i + 1] - u[i]) / 2 if i < len(u) - 1 else 0.0
        out[c] = lo + hi
    return out


class PilotDevice:
    """One DEVSIM device (variant V1, B1 or B2) on a Kuhn mesh at target size h."""

    def __init__(self, cfg: dict[str, Any], variant: str, h_nm: float, workdir: Path) -> None:
        import devsim as d
        from devsim.python_packages.model_create import (
            CreateContactNodeModel,
            CreateContinuousInterfaceModel,
            CreateEdgeModel,
            CreateEdgeModelDerivatives,
            CreateNodeModel,
            CreateNodeModelDerivative,
            CreateSolution,
        )

        pr = _probe()
        self.d, self.cfg, self.variant, self.h_nm = d, cfg, variant, h_nm
        g = cfg["geometry_nm"]
        self.geo = pr.WallGeometry(
            width_nm=g["width"],
            thickness_nm=g["thickness"],
            gate_len_nm=g["gate_len"],
            sd_len_nm=g["sd_len"],
            gate_ox_nm=g["gate_ox"],
            wall_sep_nm=g["wall_sep"],
            hzo_nm=g["hzo"],
        )
        wf = cfg["doping_and_workfunctions"]
        self.vt = pr.KB_EV * cfg["tier_p"]["temperature_K"]
        self.phi_i, self.phi_g = wf["phi_i_V"], wf["phi_m_gate_V"]
        self.phi_t = wf["phi_m_trim_V"].get(variant)
        self.newton = dict(cfg["solver"]["newton"])
        workdir.mkdir(parents=True, exist_ok=True)
        tag = uuid.uuid4().hex[:8]
        self.mesh_name, self.device = f"pil_mesh_{tag}", f"pil_dev_{tag}"
        msh = workdir / f"pilot_{variant}_{h_nm:g}.msh"
        self.stats = pr.build_wall_mesh_kuhn(
            self.geo,
            h_nm,
            msh,
            1.0,
            variant=variant,
            mid_plane=True,
            b1_wall_nm=g["b1_passive_wall"],
        )
        dev, mesh = self.device, self.mesh_name
        wall_region = "wall_pass" if variant == "B1" else "wall_sep"
        eps_r = cfg["materials_eps_r"]
        regions = {"silicon": eps_r["si"], "gate_ox": eps_r["hfo2"], wall_region: eps_r["sio2"]}
        if variant != "B1":
            regions["hzo"] = eps_r["hzo"]
        self.regions = regions
        t_imp = time.perf_counter()
        d.create_gmsh_mesh(file=str(msh), mesh=mesh)
        for name in regions:
            d.add_gmsh_region(
                mesh=mesh,
                gmsh_name=name,
                region=name,
                material="Silicon" if name == "silicon" else "Oxide",
            )
        contacts = {"source": "silicon", "drain": "silicon", "gate": "gate_ox"}
        if variant != "B1":
            contacts["trim"] = "hzo"
        for c, region in contacts.items():
            d.add_gmsh_contact(mesh=mesh, gmsh_name=c, region=region, name=c, material="metal")
        pairs = {"if_gate_ox_silicon": ("gate_ox", "silicon")}
        if variant == "B1":
            pairs["if_silicon_wall_pass"] = ("silicon", "wall_pass")
        else:
            pairs["if_silicon_wall_sep"] = ("silicon", "wall_sep")
            pairs["if_hzo_wall_sep"] = ("hzo", "wall_sep")
        for i, (r0, r1) in pairs.items():
            d.add_gmsh_interface(mesh=mesh, gmsh_name=i, region0=r0, region1=r1, name=i)
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        self.import_seconds = time.perf_counter() - t_imp
        self.coupling = [pr.coupling_report(dev, r) for r in regions]

        ni = wf["ni_m3"] * 1e-6
        nb, nsd = wf["body_p_m3"] * 1e-6, wf["sd_n_m3"] * 1e-6
        lg_cm, w_cm = self.geo.gate_len_nm * NM, wf["junction_width_nm"] * NM
        for param, val in (("V_t", self.vt), ("n_i", ni), ("q", pr.Q_C), ("SurfSigma", 0.0)):
            d.set_parameter(device=dev, name=param, value=val)
        for region, er in regions.items():
            d.set_parameter(
                device=dev, region=region, name="Permittivity", value=er * pr.EPS0_F_PER_CM
            )
            CreateSolution(dev, region, "Potential")
            ef = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
            CreateEdgeModel(dev, region, "ElectricField", ef)
            CreateEdgeModelDerivatives(dev, region, "ElectricField", ef, "Potential")
            flux = "Permittivity*ElectricField"
            CreateEdgeModel(dev, region, "PotentialEdgeFlux", flux)
            CreateEdgeModelDerivatives(dev, region, "PotentialEdgeFlux", flux, "Potential")
            kw: dict[str, Any] = {}
            if region == "silicon":
                c = f"0.5*(tanh(z/{w_cm}) - tanh((z-{lg_cm})/{w_cm}))"
                CreateNodeModel(dev, region, "NetDoping", f"{nsd}*(1-{c}) - {nb}*{c}")
                CreateNodeModel(dev, region, "Electrons", "n_i*exp(Potential/V_t)")
                CreateNodeModel(dev, region, "Holes", "n_i*exp(-Potential/V_t)")
                CreateNodeModelDerivative(
                    dev, region, "Electrons", "n_i*exp(Potential/V_t)", "Potential"
                )
                CreateNodeModelDerivative(
                    dev, region, "Holes", "n_i*exp(-Potential/V_t)", "Potential"
                )
                rho = "-q*(Holes - Electrons + NetDoping)"
                CreateNodeModel(dev, region, "PotentialNodeCharge", rho)
                CreateNodeModelDerivative(dev, region, "PotentialNodeCharge", rho, "Potential")
                CreateNodeModel(dev, region, "PotentialInit", "V_t*asinh(NetDoping/(2*n_i))")
                d.set_node_values(
                    device=dev, region=region, name="Potential", init_from="PotentialInit"
                )
                kw["node_model"] = "PotentialNodeCharge"
            elif region == "hzo":
                # route-P bound charge: model value is -sigma*shape; the equation multiplies by
                # NodeVolume, and shape = dual face area / NodeVolume, so charge = sigma * A_node
                CreateNodeModel(dev, region, "FixedShape", "0")
                CreateNodeModel(dev, region, "FixedCharge", "-SurfSigma*FixedShape")
                kw["node_model"] = "FixedCharge"
            d.equation(
                device=dev,
                region=region,
                name="PotentialEquation",
                variable_name="Potential",
                edge_model="PotentialEdgeFlux",
                variable_update="log_damp",
                **kw,
            )
        d.set_parameter(device=dev, name="gate_bc_value", value=0.0)
        d.set_parameter(device=dev, name="trim_bc_value", value=0.0)
        for c in contacts:
            if c in ("source", "drain"):
                expr = "Potential - V_t*asinh(NetDoping/(2*n_i))"
            else:
                expr = f"Potential - {c}_bc_value"
            CreateContactNodeModel(dev, c, f"{c}_bc", expr)
            CreateContactNodeModel(dev, c, f"{c}_bc:Potential", "1")
            d.contact_equation(
                device=dev,
                contact=c,
                name="PotentialEquation",
                node_model=f"{c}_bc",
                edge_charge_model="PotentialEdgeFlux",
            )
        for i in pairs:
            nm = CreateContinuousInterfaceModel(dev, i, "Potential")
            d.interface_equation(
                device=dev,
                interface=i,
                name="PotentialEquation",
                interface_model=nm,
                type="continuous",
            )
        self._plane_weights()
        if variant != "B1":
            self._face_shape()
        self.state = (float("nan"), 0.0, 0.0)  # (Vg, dV_trim, dP uC/cm^2) of the last solve
        self.n_solves = 0

    # ------------------------------------------------------------------ geometry helpers
    def _nodes(self, region: str, name: str) -> list[float]:
        return list(self.d.get_node_model_values(device=self.device, region=region, name=name))

    def _plane_weights(self) -> None:
        """Dual areas of the silicon nodes on z = L_g/2 (weights for psi_eff)."""
        x, y, z = (self._nodes("silicon", n) for n in ("x", "y", "z"))
        z_mid = 0.5 * self.geo.gate_len_nm * NM
        idx = [i for i in range(len(z)) if abs(z[i] - z_mid) < 1e-4 * NM]
        if not idx:
            raise RuntimeError("no grid plane at z = L_g/2")
        wx = _dual_widths([x[i] for i in idx])
        wy = _dual_widths([y[i] for i in idx])
        self.plane_idx = idx
        self.plane_w = [wx[round(x[i], 12)] * wy[round(y[i], 12)] for i in idx]

    def _face_shape(self) -> None:
        """FixedShape = dual face area / NodeVolume on the channel-side face of the HZO film."""
        g = self.geo
        x_face = (g.width_nm + g.wall_sep_nm) * NM
        x, y, z = (self._nodes("hzo", n) for n in ("x", "y", "z"))
        vol = self._nodes("hzo", "NodeVolume")
        idx = [i for i in range(len(x)) if abs(x[i] - x_face) < 1e-4 * NM]
        wy = _dual_widths([y[i] for i in idx])
        wz = _dual_widths([z[i] for i in idx])
        shape = [0.0] * len(x)
        total = 0.0
        for i in idx:
            a = wy[round(y[i], 12)] * wz[round(z[i], 12)]
            shape[i] = a / vol[i]
            total += a
        expect = g.thickness_nm * g.gate_len_nm * NM * NM
        if abs(total - expect) > 1e-9 * expect:
            raise RuntimeError(f"face area {total} != {expect}")
        self.d.set_node_values(device=self.device, region="hzo", name="FixedShape", values=shape)
        self.face_area_cm2 = total

    # ------------------------------------------------------------------ solving
    def _set(self, vg: float, dv: float, dp: float, newton: dict[str, Any] | None = None) -> None:
        d, dev = self.d, self.device
        d.set_parameter(device=dev, name="gate_bc_value", value=vg + self.phi_i - self.phi_g)
        if self.phi_t is not None:
            d.set_parameter(device=dev, name="trim_bc_value", value=self.phi_i - self.phi_t + dv)
        d.set_parameter(device=dev, name="SurfSigma", value=dp * 1e-6)  # uC/cm^2 -> C/cm^2
        d.solve(type="dc", **(newton or self.newton))
        self.n_solves += 1

    def goto(
        self, vg: float, dv: float = 0.0, dp: float = 0.0, newton: dict[str, Any] | None = None
    ) -> None:
        """Ramp (Vg, dV_trim, dP) from the last state in steps of at most bias_step_max_V."""
        vg0, dv0, dp0 = self.state
        if math.isnan(vg0):
            vg0 = 0.0
        step = self.cfg["solver"]["bias_step_max_V"]
        n = max(1, math.ceil(max(abs(vg - vg0), abs(dv - dv0)) / step))
        for k in range(1, n + 1):
            f = k / n
            self._set(vg0 + (vg - vg0) * f, dv0 + (dv - dv0) * f, dp0 + (dp - dp0) * f, newton)
            self.state = (vg0 + (vg - vg0) * f, dv0 + (dv - dv0) * f, dp0 + (dp - dp0) * f)

    def psi_eff(self) -> float:
        psi = self._nodes("silicon", "Potential")
        a = sum(self.plane_w)
        m = (
            sum(
                w * math.exp(psi[i] / self.vt)
                for i, w in zip(self.plane_idx, self.plane_w, strict=True)
            )
            / a
        )
        return self.vt * math.log(m)

    def eval(self, vg: float, dv: float = 0.0, dp: float = 0.0) -> float:
        self.goto(vg, dv, dp)
        return self.psi_eff()

    def find_vg(self, target: float, dv: float, dp: float, vg_read: float) -> dict[str, Any]:
        """Secant for psi_eff(Vg; dv, dp) = target. Status, never a fake zero."""
        rc = self.cfg["observable"]["root_finder"]
        tol, nmax = rc["residual_V"], rc["max_iterations"]
        try:
            va = vg_read
            ra = self.eval(va, dv, dp) - target
            hist = [(va, ra)]
            if abs(ra) <= tol:
                return {
                    "status": "converged",
                    "vg_star_V": va,
                    "dvth_V": va - vg_read,
                    "iterations": 0,
                    "residual_V": ra,
                }
            vb = va - ra / 1.0
            for it in range(1, nmax + 1):
                rb = self.eval(vb, dv, dp) - target
                hist.append((vb, rb))
                if abs(rb) <= tol:
                    return {
                        "status": "converged",
                        "vg_star_V": vb,
                        "dvth_V": vb - vg_read,
                        "iterations": it,
                        "residual_V": rb,
                    }
                if rb == ra:
                    break
                vc = vb - rb * (vb - va) / (rb - ra)
                va, ra, vb = vb, rb, vc
            return {"status": "ROOT_NOT_CONVERGED", "dvth_V": None, "history": hist}
        except Exception as exc:  # DEVSIM nonconvergence or similar: a status
            return {
                "status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:120]}",
                "dvth_V": None,
            }

    def alpha_g(self, vg_read: float, step: float) -> float:
        hi = self.eval(vg_read + step)
        lo = self.eval(vg_read - step)
        self.goto(vg_read)
        return (hi - lo) / (2 * step)

    def close(self) -> None:
        d = self.d
        if self.device in d.get_device_list():
            d.delete_device(device=self.device)
        if self.mesh_name in d.get_mesh_list():
            d.delete_mesh(mesh=self.mesh_name)


def _levels_at(
    cfg: dict[str, Any], dev: PilotDevice, levels: list[float], kind: str
) -> list[dict[str, Any]]:
    vg_read = cfg["observable"]["vg_read_V"]
    dev.goto(vg_read)
    target = dev.psi_eff()
    rows = []
    for lv in levels:
        dv, dp = (lv, 0.0) if kind == "dv" else (0.0, lv)
        t0 = time.perf_counter()
        r = dev.find_vg(target, dv, dp, vg_read)
        r.update(level=lv, seconds=time.perf_counter() - t0)
        rows.append(r)
        dev.goto(vg_read)  # return to the unperturbed state (dV = dP = 0) between levels
    return rows


def run_variant(variant: str, workdir: Path, only_h: list[float] | None = None) -> dict[str, Any]:
    cfg, sha = load_config()
    if sha != FROZEN_SHA256:
        return {"status": "not_preregistered", "reason": f"config sha256 {sha} != frozen"}
    pr = _probe()
    if not pr.backend_status()["devsim"]["available"]:
        return {"status": "unavailable"}
    obs = cfg["observable"]
    vg_read = obs["vg_read_V"]
    h_work = cfg["mesh"]["h_working_nm"]
    out: dict[str, Any] = {
        "label": cfg["label"],
        "variant": variant,
        "fidelity": "F0 numerics, frozen-QF proxy",
        "is_fixture": True,
        "classification": "assumed",
    }
    if variant == "v1":
        v1 = cfg["variants"]["V1"]
        ref = v1["V1-A"]["K_Vth_n_trim_n_V_m2_per_C"]  # V m^2/C
        core, info = v1["core_levels_uC_cm2"], v1["info_levels_uC_cm2"]
        dev = PilotDevice(cfg, "V1", h_work, workdir)
        try:
            levels = core + info
            rows = _levels_at(cfg, dev, levels, "dp")
            for r in rows:
                r["dvth_E07map_V"] = ref * r["level"] * 1e-2
                r["pass_g3"] = g3_pass(r["dvth_V"], r["dvth_E07map_V"])
            out["mesh"] = {"h_nm": h_work, **{k: dev.stats[k] for k in ("nodes", "tets")}}
            out["coupling_diagnostics"] = dev.coupling
            out["levels"] = rows
            # W1: zero perturbation after the sweep (path independence of the root finder)
            vg_read_t = vg_read
            dev.goto(vg_read_t, 0.0, 0.0)
            tgt0 = dev.psi_eff()
            out["W1_after_sweep_psi_eff_V"] = tgt0
            alpha = dev.alpha_g(vg_read, obs["alpha_g_3d"]["step_V"])
            out["alpha_g_3d_V1"] = alpha
        finally:
            dev.close()
        # baseline from a fresh path for W1 (identity)
        dev = PilotDevice(cfg, "V1", h_work, workdir)
        try:
            dev.goto(vg_read)
            tgt = dev.psi_eff()
            r0 = dev.find_vg(tgt, 0.0, 0.0, vg_read)
            dev.eval(vg_read, 0.0, 1.0)
            dev.goto(vg_read, 0.0, 0.0)  # return from +1 uC/cm^2 to zero
            tgt_back = dev.psi_eff()
            out["W1"] = {
                "identity_dvth_V": r0["dvth_V"],
                "psi_eff_baseline_V": tgt,
                "psi_eff_after_return_V": tgt_back,
                "return_diff_V": tgt_back - tgt,
                "pass": r0["dvth_V"] is not None
                and abs(r0["dvth_V"]) <= cfg["preconditions"]["W1"].get("tol_V", 1e-6)
                and abs(tgt_back - tgt) <= 1e-6,
            }
        finally:
            dev.close()
        # W2 and GCI at +1 uC/cm^2
        w2: list[dict[str, Any]] = []
        for h in cfg["mesh"]["h_levels_nm"]:
            if h == h_work and "levels" in out:
                pass
            dev = PilotDevice(cfg, "V1", h, workdir)
            try:
                row = _levels_at(cfg, dev, [1.0], "dp")[0]
                row.update(h_nm=h, nodes=dev.stats["nodes"], tets=dev.stats["tets"])
                w2.append(row)
            finally:
                dev.close()
        out["W2_levels"] = w2
        by_h = {r["h_nm"]: r for r in w2}
        h1, h2 = h_work, h_work / cfg["mesh"]["h_ratio"]
        a, b = by_h.get(h1, {}).get("dvth_V"), by_h.get(h2, {}).get("dvth_V")
        out["W2"] = {
            "dvth_h_V": a,
            "dvth_h_over_1p5_V": b,
            "diff_V": None if a is None or b is None else b - a,
            "pass": None if a is None or b is None else abs(b - a) <= 1e-3,
            "gci": _gci(
                [by_h[h].get("dvth_V") for h in cfg["mesh"]["h_levels_nm"]], cfg["mesh"]["h_ratio"]
            ),
        }
        done = [r for r in rows if r["level"] in core]
        out["W3"] = {
            "pass": (
                all(r["status"] == "converged" for r in rows if r["level"] in core)
                and all(
                    (r["dvth_V"] < 0) == (r["level"] > 0) and r["dvth_V"] != 0
                    for r in done
                    if r["dvth_V"] is not None
                )
                and all(r["dvth_V"] is not None for r in done)
            ),
        }
        out["V1-A"] = {
            "levels": [
                {k: r[k] for k in ("level", "dvth_V", "dvth_E07map_V", "pass_g3")} for r in done
            ],
            "pass": all(r["pass_g3"] is True for r in done),
        }
        out["V1-B"] = [
            {k: r[k] for k in ("level", "dvth_V", "dvth_E07map_V", "pass_g3")}
            for r in rows
            if r["level"] in info
        ]
        out["verdict"] = (
            "MET" if all(out[k]["pass"] is True for k in ("W1", "W2", "W3", "V1-A")) else "NOT MET"
        )
    elif variant == "b1":
        b1 = cfg["variants"]["B1"]
        dev = PilotDevice(cfg, "B1", h_work, workdir)
        try:
            a = dev.alpha_g(vg_read, obs["alpha_g_3d"]["step_V"])
            ref = b1["reference_alpha_g_F1"]
            out.update(
                alpha_g_3d=a,
                alpha_g_F1=ref,
                diff=a - ref,
                tol=max(0.02, 0.05 * ref),
                mesh={"h_nm": h_work, "nodes": dev.stats["nodes"]},
                coupling_diagnostics=dev.coupling,
            )
            out["pass_informational"] = abs(a - ref) <= max(0.02, 0.05 * ref)
            out["verdict"] = (
                "MET (informational)" if out["pass_informational"] else "NOT MET (informational)"
            )
        finally:
            dev.close()
    elif variant == "b2":
        b2 = cfg["variants"]["B2"]
        ref_slope = -b2["dpsi_dVtrim_F1"] / b2["alpha_g_F1"]  # V per V
        levels = b2["dV_trim_levels_V"]
        dev = PilotDevice(cfg, "B2", h_work, workdir)
        try:
            rows = _levels_at(cfg, dev, levels, "dv")
            for r in rows:
                r["dvth_F1_V"] = ref_slope * r["level"]
                r["pass_g3"] = g3_pass(r["dvth_V"], r["dvth_F1_V"])
            out["mesh"] = {"h_nm": h_work, "nodes": dev.stats["nodes"]}
            out["coupling_diagnostics"] = dev.coupling
            out["levels"] = rows
            dev.goto(vg_read)
            tgt = dev.psi_eff()
            out["W1"] = {"identity_dvth_V": dev.find_vg(tgt, 0.0, 0.0, vg_read)["dvth_V"]}
            out["W1"]["pass"] = abs(out["W1"]["identity_dvth_V"]) <= 1e-6
        finally:
            dev.close()
        w2 = []
        for h in (h_work, h_work / cfg["mesh"]["h_ratio"]):
            dev = PilotDevice(cfg, "B2", h, workdir)
            try:
                row = _levels_at(cfg, dev, [0.5], "dv")[0]
                row.update(h_nm=h, nodes=dev.stats["nodes"])
                w2.append(row)
            finally:
                dev.close()
        a, b = w2[0]["dvth_V"], w2[1]["dvth_V"]
        out["W2"] = {
            "levels": w2,
            "diff_V": None if a is None or b is None else b - a,
            "pass": None if a is None or b is None else abs(b - a) <= 1e-3,
        }
        out["W3"] = {
            "pass": all(
                r["dvth_V"] is not None and (r["dvth_V"] < 0) == (r["level"] > 0) for r in rows
            )
        }
        out["B2-rule"] = {"pass": all(r["pass_g3"] is True for r in rows)}
        out["verdict"] = (
            "MET"
            if all(out[k]["pass"] is True for k in ("W1", "W2", "W3", "B2-rule"))
            else "NOT MET"
        )
    else:
        raise ValueError(variant)
    out["status"] = "done"
    return out


def _gci(vals: list[float | None], r: float) -> dict[str, Any]:
    """Roache GCI over three levels (coarse, medium, fine); informational."""
    if any(v is None for v in vals) or len(vals) != 3:
        return {"status": "nonconverged", "reason": "missing level"}
    c, m, f = vals  # type: ignore[misc]
    e1, e2 = m - c, f - m
    if e1 == 0 or e2 == 0 or e1 * e2 < 0:
        return {"status": "nonconverged", "reason": "not monotone", "differences_V": [e1, e2]}
    ratio = e2 / e1
    if abs(ratio) >= 1.0:
        return {
            "status": "nonconverged",
            "reason": "differences do not shrink",
            "differences_V": [e1, e2],
        }
    p = math.log(abs(e1 / e2)) / math.log(r)
    gci = 1.25 * abs(e2) / (r**p - 1.0)
    return {"status": "asymptotic", "order": p, "gci_fine_V": gci, "differences_V": [e1, e2]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--variant", choices=("v1", "b1", "b2"), required=True)
    ap.add_argument("--workdir", type=Path, default=Path("wall3d_pilot_work"))
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    rep = run_variant(args.variant, args.workdir)
    rep["wall_seconds"] = time.perf_counter() - t0
    cfg, sha = load_config()
    prov = _probe().provenance({"mode": f"pilot_{args.variant}", "pilot_config": cfg})
    prov["pilot_config_file_sha256"] = sha
    prov["preregistered"] = sha == FROZEN_SHA256
    rep["provenance"] = prov
    text = json.dumps(rep, indent=2, default=str)
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    print(text)
    return 0 if rep.get("status") in {"done", "unavailable"} else 1


if __name__ == "__main__":
    sys.exit(main())
