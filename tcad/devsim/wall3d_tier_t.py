"""3D wall Tier T: drift-diffusion constant-current dVth versus the Tier P predictions.

Question (WALL3D_DIAGNOSTICS.md D4): which Tier P observable, the exp-weighted psi_eff (A) or the
area-mean psi (B), predicts the transport dVth in the wall geometry? Everything that decides the
answer (device, physics, Vth definition, levels, predictions, rule, preconditions) is frozen in
`wall3d_tier_t_config.json` and described in `WALL3D_TIER_T.md`, committed before the Tier T run.

Fidelity: F1-informed F0, classical, fixture (Tier T, 3D drift-diffusion, constant mobility), not
experimental validation. Fixture parameters (`is_fixture: true`, `classification: assumed`).

Physics: Poisson + electron and hole continuity, Boltzmann statistics, Scharfetter-Gummel fluxes
(DEVSIM `simple_physics`), constant mobility, no generation or recombination, floating body (no
body contact), ohmic source/drain at equilibrium, Vs = 0, Vd = 50 mV. Route P polarization as bound
surface charge +dP on the channel-side face of the HZO film (as in the Tier P pilot). Units: DEVSIM
cm, V, A internally; uC/cm^2 and nm at the boundary. Currents are total device currents in A.

Vth (primary): the gate voltage at which Id(Vg; dP) equals Iref = Id(Vg = 0, dP = 0) of the same
mesh; dVth = Vg*(dP) - 0 (the secant is on ln Id). Sensitivity: the same at 10 x Iref.
Run (WSL): PYTHONPATH=src python tcad/devsim/wall3d_tier_t.py --task <t0|levels|t2> --hmin H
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
CONFIG_PATH = HERE / "wall3d_tier_t_config.json"
NM = 1.0e-7
LABEL = "Tier T: 3D drift-diffusion, constant mobility; F1-informed F0, classical, fixture"


def _mod(name: str, key: str) -> Any:
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _diag() -> Any:
    return _mod("wall3d_diag", "wall3d_diag_tt")


def load_config() -> tuple[dict[str, Any], str]:
    raw = CONFIG_PATH.read_bytes().replace(b"\r\n", b"\n")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def g_rule(
    measured: float | None, pred: float, floor: float = 1e-3, rel: float = 0.05
) -> bool | None:
    """|measured - pred| <= max(floor, rel |pred|); None if the measurement is missing."""
    if measured is None:
        return None
    return abs(measured - pred) <= max(floor, rel * abs(pred))


def _rss_gb() -> float:
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


class TierTDevice:
    """3D DEVSIM drift-diffusion device on the pilot geometry (graded Kuhn mesh)."""

    def __init__(self, cfg: dict[str, Any], tcfg: dict[str, Any], spec: dict[str, Any]) -> None:
        import devsim as d
        from devsim.python_packages import simple_physics as sp
        from devsim.python_packages.model_create import (
            CreateContactNodeModel,
            CreateContinuousInterfaceModel,
            CreateEdgeModel,
            CreateEdgeModelDerivatives,
            CreateNodeModel,
            CreateSolution,
        )

        pr = _diag()._probe()
        self.d, self.sp, self.cfg, self.tcfg, self.spec = d, sp, cfg, tcfg, spec
        wf = cfg["doping_and_workfunctions"]
        phys = tcfg["physics"]
        t_k = cfg["tier_p"]["temperature_K"]
        self.vt = pr.KB_EV * t_k
        self.off_g = wf["phi_i_V"] - wf["phi_m_gate_V"]
        self.off_t = wf["phi_i_V"] - wf["phi_m_trim_V"]["V1"]
        self.vd_read = tcfg["read"]["vd_V"]
        tag = uuid.uuid4().hex[:8]
        self.mesh_name, self.device = f"tt_mesh_{tag}", f"tt_dev_{tag}"
        dev, mesh = self.device, self.mesh_name
        stats = spec["stats"]
        regions = {r: e for r, e in spec["regions"].items() if r in stats["regions"]}
        self.regions = tuple(regions)
        d.create_gmsh_mesh(file=str(spec["msh"]), mesh=mesh)
        for name in regions:
            d.add_gmsh_region(
                mesh=mesh, gmsh_name=name, region=name,
                material="Silicon" if name == "si" else "Oxide",
            )  # fmt: skip
        contacts = spec["contacts"]
        for c in stats["contacts"]:
            d.add_gmsh_contact(
                mesh=mesh, gmsh_name=c, region=contacts[c][0], name=c, material="metal"
            )
        pairs = {}
        for iname in stats["interfaces"]:
            for a in regions:
                for b in regions:
                    if iname == f"if_{a}_{b}":
                        pairs[iname] = (a, b)
        for i, (r0, r1) in pairs.items():
            d.add_gmsh_interface(mesh=mesh, gmsh_name=i, region0=r0, region1=r1, name=i)
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        self.coupling = [pr.coupling_report(dev, r) for r in regions]

        for region in regions:
            CreateSolution(dev, region, "Potential")
        sp.SetSiliconParameters(dev, "si", t_k)
        eps0 = pr.EPS0_F_PER_CM
        d.set_parameter(device=dev, region="si", name="Permittivity", value=regions["si"] * eps0)
        d.set_parameter(device=dev, region="si", name="ElectronCharge", value=pr.Q_C)
        ni = wf["ni_m3"] * 1e-6
        for nm_, val in (("n_i", ni), ("V_t", self.vt), ("kT", pr.KB_EV * pr.Q_C * t_k),
                         ("n1", ni), ("p1", ni), ("taun", 1.0), ("taup", 1.0),
                         ("mu_n", phys["mu_n_m2_Vs"] * 1e4), ("mu_p", phys["mu_p_m2_Vs"] * 1e4)):  # fmt: skip  # noqa: E501
            d.set_parameter(device=dev, region="si", name=nm_, value=val)
        for nm_, val in (("V_t", self.vt), ("n_i", ni), ("q", pr.Q_C), ("SurfSigma", 0.0)):
            d.set_parameter(device=dev, name=nm_, value=val)
        nb, nsd = wf["body_p_m3"] * 1e-6, wf["sd_n_m3"] * 1e-6
        lg_cm = cfg["geometry_nm"]["gate_len"] * NM
        w_cm = wf["junction_width_nm"] * NM
        c = f"0.5*(tanh(z/{w_cm}) - tanh((z-{lg_cm})/{w_cm}))"
        CreateNodeModel(dev, "si", "NetDoping", f"{nsd}*(1-{c}) - {nb}*{c}")

        for region, er in regions.items():
            if region == "si":
                continue
            d.set_parameter(device=dev, region=region, name="Permittivity", value=er * eps0)
            ef = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
            CreateEdgeModel(dev, region, "ElectricField", ef)
            CreateEdgeModelDerivatives(dev, region, "ElectricField", ef, "Potential")
            CreateEdgeModel(dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField")
            CreateEdgeModelDerivatives(
                dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField", "Potential"
            )
            kw: dict[str, Any] = {}
            if region == spec["hzo"]:
                CreateNodeModel(dev, region, "FixedShape", "0")
                CreateNodeModel(dev, region, "FixedCharge", "-SurfSigma*FixedShape")
                kw["node_model"] = "FixedCharge"
            d.equation(
                device=dev, region=region, name="PotentialEquation", variable_name="Potential",
                edge_model="PotentialEdgeFlux", variable_update="log_damp", **kw,
            )  # fmt: skip
        # stage 1: potential only
        sp.CreateSiliconPotentialOnly(dev, "si")
        CreateNodeModel(dev, "si", "PotentialInit", "V_t*asinh(NetDoping/(2*n_i))")
        d.set_node_values(device=dev, region="si", name="Potential", init_from="PotentialInit")
        d.set_parameter(device=dev, name="gate_bc_value", value=0.0)
        d.set_parameter(device=dev, name="trim_bc_value", value=0.0)
        for cn, (_region, role) in contacts.items():
            if cn not in stats["contacts"]:
                continue
            if role in ("source", "drain"):
                sp.CreateSiliconPotentialOnlyContact(dev, "si", cn)
            else:
                CreateContactNodeModel(dev, cn, f"{cn}_bc", f"Potential - {role}_bc_value")
                CreateContactNodeModel(dev, cn, f"{cn}_bc:Potential", "1")
                d.contact_equation(
                    device=dev, contact=cn, name="PotentialEquation", node_model=f"{cn}_bc",
                    edge_charge_model="PotentialEdgeFlux",
                )  # fmt: skip
        for i in pairs:
            nm_ = CreateContinuousInterfaceModel(dev, i, "Potential")
            d.interface_equation(
                device=dev, interface=i, name="PotentialEquation", interface_model=nm_,
                type="continuous",
            )  # fmt: skip
        self.vg, self.vd, self.dp = 0.0, 0.0, 0.0
        self._bias()
        self._solve(po=True)
        # stage 2: drift-diffusion (electrons and holes)
        d.set_node_values(device=dev, region="si", name="Potential", init_from="Potential")
        CreateSolution(dev, "si", "Electrons")
        CreateSolution(dev, "si", "Holes")
        d.set_node_values(device=dev, region="si", name="Electrons", init_from="IntrinsicElectrons")
        d.set_node_values(device=dev, region="si", name="Holes", init_from="IntrinsicHoles")
        for nme in ("USRH", "ElectronGeneration", "HoleGeneration"):
            CreateNodeModel(dev, "si", nme, "0")
        sp.CreateSiliconDriftDiffusion(dev, "si")
        for cn in ("source", "drain"):
            sp.CreateSiliconDriftDiffusionAtContact(dev, "si", cn)
        self._solve()
        self.n_solves = 0
        self.log: list[dict[str, float]] = []
        self._observable_and_face()

    # --- observable (Tier P psi_eff and area-mean on z = L_g/2) and the face charge shape
    def _nodes(self, region: str, name: str) -> list[float]:
        return list(self.d.get_node_model_values(device=self.device, region=region, name=name))

    def _observable_and_face(self) -> None:
        dg = _diag()
        spec = self.spec
        x, y, z = (self._nodes("si", n) for n in ("x", "y", "z"))
        x0, x1, y0, y1 = (v * NM for v in spec["obs_box"])
        zm, e = spec["z_mid"] * NM, 1e-4 * NM
        idx = [i for i in range(len(z))
               if abs(z[i] - zm) < e and x0 - e < x[i] < x1 + e and y0 - e < y[i] < y1 + e]  # fmt: skip  # noqa: E501
        wx, wy = dg._dual([x[i] for i in idx]), dg._dual([y[i] for i in idx])
        self.idx = idx
        self.w = [wx[round(x[i], 12)] * wy[round(y[i], 12)] for i in idx]
        hz = spec["hzo"]
        hx, hy, hzz = (self._nodes(hz, n) for n in ("x", "y", "z"))
        vol = self._nodes(hz, "NodeVolume")
        xf = spec["pol"]["x_face"] * NM
        ylo, yhi = (v * NM for v in spec["pol"]["y_range"])
        fidx = [i for i in range(len(hx)) if abs(hx[i] - xf) < e and ylo - e < hy[i] < yhi + e]
        fy, fz = dg._dual([hy[i] for i in fidx]), dg._dual([hzz[i] for i in fidx])
        shape = [0.0] * len(hx)
        for i in fidx:
            shape[i] = fy[round(hy[i], 12)] * fz[round(hzz[i], 12)] / vol[i]
        self.d.set_node_values(device=self.device, region=hz, name="FixedShape", values=shape)

    def observables(self) -> dict[str, float]:
        psi = self._nodes("si", "Potential")
        a = sum(self.w)
        mean = sum(wi * psi[i] for i, wi in zip(self.idx, self.w, strict=True)) / a
        m = max(psi[i] for i in self.idx)
        s = sum(
            wi * math.exp((psi[i] - m) / self.vt) for i, wi in zip(self.idx, self.w, strict=True)
        )
        return {"psi_mean_V": mean, "psi_eff_V": m + self.vt * math.log(s / a)}

    # --- solving
    def _bias(self) -> None:
        d, dev = self.d, self.device
        d.set_parameter(device=dev, name="gate_bc_value", value=self.vg + self.off_g)
        d.set_parameter(device=dev, name="trim_bc_value", value=self.off_t)
        d.set_parameter(device=dev, name="SurfSigma", value=self.dp * 1e-6)
        for cn, v in (("drain", self.vd), ("source", 0.0)):
            d.set_parameter(device=dev, name=self.sp.GetContactBiasName(cn), value=v)

    def _solve(self, po: bool = False) -> None:
        nw = self.tcfg["solver"]["newton_po"] if po else self.tcfg["solver"]["newton_dd"]
        self.d.solve(type="dc", **nw)

    def _save(self) -> dict[tuple[str, str], list[float]]:
        out = {}
        for region in self.regions:
            names = ["Potential"] + (["Electrons", "Holes"] if region == "si" else [])
            for nme in names:
                out[(region, nme)] = self._nodes(region, nme)
        return out

    def _restore(self, st: dict[tuple[str, str], list[float]]) -> None:
        for (region, nme), v in st.items():
            self.d.set_node_values(device=self.device, region=region, name=nme, values=v)

    def _advance(self, tgt: tuple[float, float, float], depth: int = 0) -> bool:
        """Newton to tgt = (vg, vd, dp) with recursive bias bisection on failure."""
        st, v0 = self._save(), (self.vg, self.vd, self.dp)
        self.vg, self.vd, self.dp = tgt
        self._bias()
        t0 = time.perf_counter()
        try:
            self._solve()
            self.n_solves += 1
            self.log.append({"vg": tgt[0], "vd": tgt[1], "dp": tgt[2],
                             "seconds": time.perf_counter() - t0, "rss_GB": _rss_gb()})  # fmt: skip
            return True
        except self.d.error:
            self._restore(st)
            self.vg, self.vd, self.dp = v0
            self._bias()
            if depth >= self.tcfg["solver"]["max_bisection_depth"]:
                return False
            mid = tuple(0.5 * (a + b) for a, b in zip(v0, tgt, strict=True))
            return self._advance(mid, depth + 1) and self._advance(tgt, depth + 1)  # type: ignore[arg-type]

    def goto(self, vg: float, vd: float, dp: float) -> bool:
        step = self.tcfg["solver"]["max_step"]
        v0 = (self.vg, self.vd, self.dp)
        n = max(1, math.ceil(max(abs(vg - v0[0]) / step["vg_V"], abs(vd - v0[1]) / step["vd_V"],
                                 abs(dp - v0[2]) / step["dp_uC_cm2"])))  # fmt: skip
        for k in range(1, n + 1):
            f = k / n
            if not self._advance((v0[0] + (vg - v0[0]) * f, v0[1] + (vd - v0[1]) * f,
                                  v0[2] + (dp - v0[2]) * f)):  # fmt: skip
                return False
        return True

    def current_A(self) -> float:
        d, dev = self.d, self.device
        ie = d.get_contact_current(
            device=dev, contact="drain", equation="ElectronContinuityEquation"
        )
        ih = d.get_contact_current(device=dev, contact="drain", equation="HoleContinuityEquation")
        return float(ie + ih)

    def currents(self) -> dict[str, float]:
        d, dev = self.d, self.device
        out = {}
        for c in ("source", "drain"):
            ie = d.get_contact_current(device=dev, contact=c, equation="ElectronContinuityEquation")
            ih = d.get_contact_current(device=dev, contact=c, equation="HoleContinuityEquation")
            out[c] = float(ie + ih)
        return out

    def find_vg(self, iref: float, dp: float, vg_start: float = 0.0) -> dict[str, Any]:
        """Secant on ln|Id| = ln(iref) at Vd = Vd_read; status, never a fake zero."""
        rc = self.tcfg["vth"]["root_finder"]
        tol, nmax = rc["tol_ln_id"], rc["max_iterations"]
        target = math.log(iref)

        def f(vg: float) -> float | None:
            if not self.goto(vg, self.vd_read, dp):
                return None
            return math.log(abs(self.current_A())) - target

        try:
            va = vg_start
            ra = f(va)
            if ra is None:
                return {"status": "DD_NOT_CONVERGED", "dvth_V": None}
            if abs(ra) <= tol:
                return {"status": "converged", "vg_star_V": va, "iterations": 0, "residual_ln": ra}
            vb = va - ra * rc["start_slope_V_per_ln"]
            for it in range(1, nmax + 1):
                rb = f(vb)
                if rb is None:
                    return {"status": "DD_NOT_CONVERGED", "dvth_V": None}
                if abs(rb) <= tol:
                    return {"status": "converged", "vg_star_V": vb, "iterations": it,
                            "residual_ln": rb}  # fmt: skip
                if rb == ra:
                    break
                va, ra, vb = vb, rb, vb - rb * (vb - va) / (rb - ra)
            return {"status": "ROOT_NOT_CONVERGED", "dvth_V": None}
        except Exception as exc:
            return {
                "status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:100]}",
                "dvth_V": None,
            }

    def close(self) -> None:
        d = self.d
        if self.device in d.get_device_list():
            d.delete_device(device=self.device)
        if self.mesh_name in d.get_mesh_list():
            d.delete_mesh(mesh=self.mesh_name)


def make_device(
    hmin: float, workdir: Path, hmax: float | None = None
) -> tuple[TierTDevice, dict[str, Any], dict[str, Any]]:
    cfg, _ = _diag()._pilot().load_config()
    tcfg, _ = load_config()
    workdir.mkdir(parents=True, exist_ok=True)
    hmax, g = hmax or tcfg["mesh"]["h_max_nm"], tcfg["mesh"]["growth"]
    spec = _diag().spec_pilot(cfg, workdir, extruded=False, hmin=hmin, hmax=hmax, g=g, tag="tt")
    return TierTDevice(cfg, tcfg, spec), cfg, tcfg


def predict(cfg: dict[str, Any], tcfg: dict[str, Any], hmin: float, workdir: Path,
            out: dict[str, Any], hmax: float | None = None) -> dict[str, Any]:  # fmt: skip
    """Tier P predictions (A exp-weighted, B area-mean) on the Tier T mesh at the core levels."""
    dg = _diag()
    workdir.mkdir(parents=True, exist_ok=True)
    spec = dg.spec_pilot(cfg, workdir, extruded=False, hmin=hmin, hmax=hmax or tcfg["mesh"]["h_max_nm"],  # noqa: E501
                         g=tcfg["mesh"]["growth"], tag="tt")  # fmt: skip
    dev = dg.DiagDevice(cfg, spec, "boltzmann")
    try:
        k_ref = cfg["variants"]["V1"]["V1-A"]["K_Vth_n_trim_n_V_m2_per_C"]
        res = dev.levels(tcfg["levels"]["core_uC_cm2"], k_ref)
    finally:
        dev.close()
    out.update(nodes=spec["stats"]["nodes"], tier_p=res, peak_rss_GB=_rss_gb(), status="done")
    return out


def run_task(
    task: str, hmin: float, workdir: Path, hmax: float | None = None, criteria: str = "both"
) -> dict[str, Any]:
    pl = _diag()._pilot()
    cfg, sha_p = pl.load_config()
    tcfg, sha_t = load_config()
    if sha_p != pl.FROZEN_SHA256:
        return {"status": "pilot_config_hash_mismatch"}
    if not _diag()._probe().backend_status()["devsim"]["available"]:
        return {"status": "unavailable"}
    out: dict[str, Any] = {"label": LABEL, "is_fixture": True, "classification": "assumed",
                           "task": task, "hmin_nm": hmin, "tier_t_config_sha256": sha_t}  # fmt: skip  # noqa: E501
    t0 = time.perf_counter()
    if task == "predict":
        return predict(cfg, tcfg, hmin, workdir, out, hmax)
    dev, _, _ = make_device(hmin, workdir, hmax)
    out["hmax_nm"] = hmax or tcfg["mesh"]["h_max_nm"]
    try:
        out.update(nodes=dev.spec["stats"]["nodes"], tets=dev.spec["stats"]["tets"],
                   build_seconds=time.perf_counter() - t0, build_rss_GB=_rss_gb(),
                   coupling_diagnostics=dev.coupling)  # fmt: skip
        vd = dev.vd_read
        if task == "t0":
            grid = tcfg["preconditions"]["T0"]["vg_grid_V"]
            ok = dev.goto(grid[0], 0.0, 0.0) and dev.goto(grid[0], vd, 0.0)
            pts = []
            for vg in grid:
                if not (ok and dev.goto(vg, vd, 0.0)):
                    pts.append({"vg_V": vg, "status": "DD_NOT_CONVERGED"})
                    break
                cur = dev.currents()
                pts.append({"vg_V": vg, "id_A": cur["drain"], "is_A": cur["source"], "status": "ok",
                            **dev.observables()})  # fmt: skip
            out["sweep"] = pts
            ids = [p["id_A"] for p in pts if p["status"] == "ok"]
            out["monotone"] = all(b > a for a, b in zip(ids, ids[1:], strict=False)) and len(
                ids
            ) == len(grid)
            ss = [(pts[i + 1]["vg_V"] - pts[i]["vg_V"]) / (math.log10(abs(pts[i + 1]["id_A"])) - math.log10(abs(pts[i]["id_A"])))  # noqa: E501
                  for i in range(len(ids) - 1)]  # fmt: skip
            out["ss_mV_per_dec"] = [s * 1e3 for s in ss]
            out["ss_min_mV_per_dec"] = min(out["ss_mV_per_dec"]) if ss else None
            out["current_conservation_ok"] = all(
                abs(p["id_A"] + p["is_A"]) <= 1e-3 * abs(p["id_A"])
                for p in pts
                if p["status"] == "ok"
            )
            out["T0_pass"] = out["current_conservation_ok"] and bool(
                out["monotone"]
                and ss
                and min(ss) * 1e3 >= tcfg["preconditions"]["T0"]["ss_min_mV_per_dec"]
            )
        elif task == "levels":
            ok = dev.goto(0.0, 0.0, 0.0) and dev.goto(0.0, vd, 0.0)
            iref = abs(dev.current_A()) if ok else None
            out["iref_A"] = iref
            out["baseline_observables"] = dev.observables() if ok else None
            out["currents_at_read"] = dev.currents() if ok else None
            rows = []
            levels = [lv for lv in tcfg["levels"]["all_uC_cm2"] if lv != 0.0]
            crit = (("primary", 1.0), ("sensitivity_10x", 10.0))[: 2 if criteria == "both" else 1]
            for mult_name, mult in crit:
                if iref is None:
                    break
                dev.goto(0.0, vd, 0.0)
                base = dev.find_vg(iref * mult, 0.0)
                rows.append({"criterion": mult_name, "iref_multiple": mult, "level_uC_cm2": 0.0,
                             **base})  # fmt: skip
                for lv in levels:
                    if mult_name != "primary" and lv not in tcfg["levels"]["core_uC_cm2"]:
                        continue
                    t1 = time.perf_counter()
                    dev.goto(0.0, vd, 0.0)
                    res = dev.find_vg(iref * mult, lv)
                    if res["status"] == "converged" and base["status"] == "converged":
                        res["dvth_V"] = res["vg_star_V"] - base["vg_star_V"]
                    else:
                        res["dvth_V"] = None
                    rows.append({"criterion": mult_name, "iref_multiple": mult, "level_uC_cm2": lv,
                                 **res, "seconds": time.perf_counter() - t1})  # fmt: skip
            out["rows"] = rows
            out["solve_log"] = dev.log
            out["n_solves"] = dev.n_solves
        elif task == "t2":
            ok = dev.goto(0.0, 0.0, 0.0)
            out["equilibrium_observables"] = dev.observables() if ok else None
            ok2 = ok and dev.goto(0.0, vd, 0.0)
            out["read_bias_observables"] = dev.observables() if ok2 else None
        else:
            raise ValueError(task)
        out["peak_rss_GB"] = _rss_gb()
        out["status"] = "done"
    finally:
        dev.close()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--task", choices=("t0", "levels", "t2", "predict"), required=True)
    ap.add_argument("--hmin", type=float, required=True)
    ap.add_argument("--criteria", choices=("both", "primary"), default="both")
    ap.add_argument("--hmax", type=float, default=None)
    ap.add_argument("--workdir", type=Path, default=Path("wall3d_tier_t_work"))
    ap.add_argument("--json", type=Path, default=None)
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    try:
        rep = run_task(a.task, a.hmin, a.workdir, a.hmax, a.criteria)
    except Exception as exc:  # a failure is an outcome, not silence
        rep = {"status": f"failed: {type(exc).__name__}: {str(exc)[:300]}", "task": a.task,
               "hmin_nm": a.hmin, "peak_rss_GB": _rss_gb()}  # fmt: skip
    rep["wall_seconds"] = time.perf_counter() - t0
    cfg, sha = _diag()._pilot().load_config()
    prov = _diag()._probe().provenance({"mode": f"tier_t_{a.task}", "pilot_config": cfg})
    prov["pilot_config_file_sha256"], prov["tier_t_config_sha256"] = sha, load_config()[1]
    rep["provenance"] = prov
    text = json.dumps(rep, indent=2, default=str)
    if a.json:
        a.json.write_text(text, encoding="utf-8")
    print(text[-2500:])
    return 0 if rep.get("status") in {"done", "unavailable"} else 1


if __name__ == "__main__":
    sys.exit(main())
