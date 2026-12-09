"""Post-hoc exploratory diagnostics for the 3D wall pilot (D1 to D3).

POST-HOC EXPLORATORY DIAGNOSTIC; DOES NOT CHANGE THE PRE-REGISTERED VERDICT of the Tier P pilot
(`WALL3D_PILOT.md`, config sha256 46528c62...). Plan and questions: `WALL3D_DIAGNOSTICS.md`
(committed before the first run). Fidelity: F0 numerics, frozen-QF proxy, not transport; fixture
parameters (`is_fixture: true`, `classification: assumed`), all taken from the frozen pilot config.

Observables on the plane z = z_mid of the n-tier silicon cross-section, weights = dual (trapezoid)
areas (exactly the bilinear area mean for `psi_mean`):
  psi_mean = sum(w psi) / sum(w)                       (F1/E07 metric M1)
  psi_eff  = Ut ln( sum(w exp(psi/Ut)) / sum(w) )      (pilot / route P flux-weighted metric)
dVth = Vg* - Vg_read, Vg* from the pilot secant root finder restoring the baseline observable
(dP = 0, Vg_read = 0 V; 15 iterations, residual 1e-6 V). Route P polarization: bound surface
charge +dP on the channel-side face of the n-tier HZO film (dual face area lumped on nodes).

Meshes: Kuhn tensor-product, stock DEVSIM couplings (Delaunay). Metal electrodes are not meshed: a
cell labelled '@gate' or '@trim' is void, and dielectric faces touching it become contact faces
(a small extension of `kuhn_mesh.write_kuhn_mesh`, applied by patching its source at import).
Silicon modes: 'dielectric' (no charge, the F1 assumption) or 'boltzmann' (frozen quasi-Fermi
levels, uniform p body or the pilot S/D profile).
Run (WSL): PYTHONPATH=src python tcad/devsim/wall3d_diag.py --task d1 --json out.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
import time
import uuid
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
NM = 1.0e-7
LABEL = "post-hoc exploratory diagnostic; does not change the pre-registered verdict"
FIDELITY = "F0 numerics, frozen-QF proxy, not transport"


def _load(name: str, key: str) -> Any:
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _pilot() -> Any:
    return _load("wall3d_pilot", "wall3d_pilot_diag")


def _probe() -> Any:
    return _pilot()._probe()


# ----------------------------------------------------------------------------- mesh writer

_HELPERS = """
def _nb(kind, virt, f, axis, off):
    idx = [int(v) for v in f]
    idx[axis] += off
    if idx[axis] < 0 or idx[axis] >= kind.shape[axis]:
        return None
    v = int(kind[tuple(idx)])
    if not v:
        return None
    return [k for k, i in virt.items() if i == v][0]
