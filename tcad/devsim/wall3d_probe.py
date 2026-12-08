"""3D wall feasibility probe: Gmsh 3D mesh + DEVSIM equilibrium Poisson (no transport).

FEASIBILITY CHECK ONLY. It reports mesh size, solve time, convergence status and peak memory.
It computes no dVth and makes no G3 claim. Fidelity: F0 numerics (classical Boltzmann, fixture
parameters, `is_fixture: true`, `classification: assumed`). See tcad/devsim/WALL3D_PILOT.md.

Geometry (one tier, wall side, B1/V1 footprint of src/vtrim/device/geometry.py extruded along
z, the transport direction). Silicon sheet x in [0, W], y in [0, T], z in [-L_sd, L_g + L_sd];
three-sided HfO2 gate dielectric over z in [0, L_g] (left, top, bottom); wall on the +x face over
z in [0, L_g]: SiO2 separation, then HZO (linear dielectric, P = 0 here). Metals are Dirichlet
contact surfaces on the outer dielectric faces (gate, trim); source and drain are ohmic contacts
on the z end faces. No fill dielectric: free faces are zero-flux (natural) boundaries.

Units: Gmsh coordinates in nm are scaled to cm on output (Mesh.ScalingFactor), DEVSIM works in
cm, V, F/cm, cm^-3. Inputs and the report are converted at the boundaries. Equations:
div(eps grad psi) + q (p - n + N_D - N_A) = 0, n = ni exp(psi/Vt), p = ni exp(-psi/Vt),
psi measured from the intrinsic level of silicon. Equilibrium: Vs = Vd = Vg = Vtrim = 0.

Benchmark first: `plate_check` solves a 3D two-slab parallel plate and compares with the series
capacitor closed form (tolerance 2 %, fixed before the first run).

Run (WSL): python tcad/devsim/wall3d_probe.py --h-nm 2.0 --json out.json
Missing backends are reported as `unavailable`; the script never raises for that.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

EPS0_F_PER_CM = 8.854187817e-14
Q_C = 1.602176634e-19
KB_EV = 8.617333262e-5
PLATE_TOL = 0.02  # parallel-plate relative error limit, fixed before the first run
NM_TO_CM = 1.0e-7
SURFACE_TOL_NM = 1e-3


@dataclass(frozen=True)
class WallGeometry:
    """Dimensions in nm (user-facing boundary; converted to cm inside the mesh/solve).

    classification per field is in WALL_CLASSIFICATION.
    """

    width_nm: float = 16.0
    thickness_nm: float = 5.0
    gate_len_nm: float = 16.0
    sd_len_nm: float = 20.0
    gate_ox_nm: float = 2.337
    wall_sep_nm: float = 2.0
    hzo_nm: float = 10.0


WALL_CLASSIFICATION = {
    "width_nm": "assumed (configs/devices/V1.yaml v1.channel_width, registry-sourced scenario)",
    "thickness_nm": "assumed (v1.channel_thickness)",
    "gate_len_nm": "assumed (v1.channel_length; wall z-extent = gate length: extra assumption)",
    "sd_len_nm": "assumed (no config entry; probe fixture, short to bound the mesh)",
    "gate_ox_nm": "derived (v1.logic_dielectric_physical_thickness)",
    "wall_sep_nm": "assumed (v1.trim_logic_separation_dielectric)",
    "hzo_nm": "assumed (v1.hzo_thickness)",
}
FIXTURE = {
    "temperature_K": 300.0,
    "eps_r": {"si": 11.7, "hfo2": 25.0, "sio2": 3.9, "hzo": 30.0},
    "body_doping_p_m3": 1.0e21,
    "sd_doping_n_m3": 1.0e26,
    "ni_m3": 1.0e16,
    "junction_width_nm": 1.0,
    "phi_i_V": 4.61,
    "phi_m_gate_V": 4.6,
    "phi_m_trim_V": 4.15,
    "is_fixture": True,
    "classification": "assumed",
}


def backend_status() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("gmsh", "devsim"):
        try:
            mod = importlib.import_module(name)
            out[name] = {"available": True, "version": str(mod.__version__)}
        except Exception as exc:  # optional backend: report, never raise
            out[name] = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    return out


def peak_rss_mb() -> float | None:
    try:
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0  # Linux: KiB
    except Exception:
        return None


def _bbox(gmsh: Any, dim: int, tag: int) -> tuple[float, ...]:
    return tuple(gmsh.model.getBoundingBox(dim, tag))


def _plane_at(box: tuple[float, ...], axis: int, value: float) -> bool:
    return abs(box[axis] - value) < SURFACE_TOL_NM and abs(box[axis + 3] - value) < SURFACE_TOL_NM


def build_wall_mesh(geo: WallGeometry, h_nm: float, out_file: Path) -> dict[str, Any]:
    """Build and mesh the wall geometry; write gmsh 2.2 ASCII in cm. Returns mesh statistics."""
    import gmsh

    w, t, lg, lsd = geo.width_nm, geo.thickness_nm, geo.gate_len_nm, geo.sd_len_nm
    ox, sep, fe = geo.gate_ox_nm, geo.wall_sep_nm, geo.hzo_nm
    boxes: dict[str, list[tuple[float, float, float, float, float, float]]] = {
        "silicon": [(0, 0, -lsd, w, t, lg + 2 * lsd)],
        "gate_ox": [
            (-ox, -ox, 0, ox, t + 2 * ox, lg),
            (0, -ox, 0, w, ox, lg),
            (0, t, 0, w, ox, lg),
        ],
        "wall_sep": [(w, 0, 0, sep, t, lg)],
        "hzo": [(w + sep, 0, 0, fe, t, lg)],
    }
    x_trim = w + sep + fe
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
        gmsh.option.setNumber("Mesh.Binary", 0)
        gmsh.option.setNumber("Mesh.ScalingFactor", NM_TO_CM)
        gmsh.model.add("wall3d")
        occ = gmsh.model.occ
        inputs: list[tuple[int, int]] = []
        owner: list[str] = []
        for name, items in boxes.items():
            for b in items:
                inputs.append((3, occ.addBox(*b)))
                owner.append(name)
        _, outmap = occ.fragment(inputs, [])
        occ.synchronize()
        vols: dict[str, list[int]] = {k: [] for k in boxes}
        for name, children in zip(owner, outmap, strict=True):
            vols[name].extend(tag for dim, tag in children if dim == 3)
        for name, tags in vols.items():
            gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, sorted(set(tags))), name)

        vol_of = {tag: name for name, tags in vols.items() for tag in tags}
        groups: dict[str, list[int]] = {}
        for _, s in gmsh.model.getEntities(2):
            up, _ = gmsh.model.getAdjacencies(2, s)
            box = _bbox(gmsh, 2, s)
            names = sorted({vol_of[int(v)] for v in up})
            if len(up) == 2 and len(names) == 2:
                groups.setdefault(f"if_{names[0]}_{names[1]}", []).append(s)
            elif len(up) == 1:
                name = names[0]
                if name == "silicon" and _plane_at(box, 2, -lsd):
                    groups.setdefault("source", []).append(s)
                elif name == "silicon" and _plane_at(box, 2, lg + lsd):
                    groups.setdefault("drain", []).append(s)
                elif name == "gate_ox" and (
                    _plane_at(box, 0, -ox) or _plane_at(box, 1, -ox) or _plane_at(box, 1, t + ox)
                ):
                    groups.setdefault("gate", []).append(s)
                elif name == "hzo" and _plane_at(box, 0, x_trim):
                    groups.setdefault("trim", []).append(s)
        for name, tags in groups.items():
            gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, tags), name)

        gmsh.model.mesh.setSize(gmsh.model.getEntities(0), h_nm)
        t0 = time.perf_counter()
        gmsh.model.mesh.generate(3)
        mesh_s = time.perf_counter() - t0
        gmsh.write(str(out_file))
        _, node_tags, _ = gmsh.model.mesh.getNodes()
        etypes, etags, _ = gmsh.model.mesh.getElements(3)
        n_tets = sum(len(tg) for et, tg in zip(etypes, etags, strict=True) if et == 4)
        qual: list[float] = []
        for et, tg in zip(etypes, etags, strict=True):
            if et == 4:
                qual = [float(q) for q in gmsh.model.mesh.getElementQualities(list(tg), "minSICN")]
        return {
            "h_nm": h_nm,
            "nodes": int(len(node_tags)),
            "tets": int(n_tets),
            "mesh_seconds": mesh_s,
            "minSICN_min": min(qual) if qual else None,
            "minSICN_mean": sum(qual) / len(qual) if qual else None,
            "n_sicn_lt_0p1": sum(q < 0.1 for q in qual),
            "interfaces": sorted(k for k in groups if k.startswith("if_")),
            "contacts": sorted(k for k in groups if not k.startswith("if_")),
        }
    finally:
        gmsh.finalize()


def _vt(temp_k: float) -> float:
    return KB_EV * temp_k


def solve_wall_poisson(msh: Path, geo: WallGeometry, mesh_stats: dict[str, Any]) -> dict[str, Any]:
    """Equilibrium nonlinear Poisson (Boltzmann carriers, fixed trim P = 0). No transport."""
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

    mesh, dev = "w3d_mesh", "w3d_dev"
    vt = _vt(FIXTURE["temperature_K"])
    ni = FIXTURE["ni_m3"] * 1e-6  # cm^-3
    nb = FIXTURE["body_doping_p_m3"] * 1e-6
    nsd = FIXTURE["sd_doping_n_m3"] * 1e-6
    lg_cm = geo.gate_len_nm * NM_TO_CM
    w_cm = FIXTURE["junction_width_nm"] * NM_TO_CM
    regions = {"silicon": "si", "gate_ox": "hfo2", "wall_sep": "sio2", "hzo": "hzo"}
    result: dict[str, Any] = {"status": "unknown"}
    try:
        t_imp = time.perf_counter()
        d.create_gmsh_mesh(file=str(msh), mesh=mesh)
        for name in regions:
            mat = "Silicon" if name == "silicon" else "Oxide"
            d.add_gmsh_region(mesh=mesh, gmsh_name=name, region=name, material=mat)
        contact_region = {"source": "silicon", "drain": "silicon", "gate": "gate_ox", "trim": "hzo"}
        for c, region in contact_region.items():
            d.add_gmsh_contact(mesh=mesh, gmsh_name=c, region=region, name=c, material="metal")
        iface_names = list(mesh_stats["interfaces"])
        pairs = {
            "if_gate_ox_silicon": ("gate_ox", "silicon"),
            "if_silicon_wall_sep": ("silicon", "wall_sep"),
            "if_hzo_wall_sep": ("hzo", "wall_sep"),
        }
        used = {k: v for k, v in pairs.items() if k in iface_names}
        for i, (r0, r1) in used.items():
            d.add_gmsh_interface(mesh=mesh, gmsh_name=i, region0=r0, region1=r1, name=i)
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        result["import_seconds"] = time.perf_counter() - t_imp

        for param, val in (("V_t", vt), ("n_i", ni), ("q", Q_C)):
            d.set_parameter(device=dev, name=param, value=val)
        for region, mat in regions.items():
            eps = FIXTURE["eps_r"][mat] * EPS0_F_PER_CM
            d.set_parameter(device=dev, region=region, name="Permittivity", value=eps)
            CreateSolution(dev, region, "Potential")
            efield = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
            CreateEdgeModel(dev, region, "ElectricField", efield)
            CreateEdgeModelDerivatives(dev, region, "ElectricField", efield, "Potential")
            flux = "Permittivity*ElectricField"
            CreateEdgeModel(dev, region, "PotentialEdgeFlux", flux)
            CreateEdgeModelDerivatives(dev, region, "PotentialEdgeFlux", flux, "Potential")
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
                d.equation(
                    device=dev,
                    region=region,
                    name="PotentialEquation",
                    variable_name="Potential",
                    node_model="PotentialNodeCharge",
                    edge_model="PotentialEdgeFlux",
                    variable_update="log_damp",
                )
            else:
                d.equation(
                    device=dev,
                    region=region,
                    name="PotentialEquation",
                    variable_name="Potential",
                    edge_model="PotentialEdgeFlux",
                    variable_update="log_damp",
                )
        bias = {
            "source": "asinh_si",
            "drain": "asinh_si",
            "gate": FIXTURE["phi_i_V"] - FIXTURE["phi_m_gate_V"],
            "trim": FIXTURE["phi_i_V"] - FIXTURE["phi_m_trim_V"],
        }
        for c in contact_region:
            if bias[c] == "asinh_si":
                expr = "Potential - V_t*asinh(NetDoping/(2*n_i))"
            else:
                expr = f"Potential - ({bias[c]!r})"
            CreateContactNodeModel(dev, c, f"{c}_bc", expr)
            CreateContactNodeModel(dev, c, f"{c}_bc:Potential", "1")
            d.contact_equation(
                device=dev,
                contact=c,
                name="PotentialEquation",
                node_model=f"{c}_bc",
                edge_charge_model="PotentialEdgeFlux",
            )
        for i in used:
            name = CreateContinuousInterfaceModel(dev, i, "Potential")
            d.interface_equation(
                device=dev,
                interface=i,
                name="PotentialEquation",
                interface_model=name,
                type="continuous",
            )
        t0 = time.perf_counter()
        try:
            d.solve(type="dc", absolute_error=1.0, relative_error=1e-8, maximum_iterations=60)
            result["status"] = "converged"
        except d.error as exc:
            result["status"] = "not_converged"
            result["message"] = str(exc)[:300]
        result["solve_seconds"] = time.perf_counter() - t0
        if result["status"] == "converged":
            pots = d.get_node_model_values(device=dev, region="silicon", name="Potential")
            result["psi_si_min_V"] = min(pots)
            result["psi_si_max_V"] = max(pots)
            result["psi_finite"] = all(math.isfinite(p) for p in pots)
        return result
    finally:
        if dev in d.get_device_list():
            d.delete_device(device=dev)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def plate_check(
    workdir: Path,
    bias_v: float = 1.0,
    h_nm: float = 2.0,
    algo3d: int = 1,
    same_eps: bool = False,
    structured: bool = False,
) -> dict[str, Any]:
    """3D benchmark: two dielectric slabs between two plates vs the series capacitor."""
    import devsim as d
    import gmsh
    from devsim.python_packages.model_create import (
        CreateContactNodeModel,
        CreateContinuousInterfaceModel,
        CreateEdgeModel,
        CreateEdgeModelDerivatives,
        CreateSolution,
    )

    a_nm, t1_nm, t2_nm = 20.0, 4.0, 6.0  # lateral side, slab thicknesses (z)
    eps = {"s1": 11.7, "s2": 11.7 if same_eps else 3.9}
    workdir.mkdir(parents=True, exist_ok=True)
    msh = workdir / "plate3d.msh"
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
        gmsh.option.setNumber("Mesh.Binary", 0)
        gmsh.option.setNumber("Mesh.ScalingFactor", NM_TO_CM)
        gmsh.option.setNumber("Mesh.Algorithm3D", algo3d)
        gmsh.model.add("plate")
        occ = gmsh.model.occ
        v1 = occ.addBox(0, 0, 0, a_nm, a_nm, t1_nm)
        v2 = occ.addBox(0, 0, t1_nm, a_nm, a_nm, t2_nm)
        occ.fragment([(3, v1)], [(3, v2)])
        occ.synchronize()
        gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, [v1]), "s1")
        gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, [v2]), "s2")
        surf: dict[str, list[int]] = {}
        for _, s in gmsh.model.getEntities(2):
            box = _bbox(gmsh, 2, s)
            up, _ = gmsh.model.getAdjacencies(2, s)
            if _plane_at(box, 2, 0.0):
                surf.setdefault("bottom", []).append(s)
            elif _plane_at(box, 2, t1_nm + t2_nm):
                surf.setdefault("top", []).append(s)
            elif _plane_at(box, 2, t1_nm) and len(up) == 2:
                surf.setdefault("iface", []).append(s)
        for n, tg in surf.items():
            gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, tg), n)
        gmsh.model.mesh.setSize(gmsh.model.getEntities(0), h_nm)
        if structured:
            for _, c in gmsh.model.getEntities(1):
                bb = _bbox(gmsh, 1, c)
                ext = [bb[i + 3] - bb[i] for i in range(3)]
                n = max(2, round(max(ext) / h_nm) + 1)
                gmsh.model.mesh.setTransfiniteCurve(c, n)
            for _, sf in gmsh.model.getEntities(2):
                gmsh.model.mesh.setTransfiniteSurface(sf)
            for _, v in gmsh.model.getEntities(3):
                gmsh.model.mesh.setTransfiniteVolume(v)
        gmsh.model.mesh.generate(3)
        gmsh.write(str(msh))
    finally:
        gmsh.finalize()
    mesh, dev = "plate_mesh", "plate_dev"
    try:
        d.create_gmsh_mesh(file=str(msh), mesh=mesh)
        d.add_gmsh_region(mesh=mesh, gmsh_name="s1", region="s1", material="Silicon")
        d.add_gmsh_region(mesh=mesh, gmsh_name="s2", region="s2", material="Oxide")
        d.add_gmsh_contact(
            mesh=mesh, gmsh_name="bottom", region="s1", name="bottom", material="metal"
        )
        d.add_gmsh_contact(mesh=mesh, gmsh_name="top", region="s2", name="top", material="metal")
        d.add_gmsh_interface(mesh=mesh, gmsh_name="iface", region0="s1", region1="s2", name="iface")
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        for region, e in eps.items():
            d.set_parameter(device=dev, region=region, name="Permittivity", value=e * EPS0_F_PER_CM)
            CreateSolution(dev, region, "Potential")
            ef = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
            CreateEdgeModel(dev, region, "ElectricField", ef)
            CreateEdgeModelDerivatives(dev, region, "ElectricField", ef, "Potential")
            CreateEdgeModel(dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField")
            CreateEdgeModelDerivatives(
                dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField", "Potential"
            )
            d.equation(
                device=dev,
                region=region,
                name="PotentialEquation",
                variable_name="Potential",
                edge_model="PotentialEdgeFlux",
                variable_update="default",
            )
        for c, v in (("bottom", 0.0), ("top", bias_v)):
            CreateContactNodeModel(dev, c, f"{c}_bc", f"Potential - {v!r}")
            CreateContactNodeModel(dev, c, f"{c}_bc:Potential", "1")
            d.contact_equation(
                device=dev,
                contact=c,
                name="PotentialEquation",
                node_model=f"{c}_bc",
                edge_charge_model="PotentialEdgeFlux",
            )
        nm = CreateContinuousInterfaceModel(dev, "iface", "Potential")
        d.interface_equation(
            device=dev,
            interface="iface",
            name="PotentialEquation",
            interface_model=nm,
            type="continuous",
        )
        d.solve(type="dc", absolute_error=1.0, relative_error=1e-10, maximum_iterations=30)
        q_top = d.get_contact_charge(device=dev, contact="top", equation="PotentialEquation")
        area_cm2 = (a_nm * NM_TO_CM) ** 2
        inv = t1_nm * NM_TO_CM / (eps["s1"] * EPS0_F_PER_CM) + t2_nm * NM_TO_CM / (
            eps["s2"] * EPS0_F_PER_CM
        )
        c_an = area_cm2 / inv
        c_sim = abs(q_top) / bias_v
        rel = abs(c_sim - c_an) / c_an
        return {
            "capacitance_F": c_sim,
            "analytic_F": c_an,
            "rel_error": rel,
            "tolerance": PLATE_TOL,
            "passed": rel < PLATE_TOL,
        }
    finally:
        if dev in d.get_device_list():
            d.delete_device(device=dev)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def run_probe(h_nm: float, workdir: Path, geo: WallGeometry | None = None) -> dict[str, Any]:
    """Run the plate benchmark, then mesh and solve the wall geometry. Never raises."""
    geo = geo or WallGeometry()
    report: dict[str, Any] = {
        "label": "feasibility probe, not a G3 result; no dVth computed",
        "fidelity": "F0 numerics (classical Boltzmann Poisson, equilibrium, fixture parameters)",
        "geometry_nm": asdict(geo),
        "geometry_classification": WALL_CLASSIFICATION,
        "fixture": FIXTURE,
        "backends": backend_status(),
    }
    if not all(b["available"] for b in report["backends"].values()):
        report["status"] = "unavailable"
        return report
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        report["plate_check"] = plate_check(workdir)
        msh = workdir / "wall3d.msh"
        stats = build_wall_mesh(geo, h_nm, msh)
        report["mesh"] = stats
        report["solve"] = solve_wall_poisson(msh, geo, stats)
        report["status"] = report["solve"]["status"]
    except Exception as exc:  # report a status, never a number
        report["status"] = "error"
        report["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    report["peak_rss_mb"] = peak_rss_mb()
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--h-nm", type=float, default=2.0, help="max tet edge size in nm")
    ap.add_argument("--workdir", type=Path, default=Path("wall3d_work"))
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    rep = run_probe(args.h_nm, args.workdir)
    text = json.dumps(rep, indent=2, default=str)
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    print(text)
    return 0 if rep["status"] in {"converged", "unavailable"} else 1


if __name__ == "__main__":
    sys.exit(main())