"""


def _ext_writer() -> Any:
    """kuhn_mesh with virtual (metal) cells: void, identity passed to the contact rule."""
    if "kuhn_ext" in sys.modules:
        return sys.modules["kuhn_ext"]
    src = (HERE / "kuhn_mesh.py").read_text(encoding="utf-8")
    reps = [
        (
            "    mat = np.zeros(shape, dtype=np.int64)  # 0 = void\n",
            "    mat = np.zeros(shape, dtype=np.int64)  # 0 = void\n"
            "    kind = np.zeros(shape, dtype=np.int64)\n    virt = {}\n",
        ),
        (
            "                if m is None:\n                    continue\n",
            "                if m is None or m.startswith('@'):\n"
            "                    if m:\n"
            "                        kind[i, j, k] = virt.setdefault(m, len(virt) + 1)\n"
            "                    continue\n",
        ),
        (
            "cname = contact_of_face(names[m_lo - 1], axis, +1, plane)",
            "cname = contact_of_face(names[m_lo - 1], axis, +1, plane, "
            "_nb(kind, virt, f, axis, 0))",
        ),
        (
            "cname = contact_of_face(names[m_hi - 1], axis, -1, plane)",
            "cname = contact_of_face(names[m_hi - 1], axis, -1, plane, "
            "_nb(kind, virt, f, axis, -1))",
        ),
    ]
    for old, new in reps:
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    mod = type(sys)("kuhn_ext")
    mod.__file__ = str(HERE / "kuhn_mesh.py")
    sys.modules["kuhn_ext"] = mod
    exec(compile(src + "\n" + _HELPERS, "kuhn_ext", "exec"), mod.__dict__)  # noqa: S102
    return mod


def graded_lines(
    a: float, b: float, hmin: float, hmax: float | None = None, g: float = 0.4,
    fine_a: bool = False, fine_b: bool = False,
) -> Any:  # fmt: skip
    """Grid lines a..b, size min(hmax, hmin + g*distance to a fine end); uniform if hmax is None."""
    import numpy as np

    km = _ext_writer()
    if hmax is None or not (fine_a or fine_b):
        return km.uniform_lines(a, b, hmin if hmax is None else hmax)

    def size(x: float) -> float:
        d = min(x - a if fine_a else math.inf, b - x if fine_b else math.inf)
        return min(hmax, hmin + g * d)

    pts = [a]
    while pts[-1] < b - 1e-9:
        pts.append(pts[-1] + size(pts[-1] + 0.0))
    if pts[-1] > b - 1e-9:
        pts[-1] = b
    if len(pts) > 2 and pts[-1] - pts[-2] < 0.5 * (pts[-2] - pts[-3]):
        del pts[-2]
    return np.array(pts)


# ----------------------------------------------------------------------------- specs

EPS = {"si": 11.7, "hfo2": 25.0, "sio2": 3.9, "hzo": 30.0}  # = config materials_eps_r


def spec_f1_extruded(h_nm: float, workdir: Path) -> dict[str, Any]:
    """Full F1 V1 cross-section (both tiers, isolation, padding, metal as contacts), extruded."""
    from vtrim.device.geometry import CrossSectionDimensions, TrimWall, cross_section_regions

    km = _ext_writer()
    nm = 1e-9
    dims = CrossSectionDimensions(16 * nm, 5 * nm, 2.337 * nm, 3 * nm, 10 * nm, 10 * nm)
    rects = cross_section_regions("V1", dims, upper_tier="n", wall=TrimWall(2 * nm, 10 * nm))
    r = [(q.name, q.material, q.x0_m / nm, q.x1_m / nm, q.y0_m / nm, q.y1_m / nm) for q in rects]
    pad = dims.padding_m / nm
    x_all = sorted({e for q in r for e in (q[2], q[3])})
    y_all = sorted({e for q in r for e in (q[4], q[5])})
    x_all = [x_all[0] - pad, *x_all, x_all[-1] + pad]
    y_all = [y_all[0] - pad, *y_all, y_all[-1] + pad]
    xs = km.merge_lines(
        *[km.uniform_lines(x_all[i], x_all[i + 1], h_nm) for i in range(len(x_all) - 1)]
    )
    ys = km.merge_lines(
        *[km.uniform_lines(y_all[i], y_all[i + 1], h_nm) for i in range(len(y_all) - 1)]
    )
    lz = 2 * h_nm
    zs = km.uniform_lines(0.0, lz, h_nm)
    mat_of = {"si": "si", "hfo2": "hfo2", "sio2": "sio2", "hzo": "hzo"}

    def material(cx: float, cy: float, cz: float) -> str | None:
        for _name, m, x0, x1, y0, y1 in r:
            if x0 < cx < x1 and y0 < cy < y1:
                if m == "logic_metal":
                    return "@gate"
                if m == "trim_metal":
                    return "@trim"
                return mat_of[m]
        if x_all[0] < cx < x_all[-1] and y_all[0] < cy < y_all[-1]:
            return "sio2"  # dielectric_fill
        return None

    def contact(mat: str, axis: int, side: int, plane: float, nb: str | None) -> str | None:
        if axis == 2 or nb is None:
            return None
        return {"@gate": f"gate_{mat}", "@trim": f"trim_{mat}"}[nb]

    up = [q for q in r if q[0] == "channel_n"][0]
    hz = [q for q in r if q[0] == "hzo_n"][0]
    msh = workdir / f"diag_f1_{h_nm:g}.msh"
    stats = km.write_kuhn_mesh(msh, xs, ys, zs, material, contact)
    return {
        "msh": msh, "stats": stats, "regions": dict(EPS), "si": "si", "hzo": "hzo",
        "contacts": {
            "gate_hfo2": ("hfo2", "gate"), "gate_sio2": ("sio2", "gate"),
            "trim_hzo": ("hzo", "trim"), "trim_sio2": ("sio2", "trim"),
        },
        "z_mid": lz / 2, "obs_box": (up[2], up[3], up[4], up[5]),
        "pol": {"x_face": hz[2], "y_range": (hz[4], hz[5])}, "doping": "uniform_p",
        "label": f"F1 V1 cross-section extruded, h={h_nm:g} nm",
    }  # fmt: skip


def spec_pilot(
    cfg: dict[str, Any], workdir: Path, *, extruded: bool, hmin: float,
    hmax: float | None = None, g: float = 0.4, tag: str = "",
) -> dict[str, Any]:  # fmt: skip
    """Pilot V1 geometry (single tier, void surroundings): finite z with S/D, or extruded in z."""
    km = _ext_writer()
    gm = cfg["geometry_nm"]
    w, t, lg, lsd = gm["width"], gm["thickness"], gm["gate_len"], gm["sd_len"]
    ox, sep, fe = gm["gate_ox"], gm["wall_sep"], gm["hzo"]
    xt = w + sep + fe
    gl = graded_lines
    graded = hmax is not None
    xs = km.merge_lines(
        gl(-ox, 0.0, hmin, hmax, g, fine_b=True), gl(0.0, w, hmin, hmax, g, True, True),
        gl(w, w + sep, hmin, hmax, g, True, True), gl(w + sep, xt, hmin, hmax, g, fine_a=True),
    )  # fmt: skip
    ys = km.merge_lines(
        gl(-ox, 0.0, hmin, hmax, g, fine_b=True), gl(0.0, t, hmin, hmax, g, True, True),
        gl(t, t + ox, hmin, hmax, g, fine_a=True),
    )  # fmt: skip
    if extruded:
        lz = 2 * hmin if not graded else 2 * (hmax or hmin)
        zs = km.uniform_lines(0.0, lz, lz / 2)
        z_mid = lz / 2
        zb = (0.0, lz)
    else:
        if graded:
            half = gl(0.0, lg / 2, hmin, hmax, g, fine_a=True)
            gate_z = km.merge_lines(half, lg - half[::-1])
            sd_lo = gl(-lsd, 0.0, hmin, hmax, g, fine_b=True)
            sd_hi = gl(lg, lg + lsd, hmin, hmax, g, fine_a=True)
        else:
            n_gate = max(1, math.ceil(lg / hmin - 1e-9))
            n_gate += n_gate % 2
            gate_z = km.uniform_lines(0.0, lg, lg / n_gate)
            sd_lo = km.geometric_lines(-lsd, 0.0, hmin, 1.0, fine_at="b")
            sd_hi = km.geometric_lines(lg, lg + lsd, hmin, 1.0, fine_at="a")
        zs = km.merge_lines(sd_lo, gate_z, sd_hi)
        z_mid = lg / 2
        zb = (-lsd, lg + lsd) if True else (0.0, lg)
    zlo, zhi = (0.0, zs[-1]) if extruded else (0.0, lg)

    def inside(c: tuple[float, float, float], b: tuple[float, ...]) -> bool:
        return all(b[i] < c[i] < b[i] + b[i + 3] for i in range(3))

    zsi = (0.0, zs[-1]) if extruded else (-lsd, lg + lsd)
    boxes = {
        "si": [(0, 0, zsi[0], w, t, zsi[1] - zsi[0])],
        "hfo2": [
            (-ox, -ox, zlo, ox, t + 2 * ox, zhi - zlo), (0, -ox, zlo, w, ox, zhi - zlo),
            (0, t, zlo, w, ox, zhi - zlo),
        ],
        "sio2": [(w, 0, zlo, sep, t, zhi - zlo)],
        "hzo": [(w + sep, 0, zlo, fe, t, zhi - zlo)],
    }  # fmt: skip

    def material(cx: float, cy: float, cz: float) -> str | None:
        for name, items in boxes.items():
            if any(inside((cx, cy, cz), b) for b in items):
                return name
        return None

    tol = 1e-3

    def contact(mat: str, axis: int, side: int, plane: float, nb: str | None) -> str | None:
        if mat == "si" and axis == 2 and not extruded:
            if side < 0 and abs(plane + lsd) < tol:
                return "source"
            if side > 0 and abs(plane - (lg + lsd)) < tol:
                return "drain"
        if mat == "hfo2":
            on_x = axis == 0 and side < 0 and abs(plane + ox) < tol
            on_y = axis == 1 and abs(plane - (-ox if side < 0 else t + ox)) < tol
            if on_x or on_y:
                return "gate"
        if mat == "hzo" and axis == 0 and side > 0 and abs(plane - xt) < tol:
            return "trim"
        return None

    msh = workdir / f"diag_pilot_{'ext' if extruded else '3d'}_{hmin:g}_{tag}.msh"
    stats = km.write_kuhn_mesh(msh, xs, ys, zs, material, contact)
    del zb
    return {
        "msh": msh, "stats": stats, "regions": dict(EPS), "si": "si", "hzo": "hzo",
        "contacts": {
            "gate": ("hfo2", "gate"), "trim": ("hzo", "trim"),
            "source": ("si", "source"), "drain": ("si", "drain"),
        },
        "z_mid": z_mid, "obs_box": (0.0, w, 0.0, t),
        "pol": {"x_face": w + sep, "y_range": (0.0, t)},
        "doping": "uniform_p" if extruded else "pilot",
        "label": (
            f"pilot geometry {'extruded' if extruded else 'finite z with S/D'}, hmin={hmin:g}"
            + (f", hmax={hmax:g}, grade={g:g}" if graded else " (uniform)")
        ),
    }  # fmt: skip


# ----------------------------------------------------------------------------- device


def _dual(vals: list[float]) -> dict[float, float]:
    return _pilot()._dual_widths(vals)  # type: ignore[no-any-return]


class DiagDevice:
    """DEVSIM device on a prepared spec; mode 'dielectric' or 'boltzmann'."""

    def __init__(self, cfg: dict[str, Any], spec: dict[str, Any], mode: str) -> None:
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
        self.d, self.cfg, self.spec, self.mode = d, cfg, spec, mode
        wf = cfg["doping_and_workfunctions"]
        self.vt = pr.KB_EV * cfg["tier_p"]["temperature_K"]
        self.newton = dict(cfg["solver"]["newton"])
        # modes add ingredients cumulatively: dielectric < wf < fixed < boltzmann
        rank = ("dielectric", "wf", "fixed", "boltzmann").index(mode)
        boltz, fixed = rank == 3, rank == 2
        self.off_g = wf["phi_i_V"] - wf["phi_m_gate_V"] if rank >= 1 else 0.0
        self.off_t = wf["phi_i_V"] - wf["phi_m_trim_V"]["V1"] if rank >= 1 else 0.0
        tag = uuid.uuid4().hex[:8]
        self.mesh_name, self.device = f"dg_mesh_{tag}", f"dg_dev_{tag}"
        dev, mesh = self.device, self.mesh_name
        stats = spec["stats"]
        regions = {r: e for r, e in spec["regions"].items() if r in stats["regions"]}
        d.create_gmsh_mesh(file=str(spec["msh"]), mesh=mesh)
        for name in regions:
            d.add_gmsh_region(
                mesh=mesh, gmsh_name=name, region=name,
                material="Silicon" if name == spec["si"] else "Oxide",
            )  # fmt: skip
        self.contacts = {c: spec["contacts"][c] for c in stats["contacts"]}
        for c, (region, _role) in self.contacts.items():
            d.add_gmsh_contact(mesh=mesh, gmsh_name=c, region=region, name=c, material="metal")
        pairs = {}
        for iname in stats["interfaces"]:
            for a in regions:
                for b in regions:
                    if iname == f"if_{a}_{b}":
                        pairs[iname] = (a, b)
        if len(pairs) != len(stats["interfaces"]):
            raise RuntimeError(f"unmapped interfaces {stats['interfaces']}")
        for i, (r0, r1) in pairs.items():
            d.add_gmsh_interface(mesh=mesh, gmsh_name=i, region0=r0, region1=r1, name=i)
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        self.coupling = [pr.coupling_report(dev, r) for r in regions]

        ni = wf["ni_m3"] * 1e-6
        nb, nsd = wf["body_p_m3"] * 1e-6, wf["sd_n_m3"] * 1e-6
        lg_cm = cfg["geometry_nm"]["gate_len"] * NM
        w_cm = wf["junction_width_nm"] * NM
        for param, val in (("V_t", self.vt), ("n_i", ni), ("q", pr.Q_C), ("SurfSigma", 0.0)):
            d.set_parameter(device=dev, name=param, value=val)
        si = spec["si"]
        for region, er in regions.items():
            d.set_parameter(
                device=dev, region=region, name="Permittivity", value=er * pr.EPS0_F_PER_CM
            )
            CreateSolution(dev, region, "Potential")
            ef = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
            CreateEdgeModel(dev, region, "ElectricField", ef)
            CreateEdgeModelDerivatives(dev, region, "ElectricField", ef, "Potential")
            CreateEdgeModel(dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField")
            CreateEdgeModelDerivatives(
                dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField", "Potential"
            )
            kw: dict[str, Any] = {}
            if region == si and fixed:
                CreateNodeModel(dev, region, "NetDoping", f"-{nb}")
                CreateNodeModel(dev, region, "PotentialNodeCharge", "-q*NetDoping")
                kw["node_model"] = "PotentialNodeCharge"
            elif region == si and boltz:
                if spec["doping"] == "pilot":
                    c = f"0.5*(tanh(z/{w_cm}) - tanh((z-{lg_cm})/{w_cm}))"
                    CreateNodeModel(dev, region, "NetDoping", f"{nsd}*(1-{c}) - {nb}*{c}")
                else:
                    CreateNodeModel(dev, region, "NetDoping", f"-{nb}")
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
            elif region == spec["hzo"]:
                CreateNodeModel(dev, region, "FixedShape", "0")
                CreateNodeModel(dev, region, "FixedCharge", "-SurfSigma*FixedShape")
                kw["node_model"] = "FixedCharge"
            d.equation(
                device=dev, region=region, name="PotentialEquation", variable_name="Potential",
                edge_model="PotentialEdgeFlux", variable_update="log_damp", **kw,
            )  # fmt: skip
        d.set_parameter(device=dev, name="gate_bc_value", value=0.0)
        d.set_parameter(device=dev, name="trim_bc_value", value=0.0)
        for c, (_region, role) in self.contacts.items():
            if role in ("source", "drain"):
                expr = "Potential - V_t*asinh(NetDoping/(2*n_i))"
            else:
                expr = f"Potential - {role}_bc_value"
            CreateContactNodeModel(dev, c, f"{c}_bc", expr)
            CreateContactNodeModel(dev, c, f"{c}_bc:Potential", "1")
            d.contact_equation(
                device=dev, contact=c, name="PotentialEquation", node_model=f"{c}_bc",
                edge_charge_model="PotentialEdgeFlux",
            )  # fmt: skip
        for i in pairs:
            nm = CreateContinuousInterfaceModel(dev, i, "Potential")
            d.interface_equation(
                device=dev, interface=i, name="PotentialEquation", interface_model=nm,
                type="continuous",
            )  # fmt: skip
        self._observable_nodes()
        self._face_shape()
        self.state = (float("nan"), 0.0)

    def _nodes(self, region: str, name: str) -> list[float]:
        return list(self.d.get_node_model_values(device=self.device, region=region, name=name))

    def _observable_nodes(self) -> None:
        si = self.spec["si"]
        x, y, z = (self._nodes(si, n) for n in ("x", "y", "z"))
        x0, x1, y0, y1 = (v * NM for v in self.spec["obs_box"])
        zm = self.spec["z_mid"] * NM
        e = 1e-4 * NM
        idx = [
            i for i in range(len(z))
            if abs(z[i] - zm) < e and x0 - e < x[i] < x1 + e and y0 - e < y[i] < y1 + e
        ]  # fmt: skip
        if not idx:
            raise RuntimeError("empty observable plane")
        wx = _dual([x[i] for i in idx])
        wy = _dual([y[i] for i in idx])
        self.idx = idx
        self.w = [wx[round(x[i], 12)] * wy[round(y[i], 12)] for i in idx]
        self.plane_area_cm2 = sum(self.w)

    def _face_shape(self) -> None:
        hz = self.spec["hzo"]
        x, y, z = (self._nodes(hz, n) for n in ("x", "y", "z"))
        vol = self._nodes(hz, "NodeVolume")
        xf = self.spec["pol"]["x_face"] * NM
        ylo, yhi = (v * NM for v in self.spec["pol"]["y_range"])
        e = 1e-4 * NM
        idx = [i for i in range(len(x)) if abs(x[i] - xf) < e and ylo - e < y[i] < yhi + e]
        wy, wz = _dual([y[i] for i in idx]), _dual([z[i] for i in idx])
        shape = [0.0] * len(x)
        total = 0.0
        for i in idx:
            a = wy[round(y[i], 12)] * wz[round(z[i], 12)]
            shape[i] = a / vol[i]
            total += a
        self.d.set_node_values(device=self.device, region=hz, name="FixedShape", values=shape)
        self.face_area_cm2 = total

    def _obs(self) -> tuple[float, float]:
        psi = self._nodes(self.spec["si"], "Potential")
        a = sum(self.w)
        mean = sum(wi * psi[i] for i, wi in zip(self.idx, self.w, strict=True)) / a
        m = max(psi[i] for i in self.idx)
        s = sum(
            wi * math.exp((psi[i] - m) / self.vt) for i, wi in zip(self.idx, self.w, strict=True)
        )
        eff = m + self.vt * math.log(s / a)
        return mean, eff

    def spread_Ut(self) -> float:
        psi = self._nodes(self.spec["si"], "Potential")
        v = [psi[i] for i in self.idx]
        return (max(v) - min(v)) / self.vt

    def goto(self, vg: float, dp: float = 0.0) -> None:
        d, dev = self.d, self.device
        vg0, dp0 = self.state
        if math.isnan(vg0):
            vg0 = 0.0
        step = self.cfg["solver"]["bias_step_max_V"]
        n = max(1, math.ceil(abs(vg - vg0) / step))
        for k in range(1, n + 1):
            f = k / n
            v, p = vg0 + (vg - vg0) * f, dp0 + (dp - dp0) * f
            d.set_parameter(device=dev, name="gate_bc_value", value=v + self.off_g)
            d.set_parameter(device=dev, name="trim_bc_value", value=self.off_t)
            d.set_parameter(device=dev, name="SurfSigma", value=p * 1e-6)
            d.solve(type="dc", **self.newton)
            self.state = (v, p)

    def obs(self, vg: float, dp: float = 0.0) -> tuple[float, float]:
        self.goto(vg, dp)
        return self._obs()

    def find_vg(self, which: int, target: float, dp: float, vg_read: float = 0.0) -> dict[str, Any]:
        """Secant for obs[which](Vg; dp) = target (which 0 = psi_mean, 1 = psi_eff)."""
        rc = self.cfg["observable"]["root_finder"]
        tol, nmax = rc["residual_V"], rc["max_iterations"]
        try:
            va = vg_read
            ra = self.obs(va, dp)[which] - target
            if abs(ra) <= tol:
                return {"status": "converged", "dvth_V": 0.0, "iterations": 0}
            vb = va - ra
            for it in range(1, nmax + 1):
                rb = self.obs(vb, dp)[which] - target
                if abs(rb) <= tol:
                    return {"status": "converged", "dvth_V": vb - vg_read, "iterations": it,
                            "residual_V": rb}  # fmt: skip
                if rb == ra:
                    break
                va, ra, vb = vb, rb, vb - rb * (vb - va) / (rb - ra)
            return {"status": "ROOT_NOT_CONVERGED", "dvth_V": None}
        except Exception as exc:
            return {
                "status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:100]}",
                "dvth_V": None,
            }

    def levels(self, levels: list[float], k_ref: float) -> dict[str, Any]:
        """dVth at each dP (uC/cm^2) for both observables, with the E07 K-map value."""
        self.goto(0.0, 0.0)
        base = self._obs()
        rows = []
        for lv in levels:
            row: dict[str, Any] = {"level_uC_cm2": lv, "dvth_E07map_V": k_ref * lv * 1e-2}
            for which, name in ((0, "area_mean"), (1, "exp_weighted")):
                t0 = time.perf_counter()
                r = self.find_vg(which, base[which], lv)
                row[name] = {**r, "seconds": time.perf_counter() - t0}
                self.goto(0.0, 0.0)
            row["spread_Ut_at_read"] = None
            rows.append(row)
        self.goto(0.0, 1.0)
        spread = self.spread_Ut()
        self.goto(0.0, 0.0)
        return {"baseline_psi_mean_V": base[0], "baseline_psi_eff_V": base[1],
                "spread_Ut_dP_plus1": spread, "levels": rows}  # fmt: skip

    def linear_k(self, dp: float = 1.0, step: float = 0.01) -> dict[str, Any]:
        """K_psi = d psi / dP and alpha_g = d psi / dVg (both observables) for a linear device."""
        self.goto(0.0, 0.0)
        b = self._obs()
        self.goto(0.0, dp)
        p = self._obs()
        self.goto(0.0, 0.0)
        hi, lo = self.obs(step), self.obs(-step)
        self.goto(0.0, 0.0)
        k = [(p[i] - b[i]) / (dp * 1e-2) for i in range(2)]  # V m^2/C
        al = [(hi[i] - lo[i]) / (2 * step) for i in range(2)]
        return {"K_psi_V_m2_per_C": {"area_mean": k[0], "exp_weighted": k[1]},
                "alpha_g": {"area_mean": al[0], "exp_weighted": al[1]}}  # fmt: skip

    def close(self) -> None:
        d = self.d
        if self.device in d.get_device_list():
            d.delete_device(device=self.device)
        if self.mesh_name in d.get_mesh_list():
            d.delete_mesh(mesh=self.mesh_name)


# ----------------------------------------------------------------------------- F1 reference


def f1_reference() -> dict[str, Any]:
    """K_psi[n, trim_n] and alpha_g[n] from the F1 coupling extraction (levels 4, 8, 16)."""
    from vtrim.experiments._electrostatics import LEVELS, coupling_levels

    out = []
    for sub, lev in zip(LEVELS, coupling_levels().levels, strict=True):
        k = float(lev.K_psi_V_m2_per_C[0, 0])
        al = float(lev.alpha_g[0])
        out.append({"subdivisions": sub, "K_psi_n_trim_n_V_m2_per_C": k, "alpha_g_n": al,
                    "K_Vth_V_m2_per_C": -k / al})  # fmt: skip
    return {"levels": out, "metric": "M1 area-mean psi over channel_n (coupling.channel_potential)",
            "source": "vtrim.experiments._electrostatics.coupling_levels()"}  # fmt: skip


# ----------------------------------------------------------------------------- tasks

CORE = [-1.0, -0.5, 0.5, 1.0]
INFO = [-2.0, 2.0]


def _mem_gb() -> float:
    import resource  # POSIX only; the diagnostics run in WSL

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def _run_case(cfg: dict[str, Any], spec: dict[str, Any], mode: str, k_ref: float,
              levels: list[float], linear: bool) -> dict[str, Any]:  # fmt: skip
    t0 = time.perf_counter()
    dev = DiagDevice(cfg, spec, mode)
    try:
        out: dict[str, Any] = {
            "label": spec["label"], "mode": mode, "nodes": spec["stats"]["nodes"],
            "tets": spec["stats"]["tets"], "grid_cells": spec["stats"]["grid_cells"],
            "coupling_diagnostics": dev.coupling, "face_area_cm2": dev.face_area_cm2,
        }  # fmt: skip
        if linear:
            out["linear_K_alpha"] = dev.linear_k()
        out.update(dev.levels(levels, k_ref))
    finally:
        dev.close()
    out["seconds"] = time.perf_counter() - t0
    out["peak_rss_GB_so_far"] = _mem_gb()
    return out


def run_task(task: str, workdir: Path, hmin: float | None, only: str | None) -> dict[str, Any]:
    pl = _pilot()
    cfg, sha = pl.load_config()
    if sha != pl.FROZEN_SHA256:
        return {"status": "config_hash_mismatch"}
    if not _probe().backend_status()["devsim"]["available"]:
        return {"status": "unavailable"}
    workdir.mkdir(parents=True, exist_ok=True)
    k_ref = cfg["variants"]["V1"]["V1-A"]["K_Vth_n_trim_n_V_m2_per_C"]
    out: dict[str, Any] = {"label": LABEL, "fidelity": FIDELITY, "is_fixture": True,
                           "classification": "assumed", "task": task,
                           "e07_K_Vth_V_m2_per_C": k_ref}  # fmt: skip
    levels = CORE + INFO
    if task == "d1":
        out["f1_reference"] = f1_reference()
        cases: dict[str, Any] = {}

        def f1(h: float) -> Any:
            return spec_f1_extruded(h, workdir)

        def px(h: float) -> Any:
            return spec_pilot(cfg, workdir, extruded=True, hmin=h)

        todo = [
            ("step0_dielectric_F1xs_h1.0", lambda: (f1(1.0), "dielectric", True)),
            ("step0_dielectric_F1xs_h0.5", lambda: (f1(0.5), "dielectric", True)),
            ("step1_wf_F1xs_h1.0", lambda: (f1(1.0), "wf", True)),
            ("step2_fixed_doping_F1xs_h1.0", lambda: (f1(1.0), "fixed", True)),
            ("step3_4_boltzmann_F1xs_h1.0", lambda: (f1(1.0), "boltzmann", False)),
            ("step5_boltzmann_pilotxs_h1.0", lambda: (px(1.0), "boltzmann", False)),
            ("step5_boltzmann_pilotxs_h0.667", lambda: (px(2 / 3), "boltzmann", False)),
            ("side_dielectric_pilotxs_h1.0", lambda: (px(1.0), "dielectric", True)),
        ]
        for name, mk in todo:
            if only and name != only:
                continue
            spec, mode, lin = mk()
            cases[name] = _run_case(cfg, spec, mode, k_ref, levels, lin)
        out["cases"] = cases
    elif task == "d2":
        spec = spec_pilot(cfg, workdir, extruded=False, hmin=1.0)
        out["case"] = _run_case(cfg, spec, "boltzmann", k_ref, levels, False)
        out["pilot_report_check"] = "compare with docs/software/wall3d_pilot_v1_report.json (h=1.0)"
    elif task == "d3":
        assert hmin is not None
        spec = spec_pilot(cfg, workdir, extruded=False, hmin=hmin, hmax=2.0, g=0.4, tag="g")
        out["case"] = _run_case(cfg, spec, "boltzmann", k_ref, [1.0], False)
        out["hmin_nm"] = hmin
    else:
        raise ValueError(task)
    out["status"] = "done"
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--task", choices=("d1", "d2", "d3"), required=True)
    ap.add_argument("--hmin", type=float, default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--workdir", type=Path, default=Path("wall3d_diag_work"))
    ap.add_argument("--json", type=Path, default=None)
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    rep = run_task(a.task, a.workdir, a.hmin, a.only)
    rep["wall_seconds"] = time.perf_counter() - t0
    cfg, sha = _pilot().load_config()
    prov = _probe().provenance({"mode": f"diag_{a.task}", "pilot_config": cfg})
    prov["pilot_config_file_sha256"] = sha
    rep["provenance"] = prov
    text = json.dumps(rep, indent=2, default=str)
    if a.json:
        a.json.write_text(text, encoding="utf-8")
    print(text[-3000:])
    return 0 if rep.get("status") in {"done", "unavailable"} else 1


if __name__ == "__main__":
    sys.exit(main())
