"""3D wall feasibility probe: Kuhn 3D mesh + DEVSIM equilibrium Poisson (no transport).

FEASIBILITY CHECK ONLY. It reports mesh size, solve time, convergence status and peak memory.
It computes no dVth and makes no G3 claim. Fidelity: F0 numerics (classical Boltzmann, fixture
parameters, `is_fixture: true`, `classification: assumed`). See tcad/devsim/WALL3D_PILOT.md.

Geometry (one tier, wall side, B1/V1 footprint of src/vtrim/device/geometry.py extruded along
z, the transport direction). Silicon sheet x in [0, W], y in [0, T], z in [-L_sd, L_g + L_sd];
three-sided HfO2 gate dielectric over z in [0, L_g] (left, top, bottom); wall on the +x face over
z in [0, L_g]: SiO2 separation, then HZO (linear dielectric, P = 0 here). Metals are Dirichlet
contact surfaces on the outer dielectric faces (gate, trim); source and drain are ohmic contacts
on the z end faces. No fill dielectric: free faces are zero-flux (natural) boundaries.

Units: mesh coordinates in nm are scaled to cm in the .msh file, DEVSIM works in
cm, V, F/cm, cm^-3. Inputs and the report are converted at the boundaries. Equations:
div(eps grad psi) + q (p - n + N_D - N_A) = 0, n = ni exp(psi/Vt), p = ni exp(-psi/Vt),
psi measured from the intrinsic level of silicon. Equilibrium: Vs = Vd = Vg = Vtrim = 0.

Benchmark first: `plate_check` solves a 3D two-slab parallel plate and compares with the series
capacitor closed form (tolerance 2 %, fixed before the first run). Gate W0 = `w0_refinement`.
Meshes: the primary path is a tensor-product Kuhn tet mesh (`kuhn_mesh.py`, no Gmsh) with stock
DEVSIM couplings (`coupling="devsim"`), which is Delaunay so the Voronoi couplings are exact and
non-negative. Unstructured Gmsh tets fail with stock couplings (WALL3D_PILOT.md section 3, root
cause); `coupling="p1fem"` (`apply_p1_fem_couples`) is a labelled cross-check on them, not for
transport. W0b (`w0b_run`): nonlinear MOS capacitor, 3D Kuhn vs 2D DEVSIM, criteria pre-registered.

Run (WSL): python tcad/devsim/wall3d_probe.py --h-nm 2.0 --json out.json
Missing backends are reported as `unavailable`; the script never raises for that.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import math
import platform
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
COUPLINGS = ("devsim", "p1fem")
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


def _kuhn() -> Any:
    """Load the sibling kuhn_mesh module (numpy only; no Gmsh needed)."""
    key = "kuhn_mesh_loaded"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / "kuhn_mesh.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def backend_status() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("gmsh", "devsim"):
        try:
            mod = importlib.import_module(name)
            out[name] = {"available": True, "version": str(mod.__version__)}
        except Exception as exc:  # optional backend: report, never raise
            out[name] = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    return out


def provenance(config: dict[str, Any]) -> dict[str, Any]:
    """Run provenance: git commit (and dirty flag), config sha256, run environment."""
    root = HERE.parents[1]

    def git(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", "-c", "safe.directory=*", *args],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            return out.stdout.strip()
        except Exception:
            return None

    dirty = git("status", "--porcelain", "--untracked-files=no", "--", "src", "tcad", "configs")
    env: dict[str, Any] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": __import__("os").cpu_count(),
        "backends": backend_status(),
    }
    try:
        import numpy

        env["numpy"] = numpy.__version__
    except Exception:
        env["numpy"] = None
    blob = json.dumps(config, sort_keys=True, default=str).encode()
    import os

    commit = git("rev-parse", "HEAD")
    source = "git"
    if commit is None and os.environ.get("VTRIM_GIT_COMMIT"):
        # git cannot read a Windows worktree from WSL: the launcher passes the commit it ran from
        commit, source = os.environ["VTRIM_GIT_COMMIT"], "env VTRIM_GIT_COMMIT"
        dirty = os.environ.get("VTRIM_GIT_DIRTY", "")
    return {
        "git_commit": commit,
        "git_commit_source": source,
        "git_dirty": None if dirty is None else bool(dirty),
        "config": config,
        "config_sha256": hashlib.sha256(blob).hexdigest(),
        "run_env": env,
    }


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


def build_wall_mesh_kuhn(
    geo: WallGeometry,
    h_nm: float,
    out_file: Path,
    grade: float = 1.0,
    *,
    variant: str = "V1",
    mid_plane: bool = False,
    b1_wall_nm: float = 15.0,
) -> dict[str, Any]:
    """Tensor-product Kuhn mesh of the wall geometry (primary path; no Gmsh).

    Grid planes sit on every material interface, so the mesh conforms exactly. `h_nm` is the
    target cell size per interval (n = ceil(L/h) equal cells); `grade` > 1 grows the source/drain
    cells geometrically away from the channel (non-uniform spacing, still Delaunay).
    `variant="B1"` replaces the separation and film by one passive SiO2 wall of width
    `b1_wall_nm` (= sep + film + metal of the F1 B1 footprint) with no trim contact; V1 and B2
    share the geometry. `mid_plane=True` makes the gate-length cell count even, so a grid plane
    sits exactly at z = L_g/2 (the barrier plane of the pilot observable).
    """
    if variant not in ("V1", "B1", "B2"):
        raise ValueError(f"variant must be V1, B1 or B2, got {variant!r}")
    km = _kuhn()
    w, t, lg, lsd = geo.width_nm, geo.thickness_nm, geo.gate_len_nm, geo.sd_len_nm
    ox, sep, fe = geo.gate_ox_nm, geo.wall_sep_nm, geo.hzo_nm
    x_trim = w + sep + fe
    if variant == "B1":
        x_end = w + b1_wall_nm
        wall_x = km.uniform_lines(w, x_end, h_nm)
    else:
        wall_x = km.merge_lines(
            km.uniform_lines(w, w + sep, h_nm), km.uniform_lines(w + sep, x_trim, h_nm)
        )
    xs = km.merge_lines(km.uniform_lines(-ox, 0.0, h_nm), km.uniform_lines(0.0, w, h_nm), wall_x)
    ys = km.merge_lines(
        km.uniform_lines(-ox, 0.0, h_nm),
        km.uniform_lines(0.0, t, h_nm),
        km.uniform_lines(t, t + ox, h_nm),
    )
    n_gate = max(1, math.ceil(lg / h_nm - 1e-9))
    if mid_plane and n_gate % 2:
        n_gate += 1
    zs = km.merge_lines(
        km.geometric_lines(-lsd, 0.0, h_nm, grade, fine_at="b"),
        km.uniform_lines(0.0, lg, lg / n_gate),
        km.geometric_lines(lg, lg + lsd, h_nm, grade, fine_at="a"),
    )

    def inside(c: tuple[float, float, float], b: tuple[float, ...]) -> bool:
        return all(b[i] < c[i] < b[i] + b[i + 3] for i in range(3))

    boxes = {
        "silicon": [(0, 0, -lsd, w, t, lg + 2 * lsd)],
        "gate_ox": [
            (-ox, -ox, 0, ox, t + 2 * ox, lg),
            (0, -ox, 0, w, ox, lg),
            (0, t, 0, w, ox, lg),
        ],
    }
    if variant == "B1":
        boxes["wall_pass"] = [(w, 0, 0, b1_wall_nm, t, lg)]
    else:
        boxes["wall_sep"] = [(w, 0, 0, sep, t, lg)]
        boxes["hzo"] = [(w + sep, 0, 0, fe, t, lg)]

    def material(cx: float, cy: float, cz: float) -> str | None:
        for name, items in boxes.items():
            if any(inside((cx, cy, cz), b) for b in items):
                return name
        return None

    def contact(mat: str, axis: int, side: int, coord: float) -> str | None:
        tol = SURFACE_TOL_NM
        if mat == "silicon" and axis == 2:
            if side < 0 and abs(coord + lsd) < tol:
                return "source"
            if side > 0 and abs(coord - (lg + lsd)) < tol:
                return "drain"
        if mat == "gate_ox":
            on_x = axis == 0 and side < 0 and abs(coord + ox) < tol
            on_y = axis == 1 and abs(coord - (-ox if side < 0 else t + ox)) < tol
            if on_x or on_y:
                return "gate"
        if mat == "hzo" and axis == 0 and side > 0 and abs(coord - x_trim) < tol:
            return "trim"
        return None

    t0 = time.perf_counter()
    stats = km.write_kuhn_mesh(out_file, xs, ys, zs, material, contact)
    stats.update(
        h_nm=h_nm, grade=grade, variant=variant, mesh_seconds=time.perf_counter() - t0, mesh="kuhn"
    )
    return stats


def coupling_report(device: str, region: str) -> dict[str, Any]:
    """Consistency of DEVSIM's edge couplings in one 3D region (as currently set).

    `volume_ratio` = sum(EdgeCouple*EdgeLength)/3 over the true tet volume; it is 1 to round-off
    only if the dual-cell couplings reproduce the region volume (Delaunay-compatible mesh).
    `negative_edges` counts EdgeCouple < -1e-12 * max(EdgeCouple).
    """
    import devsim as d
    import numpy as np

    def nodes(name: str) -> Any:
        return np.asarray(d.get_node_model_values(device=device, region=region, name=name))

    x = np.column_stack([nodes("x"), nodes("y"), nodes("z")])
    el = np.asarray(d.get_element_node_list(device=device, region=region), dtype=np.int64)
    pts = x[el]
    vol = np.abs(np.linalg.det(pts[:, 1:, :] - pts[:, :1, :])) / 6.0
    ec = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeCouple"))
    length = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeLength"))
    return {
        "region": region,
        "tets": int(len(el)),
        "volume_ratio": float((ec * length).sum() / 3.0 / vol.sum()),
        "node_volume_ratio": float(nodes("NodeVolume").sum() / vol.sum()),
        "negative_edges": int((ec < -1e-12 * ec.max()).sum()),
        "edges": int(len(ec)),
    }


def _vt(temp_k: float) -> float:
    return KB_EV * temp_k


def apply_p1_fem_couples(device: str, region: str) -> dict[str, Any]:
    """CROSS-CHECK ONLY (`coupling="p1fem"`, not the default): P1-FEM EdgeCouple and NodeVolume.

    Replaces DEVSIM's 3D Voronoi EdgeCouple and NodeVolume by consistent P1-FEM values, which
    makes unstructured Gmsh tets usable. The primary path is the Kuhn tensor-product mesh with
    DEVSIM's stock couplings (`build_wall_mesh_kuhn`), which is Delaunay and needs no override.
    SG-monotonicity caveat: the P1 weights are negative on obtuse tets (17 to 24 % of the edges
    on the Gmsh meshes here), so the discrete operator is not an M-matrix and
    Scharfetter-Gummel drift-diffusion is not guaranteed monotone; do not use this override for
    Tier T transport.

    DEVSIM builds EdgeCouple (dual-face area) and NodeVolume from circumcentres. On tetrahedra
    that are not Delaunay-compatible (obtuse dihedral angles, which every Gmsh tet mesh of this
    geometry contains, including the transfinite one) the per-element contributions are negative
    and DEVSIM does not carry them (min ElementEdgeCouple = 0), so sum(EdgeCouple*EdgeLength)/3
    exceeds the true volume (4/3 in the structured case) and a linear potential is not a discrete
    solution. See WALL3D_PILOT.md section 3.

    For each tet T (volume V, barycentric gradients g_i) the P1 stiffness is
    K_ij = V g_i . g_j. The DEVSIM edge flux is EdgeCouple * eps * (phi0 - phi1) / L, so the
    exact P1 operator is obtained with EdgeCouple_ij = L_ij * w_ij, w_ij = -sum_T V_T g_i . g_j.
    NodeVolume becomes the lumped barycentric volume sum_T V_T / 4 (positive, sums to the true
    volume). The weights can be negative on obtuse tets (no M-matrix property): fine for Poisson,
    a caveat for drift-diffusion. The edge flux models (ElectricField, flux) are unchanged.
    Units: cm, cm^2, cm^3 (DEVSIM). Returns diagnostics.
    """
    import devsim as d
    import numpy as np

    def nodes(name: str) -> Any:
        return np.asarray(d.get_node_model_values(device=device, region=region, name=name))

    x = np.column_stack([nodes("x"), nodes("y"), nodes("z")])
    el = np.asarray(d.get_element_node_list(device=device, region=region), dtype=np.int64)
    d.edge_from_node_model(device=device, region=region, node_model="node_index")
    n0 = np.asarray(
        d.get_edge_model_values(device=device, region=region, name="node_index@n0"), dtype=np.int64
    )
    n1 = np.asarray(
        d.get_edge_model_values(device=device, region=region, name="node_index@n1"), dtype=np.int64
    )
    length = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeLength"))
    old = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeCouple"))

    p = x[el]  # (nt, 4, 3)
    mat = np.concatenate([np.ones((len(el), 4, 1)), p], axis=2)  # barycentric coefficients
    inv = np.linalg.inv(mat)  # columns: [a_i, b_i, c_i, d_i] -> grad lambda_i = inv[:, 1:, i]
    grad = np.transpose(inv[:, 1:, :], (0, 2, 1))  # (nt, 4, 3)
    vol = np.abs(np.linalg.det(mat)) / 6.0
    stiff = vol[:, None, None] * np.einsum("tik,tjk->tij", grad, grad)  # (nt, 4, 4)

    n_nodes = len(x)
    key_all = []
    val_all = []
    for i in range(4):
        for j in range(i + 1, 4):
            a = np.minimum(el[:, i], el[:, j])
            b = np.maximum(el[:, i], el[:, j])
            key_all.append(a * n_nodes + b)
            val_all.append(-stiff[:, i, j])
    keys = np.concatenate(key_all)
    vals = np.concatenate(val_all)
    ekey = np.minimum(n0, n1) * n_nodes + np.maximum(n0, n1)
    order = np.argsort(ekey)
    pos = np.searchsorted(ekey[order], keys)
    if not np.array_equal(ekey[order][pos], keys):
        raise RuntimeError("element edge not found in the DEVSIM edge list")
    w = np.zeros(len(ekey))
    np.add.at(w, order[pos], vals)
    d.set_edge_values(device=device, region=region, name="EdgeCouple", values=list(w * length))

    nvol = np.zeros(n_nodes)
    for i in range(4):
        np.add.at(nvol, el[:, i], vol / 4.0)
    d.set_node_values(device=device, region=region, name="NodeVolume", values=list(nvol))
    back = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeCouple"))
    back_v = nodes("NodeVolume")
    if not (np.allclose(back, w * length, rtol=1e-12) and np.allclose(back_v, nvol, rtol=1e-12)):
        raise RuntimeError("DEVSIM did not accept the EdgeCouple/NodeVolume override")
    return {
        "region": region,
        "tets": int(len(el)),
        "volume_cm3": float(vol.sum()),
        "devsim_volume_ratio": float((old * length).sum() / 3.0 / vol.sum()),
        "neg_edge_weights": int((w < 0).sum()),
        "edges": int(len(w)),
    }


def _interp_potential(device: str, region: str, point_nm: tuple[float, float, float]) -> float:
    """P1 (barycentric) interpolation of Potential at a point (nm) inside `region`."""
    import devsim as d
    import numpy as np

    def nodes(name: str) -> Any:
        return np.asarray(d.get_node_model_values(device=device, region=region, name=name))

    x = np.column_stack([nodes("x"), nodes("y"), nodes("z")])
    psi = nodes("Potential")
    el = np.asarray(d.get_element_node_list(device=device, region=region), dtype=np.int64)
    q = np.asarray(point_nm) * NM_TO_CM
    pts = x[el]
    mat = np.concatenate([np.ones((len(el), 4, 1)), pts], axis=2)
    lam = np.einsum("tij,j->ti", np.linalg.inv(mat).transpose(0, 2, 1), np.r_[1.0, q])
    t = int(np.argmax(lam.min(axis=1)))
    if lam[t].min() < -1e-9:
        raise ValueError(f"point {point_nm} is outside region {region}")
    return float(lam[t] @ psi[el[t]])


def _check_coupling(coupling: str) -> None:
    if coupling not in COUPLINGS:
        raise ValueError(f"coupling must be one of {COUPLINGS}, got {coupling!r}")


def solve_wall_poisson(
    msh: Path,
    geo: WallGeometry,
    mesh_stats: dict[str, Any],
    coupling: str = "devsim",
    probe_points_nm: tuple[tuple[float, float, float], ...] = (),
) -> dict[str, Any]:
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

    _check_coupling(coupling)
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
        if coupling == "p1fem":
            for region in regions:
                apply_p1_fem_couples(dev, region)
        result["coupling_diagnostics"] = [coupling_report(dev, region) for region in regions]
        result["coupling"] = coupling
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
            if probe_points_nm:
                result["probe_psi_V"] = [
                    _interp_potential(dev, "silicon", pt) for pt in probe_points_nm
                ]
        return result
    finally:
        if dev in d.get_device_list():
            d.delete_device(device=dev)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


PLATE_A_NM, PLATE_T1_NM, PLATE_T2_NM = 20.0, 4.0, 6.0  # lateral side, slab thicknesses (z)


def _plate_mesh_gmsh(msh: Path, h_nm: float, algo3d: int, structured: bool) -> int:
    """Gmsh tets for the plate benchmark (contrast / P1-FEM cross-check). Returns node count."""
    import gmsh

    a_nm, t1_nm, t2_nm = PLATE_A_NM, PLATE_T1_NM, PLATE_T2_NM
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
        _, node_tags, _ = gmsh.model.mesh.getNodes()
        n_nodes = int(len(node_tags))
    finally:
        gmsh.finalize()
    return n_nodes


def _plate_mesh_kuhn(msh: Path, h_nm: float, grade: float) -> int:
    """Kuhn tets for the plate benchmark. `grade` > 1 makes the grid non-uniform on every axis.

    Lateral lines grow geometrically from x = 0 and from y = 20 nm (different directions on the
    two axes); z lines refine toward the interface in slab 1 and away from it in slab 2.
    """
    km = _kuhn()
    a_nm, t1_nm, t2_nm = PLATE_A_NM, PLATE_T1_NM, PLATE_T2_NM
    xs = km.geometric_lines(0.0, a_nm, h_nm, grade, fine_at="a")
    ys = km.geometric_lines(0.0, a_nm, h_nm, grade, fine_at="b")
    zs = km.merge_lines(
        km.geometric_lines(0.0, t1_nm, h_nm, grade, fine_at="b"),
        km.geometric_lines(t1_nm, t1_nm + t2_nm, h_nm, grade, fine_at="a"),
    )

    def material(cx: float, cy: float, cz: float) -> str | None:
        return "s1" if cz < t1_nm else "s2"

    def contact(mat: str, axis: int, side: int, coord: float) -> str | None:
        if axis != 2:
            return None
        return "bottom" if side < 0 else "top"

    return int(km.write_kuhn_mesh(msh, xs, ys, zs, material, contact)["nodes"])


def plate_check(
    workdir: Path,
    bias_v: float = 1.0,
    h_nm: float = 2.0,
    algo3d: int = 1,
    same_eps: bool = False,
    structured: bool = False,
    coupling: str = "devsim",
    mesh_kind: str = "kuhn",
    grade: float = 1.0,
) -> dict[str, Any]:
    """3D benchmark W0: two dielectric slabs between two plates vs the series capacitor.

    Reports the capacitance error (contact charge) and the maximum deviation of the nodal
    potential from the exact piecewise-linear profile (mV). Primary path: `mesh_kind="kuhn"` (no
    Gmsh) with `coupling="devsim"` (stock Voronoi couplings, exact on Delaunay Kuhn tets), any
    `grade` (>1: non-uniform grid). `mesh_kind="gmsh"` (`structured` = transfinite) with
    `coupling="devsim"` is the failing contrast; with `"p1fem"` it is the cross-check.
    """
    import devsim as d
    from devsim.python_packages.model_create import (
        CreateContactNodeModel,
        CreateContinuousInterfaceModel,
        CreateEdgeModel,
        CreateEdgeModelDerivatives,
        CreateSolution,
    )

    _check_coupling(coupling)
    if mesh_kind not in ("kuhn", "gmsh"):
        raise ValueError(f"mesh_kind must be 'kuhn' or 'gmsh', got {mesh_kind!r}")
    a_nm, t1_nm, t2_nm = PLATE_A_NM, PLATE_T1_NM, PLATE_T2_NM
    eps = {"s1": 11.7, "s2": 11.7 if same_eps else 3.9}
    workdir.mkdir(parents=True, exist_ok=True)
    msh = workdir / "plate3d.msh"
    if mesh_kind == "kuhn":
        n_nodes = _plate_mesh_kuhn(msh, h_nm, grade)
    else:
        n_nodes = _plate_mesh_gmsh(msh, h_nm, algo3d, structured)
    mesh, dev = "plate_mesh", "plate_dev"
    try:
        d.create_gmsh_mesh(file=str(msh), mesh=mesh)
        d.add_gmsh_region(mesh=mesh, gmsh_name="s1", region="s1", material="Silicon")
        d.add_gmsh_region(mesh=mesh, gmsh_name="s2", region="s2", material="Oxide")
        d.add_gmsh_contact(
            mesh=mesh, gmsh_name="bottom", region="s1", name="bottom", material="metal"
        )
        d.add_gmsh_contact(mesh=mesh, gmsh_name="top", region="s2", name="top", material="metal")
        iface_group = "if_s1_s2" if mesh_kind == "kuhn" else "iface"
        d.add_gmsh_interface(
            mesh=mesh, gmsh_name=iface_group, region0="s1", region1="s2", name="iface"
        )
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        if coupling == "p1fem":
            for region in eps:
                apply_p1_fem_couples(dev, region)
        report = [coupling_report(dev, region) for region in eps]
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
        # exact profile: D continuous, E1 = V / (t1 + t2 eps1/eps2), E2 = E1 eps1/eps2
        e1 = bias_v / (t1_nm + t2_nm * eps["s1"] / eps["s2"])
        e2 = e1 * eps["s1"] / eps["s2"]
        max_dev = 0.0
        for region in eps:
            zs = d.get_node_model_values(device=dev, region=region, name="z")
            ps = d.get_node_model_values(device=dev, region=region, name="Potential")
            for zc, ph in zip(zs, ps, strict=True):
                z_nm = zc / NM_TO_CM
                exact = e1 * z_nm if z_nm <= t1_nm else e1 * t1_nm + e2 * (z_nm - t1_nm)
                max_dev = max(max_dev, abs(ph - exact))
        return {
            "coupling": coupling,
            "mesh_kind": mesh_kind,
            "structured": structured and mesh_kind == "gmsh",
            "grade": grade,
            "h_nm": h_nm,
            "nodes": n_nodes,
            "volume_ratio": [r["volume_ratio"] for r in report],
            "negative_edges": sum(r["negative_edges"] for r in report),
            "max_dev_from_exact_mV": max_dev * 1e3,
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


def w0_refinement(
    workdir: Path, h_nm_list: tuple[float, ...] = (4.0, 2.0, 1.0, 0.5), grade: float = 1.4
) -> dict[str, Any]:
    """W0 gate: mesh-refinement table for the plate benchmark and the uniform-slab linearity.

    Gate rows (role `gate`, need DEVSIM only): Kuhn tets with stock DEVSIM couplings, uniform
    (grade 1) and non-uniform (`grade`) grids, two-slab and uniform-slab. Cross-check rows (role
    `p1fem`) and contrast rows (role `gmsh_stock`, expected to fail) need Gmsh and are listed in
    `skipped` when it is missing. `status` is `pass` iff every gate row passes.
    """
    backends = backend_status()
    if not backends["devsim"]["available"]:
        return {"status": "unavailable", "backends": backends}
    have_gmsh = backends["gmsh"]["available"]
    rows: list[dict[str, Any]] = []

    def add(role: str, uniform_slab: bool, h: float, **kw: Any) -> None:
        r = plate_check(workdir, h_nm=h, same_eps=uniform_slab, **kw)
        r.update(role=role, uniform_slab=uniform_slab)
        rows.append(r)

    for g in (1.0, grade):
        for uniform_slab in (False, True):
            for h in h_nm_list:
                add("gate", uniform_slab, h, coupling="devsim", mesh_kind="kuhn", grade=g)
    skipped: list[str] = []
    if have_gmsh:
        for structured in (False, True):
            for uniform_slab in (False, True):
                for h in h_nm_list:
                    kw = {"mesh_kind": "gmsh", "structured": structured}
                    add("p1fem", uniform_slab, h, coupling="p1fem", **kw)
                    add("gmsh_stock", uniform_slab, h, coupling="devsim", **kw)
    else:
        skipped = ["p1fem", "gmsh_stock"]
    gate = [r for r in rows if r["role"] == "gate"]
    return {
        "status": "pass" if all(r["passed"] for r in gate) else "fail",
        "tolerance": PLATE_TOL,
        "backends": backends,
        "skipped": skipped,
        "rows": rows,
    }


# ---------------------------------------------------------------------------------------------
# Wall cross-check: Kuhn + stock couplings vs unstructured Gmsh + P1-FEM (needs Gmsh)
# ---------------------------------------------------------------------------------------------


def wall_probe_points_nm(geo: WallGeometry) -> tuple[tuple[float, float, float], ...]:
    """Channel probe points (nm): centre, near the gate side, near the wall, in the source side."""
    w, t, lg = geo.width_nm, geo.thickness_nm, geo.gate_len_nm
    return (
        (0.5 * w, 0.5 * t, 0.5 * lg),
        (0.25 * w, 0.5 * t, 0.5 * lg),
        (0.75 * w, 0.5 * t, 0.5 * lg),
        (0.5 * w, 0.25 * t, 0.25 * lg),
        (0.5 * w, 0.5 * t, 0.9 * lg),
    )


def wall_crosscheck(
    workdir: Path, h_nm: float, geo: WallGeometry | None = None, grade: float = 1.0
) -> dict[str, Any]:
    """Equilibrium wall Poisson two ways: Kuhn+stock vs unstructured Gmsh+P1-FEM, same geometry.

    Reports the potential at channel probe points for each and their difference (mV). Different
    meshes and different discretisations: agreement is discretisation-independence evidence, not
    a convergence proof.
    """
    geo = geo or WallGeometry()
    pts = wall_probe_points_nm(geo)
    workdir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Any] = {"points_nm": pts, "h_nm": h_nm}
    k_msh = workdir / "wall_kuhn.msh"
    k_stats = build_wall_mesh_kuhn(geo, h_nm, k_msh, grade)
    out["kuhn"] = {
        "mesh": k_stats,
        "solve": solve_wall_poisson(k_msh, geo, k_stats, "devsim", pts),
    }
    g_msh = workdir / "wall_gmsh.msh"
    g_stats = build_wall_mesh(geo, h_nm, g_msh)
    out["gmsh_p1fem"] = {
        "mesh": g_stats,
        "solve": solve_wall_poisson(g_msh, geo, g_stats, "p1fem", pts),
    }
    a = out["kuhn"]["solve"].get("probe_psi_V")
    b = out["gmsh_p1fem"]["solve"].get("probe_psi_V")
    if a and b:
        out["diff_mV"] = [(x - y) * 1e3 for x, y in zip(a, b, strict=True)]
        out["max_abs_diff_mV"] = max(abs(v) for v in out["diff_mV"])
        out["status"] = "ok"
    else:
        out["status"] = "not_converged"
    return out


def wall_crosscheck_series(
    workdir: Path, h_nm_list: tuple[float, ...] = (2.0, 1.0, 0.7)
) -> dict[str, Any]:
    """`wall_crosscheck` at several h. No refinement study of the difference is implied."""
    runs = [wall_crosscheck(workdir, h) for h in h_nm_list]
    ok = all(r["status"] == "ok" for r in runs)
    return {
        "status": "ok" if ok else "not_converged",
        "statement": (
            "no disagreement larger than "
            f"{max((r.get('max_abs_diff_mV', math.nan) for r in runs), default=math.nan):.1f} mV "
            "observed at the probe points; trend not established; the meshes differ and there is "
            "no refinement study of the difference"
        ),
        "runs": runs,
    }


# ---------------------------------------------------------------------------------------------
# W0b: extruded MOS capacitor, 3D Kuhn (stock couplings) vs 2D DEVSIM. Criteria in
# WALL3D_PILOT.md ("W0b pre-registration"), committed before the first run.
# ---------------------------------------------------------------------------------------------

NEWTON_LOOSE = {"absolute_error": 1.0, "relative_error": 1e-10, "maximum_iterations": 80}
NEWTON_TIGHT = {"absolute_error": 1e-14, "relative_error": 1e-13, "maximum_iterations": 80}
_NEWTON: dict[str, Any] = {"cfg": NEWTON_LOOSE}  # solver settings used by the W0b sweeps
W0B = {
    "t_ox_nm": 2.0,
    "t_si_nm": 200.0,
    "lateral_nm": 12.0,
    "eps_r_ox": 3.9,
    "eps_r_si": 11.7,
    "na_cm3": 1.0e17,
    "ni_cm3": 1.0e10,
    "gate_offset_V": FIXTURE["phi_i_V"] - FIXTURE["phi_m_gate_V"],
    "vgs_V": (-0.5, 0.0, 0.5, 1.0, 1.5),
    "psi_tol_V": 2.0e-3,
    "q_tol_rel": 0.01,
    "refine_tol_V": 1.0e-3,
    "is_fixture": True,
    "classification": "assumed",
}


def _mos_models(dev: str, w0b: dict[str, Any]) -> float:
    """Boltzmann Poisson on regions `ox` and `si`, contacts `gate` and `body`, interface `int`.

    Returns the equilibrium body potential (V, from the intrinsic level, p-type).
    """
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

    vt = _vt(FIXTURE["temperature_K"])
    psi_body = -vt * math.asinh(w0b["na_cm3"] / (2.0 * w0b["ni_cm3"]))
    for param, val in (("V_t", vt), ("n_i", w0b["ni_cm3"]), ("q", Q_C)):
        d.set_parameter(device=dev, name=param, value=val)
    d.set_parameter(device=dev, region="si", name="NetDoping", value=-w0b["na_cm3"])
    for region, eps_r in (("ox", w0b["eps_r_ox"]), ("si", w0b["eps_r_si"])):
        d.set_parameter(device=dev, region=region, name="Permittivity", value=eps_r * EPS0_F_PER_CM)
        CreateSolution(dev, region, "Potential")
        ef = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
        CreateEdgeModel(dev, region, "ElectricField", ef)
        CreateEdgeModelDerivatives(dev, region, "ElectricField", ef, "Potential")
        CreateEdgeModel(dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField")
        CreateEdgeModelDerivatives(
            dev, region, "PotentialEdgeFlux", "Permittivity*ElectricField", "Potential"
        )
    CreateNodeModel(dev, "si", "Electrons", "n_i*exp(Potential/V_t)")
    CreateNodeModelDerivative(dev, "si", "Electrons", "n_i*exp(Potential/V_t)", "Potential")
    CreateNodeModel(dev, "si", "Holes", "n_i*exp(-Potential/V_t)")
    CreateNodeModelDerivative(dev, "si", "Holes", "n_i*exp(-Potential/V_t)", "Potential")
    rho = "-q*(Holes - Electrons + NetDoping)"
    CreateNodeModel(dev, "si", "PotentialNodeCharge", rho)
    CreateNodeModelDerivative(dev, "si", "PotentialNodeCharge", rho, "Potential")
    d.equation(
        device=dev, region="si", name="PotentialEquation", variable_name="Potential",
        node_model="PotentialNodeCharge", edge_model="PotentialEdgeFlux",
        variable_update="log_damp",
    )  # fmt: skip
    d.equation(
        device=dev, region="ox", name="PotentialEquation", variable_name="Potential",
        edge_model="PotentialEdgeFlux", variable_update="log_damp",
    )  # fmt: skip
    d.set_parameter(device=dev, name="gate_bc_value", value=0.0)
    d.set_parameter(device=dev, name="body_bc_value", value=psi_body)
    for c in ("gate", "body"):
        CreateContactNodeModel(dev, c, f"{c}_bc", f"Potential - {c}_bc_value")
        CreateContactNodeModel(dev, c, f"{c}_bc:Potential", "1")
        d.contact_equation(
            device=dev, contact=c, name="PotentialEquation", node_model=f"{c}_bc",
            edge_charge_model="PotentialEdgeFlux",
        )  # fmt: skip
    nm = CreateContinuousInterfaceModel(dev, "int", "Potential")
    d.interface_equation(
        device=dev, interface="int", name="PotentialEquation", interface_model=nm, type="continuous"
    )  # fmt: skip
    for region in ("ox", "si"):
        n = len(d.get_node_model_values(device=dev, region=region, name="x"))
        d.set_node_values(device=dev, region=region, name="Potential", values=[psi_body] * n)
    return psi_body


def _mos_sweep(dev: str, w0b: dict[str, Any], psi_body: float, lateral_area_cm: float) -> list:
    """Ramp the gate and return, per bias, psi_s - psi_body (V) and gate charge per area (C/m^2)."""
    import devsim as d

    out: list[dict[str, Any]] = []
    vg_prev = 0.0
    x_int = w0b["t_ox_nm"] * NM_TO_CM
    xs = d.get_node_model_values(device=dev, region="si", name="x")
    on_if = [i for i, x in enumerate(xs) if abs(x - x_int) < 1e-3 * NM_TO_CM]
    for vg in w0b["vgs_V"]:
        steps = max(1, math.ceil(abs(vg - vg_prev) / 0.1))
        try:
            for k in range(1, steps + 1):
                v = vg_prev + (vg - vg_prev) * k / steps
                d.set_parameter(device=dev, name="gate_bc_value", value=v + w0b["gate_offset_V"])
                d.solve(type="dc", **_NEWTON["cfg"])
        except d.error as exc:
            out.append({"vg_V": vg, "status": "not_converged", "message": str(exc)[:200]})
            break
        vg_prev = vg
        psi = d.get_node_model_values(device=dev, region="si", name="Potential")
        ps = [psi[i] - psi_body for i in on_if]
        q = d.get_contact_charge(device=dev, contact="gate", equation="PotentialEquation")
        out.append(
            {
                "vg_V": vg,
                "status": "converged",
                "psi_s_V": sum(ps) / len(ps),
                "psi_s_spread_V": max(ps) - min(ps),
                "q_gate_C_m2": q / lateral_area_cm * 1.0e4,  # C/cm^2 -> C/m^2
            }
        )
    return out


def mos_3d(workdir: Path, h_scale: float = 1.0) -> list[dict[str, Any]]:
    """3D extruded MOS capacitor on a non-uniform Kuhn mesh with stock couplings."""
    import devsim as d

    km = _kuhn()
    w = W0B
    tox, tsi, lat = w["t_ox_nm"], w["t_si_nm"], w["lateral_nm"]
    xs = km.merge_lines(
        km.uniform_lines(0.0, tox, 0.25 * h_scale),
        km.geometric_lines(tox, tox + tsi, 0.1 * h_scale, 1.15, fine_at="a"),
    )
    ys = km.uniform_lines(0.0, lat, 4.0 * h_scale)
    zs = km.geometric_lines(0.0, lat, 1.5 * h_scale, 1.3, fine_at="a")

    def material(cx: float, cy: float, cz: float) -> str | None:
        return "ox" if cx < tox else "si"

    def contact(mat: str, axis: int, side: int, coord: float) -> str | None:
        if axis != 0:
            return None
        return "gate" if side < 0 else "body"

    workdir.mkdir(parents=True, exist_ok=True)
    msh = workdir / "mos3d.msh"
    stats = km.write_kuhn_mesh(msh, xs, ys, zs, material, contact)
    mesh, dev = "mos3d_mesh", "mos3d_dev"
    try:
        d.create_gmsh_mesh(file=str(msh), mesh=mesh)
        d.add_gmsh_region(mesh=mesh, gmsh_name="ox", region="ox", material="Oxide")
        d.add_gmsh_region(mesh=mesh, gmsh_name="si", region="si", material="Silicon")
        d.add_gmsh_contact(mesh=mesh, gmsh_name="gate", region="ox", name="gate", material="metal")
        d.add_gmsh_contact(mesh=mesh, gmsh_name="body", region="si", name="body", material="metal")
        d.add_gmsh_interface(
            mesh=mesh, gmsh_name="if_ox_si", region0="ox", region1="si", name="int"
        )
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        report = [coupling_report(dev, r) for r in ("ox", "si")]
        psi_body = _mos_models(dev, w)
        rows = _mos_sweep(dev, w, psi_body, (lat * NM_TO_CM) ** 2)
        for r in rows:
            r.update(nodes=stats["nodes"], h_scale=h_scale, coupling_report=report)
        return rows
    finally:
        if dev in d.get_device_list():
            d.delete_device(device=dev)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def mos_2d() -> list[dict[str, Any]]:
    """The same stack in 2D DEVSIM (internal mesher, independent grid, 1 nm air margin)."""
    import devsim as d

    w = W0B
    nm = NM_TO_CM
    tox, tsi, lat = w["t_ox_nm"] * nm, w["t_si_nm"] * nm, w["lateral_nm"] * nm
    air = 1.0 * nm
    mesh, dev = "mos2d_mesh", "mos2d_dev"
    try:
        d.create_2d_mesh(mesh=mesh)
        for pos, ps in (
            (-air, 1.0), (0.0, 0.25), (tox, 0.1), (tox + 30 * nm, 0.5), (tox + 100 * nm, 3.0),
            (tox + tsi, 20.0), (tox + tsi + air, 1.0),
        ):  # fmt: skip
            d.add_2d_mesh_line(mesh=mesh, dir="x", pos=pos, ps=ps * nm, ns=ps * nm)
        for pos, ps in ((-air, 1.0), (0.0, 3.0), (lat, 3.0), (lat + air, 1.0)):
            d.add_2d_mesh_line(mesh=mesh, dir="y", pos=pos, ps=ps * nm, ns=ps * nm)
        d.add_2d_region(mesh=mesh, material="Air", region="air")
        d.add_2d_region(mesh=mesh, material="Oxide", region="ox", xl=0.0, xh=tox, yl=0.0, yh=lat)
        d.add_2d_region(
            mesh=mesh, material="Silicon", region="si", xl=tox, xh=tox + tsi, yl=0.0, yh=lat
        )
        d.add_2d_contact(
            mesh=mesh, name="gate", material="metal", region="ox", xl=0.0, xh=0.0, yl=0.0, yh=lat
        )
        d.add_2d_contact(
            mesh=mesh, name="body", material="metal", region="si",
            xl=tox + tsi, xh=tox + tsi, yl=0.0, yh=lat,
        )  # fmt: skip
        d.add_2d_interface(
            mesh=mesh, name="int", region0="ox", region1="si", xl=tox, xh=tox, yl=0.0, yh=lat
        )
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        psi_body = _mos_models(dev, w)
        rows = _mos_sweep(dev, w, psi_body, lat)  # per unit depth (cm): C/cm per cm width
        n = len(d.get_node_model_values(device=dev, region="si", name="x"))
        for r in rows:
            r.update(nodes=n)
        return rows
    finally:
        if dev in d.get_device_list():
            d.delete_device(device=dev)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def w0b_run(workdir: Path, tight: bool = False) -> dict[str, Any]:
    """Run W0b against its pre-registered criteria. Never raises; gaps are statuses.

    `tight=True` re-runs with Newton tolerances 1e-14 absolute / 1e-13 relative (a check that the
    loose absolute gate `absolute_error = 1.0` does not hide an unconverged solution).
    """
    _NEWTON["cfg"] = NEWTON_TIGHT if tight else NEWTON_LOOSE
    backends = backend_status()
    if not backends["devsim"]["available"]:
        return {"status": "unavailable", "backends": backends}
    w = W0B
    r3 = mos_3d(workdir)
    r3f = mos_3d(workdir, h_scale=1.0 / 1.5)
    r2 = mos_2d()
    q_ref = max((abs(r["q_gate_C_m2"]) for r in r2 if r["status"] == "converged"), default=0.0)
    table: list[dict[str, Any]] = []
    for vg in w["vgs_V"]:
        row: dict[str, Any] = {"vg_V": vg}
        a = next((r for r in r3 if r["vg_V"] == vg), None)
        f = next((r for r in r3f if r["vg_V"] == vg), None)
        b = next((r for r in r2 if r["vg_V"] == vg), None)
        ok = all(x is not None and x["status"] == "converged" for x in (a, f, b))
        if not ok:
            row.update(status="not_converged", passed=False)
        else:
            assert a and b and f
            row.update(
                status="converged",
                psi_s_3d_V=a["psi_s_V"],
                psi_s_2d_V=b["psi_s_V"],
                dpsi_mV=(a["psi_s_V"] - b["psi_s_V"]) * 1e3,
                dq_rel_of_max=(a["q_gate_C_m2"] - b["q_gate_C_m2"]) / q_ref,
                q_3d_C_m2=a["q_gate_C_m2"],
                q_2d_C_m2=b["q_gate_C_m2"],
                refine_dpsi_mV=(f["psi_s_V"] - a["psi_s_V"]) * 1e3,
                lateral_spread_3d_V=a["psi_s_spread_V"],
            )
            row["passed"] = (
                abs(row["dpsi_mV"]) * 1e-3 <= w["psi_tol_V"]
                and abs(row["dq_rel_of_max"]) <= w["q_tol_rel"]
                and abs(row["refine_dpsi_mV"]) * 1e-3 <= w["refine_tol_V"]
            )
        table.append(row)
    cox = w["eps_r_ox"] * 8.854187817e-12 / (w["t_ox_nm"] * 1e-9)  # F/m^2
    k_dep = math.sqrt(2.0 * w["eps_r_si"] * 8.854187817e-12 * Q_C * w["na_cm3"] * 1e6) / cox
    psi_b = -_vt(FIXTURE["temperature_K"]) * math.asinh(w["na_cm3"] / (2.0 * w["ni_cm3"]))
    vgb = 0.0 + w["gate_offset_V"] - psi_b  # gate minus body potential at Vg = 0
    x = (-k_dep + math.sqrt(k_dep**2 + 4.0 * vgb)) / 2.0  # psi_s + k sqrt(psi_s) = Vgb
    dep = {
        "vg_V": 0.0,
        "psi_s_depletion_V": x * x,
        "note": (
            "informational, not a criterion: depletion approximation (no mobile charge, no kT "
            "term) psi_s + sqrt(2 eps_si q N_A psi_s)/C_ox = Vg + offset - psi_body; an "
            "independent closed form that does not share the numerical Poisson path"
        ),
    }
    return {
        "status": "MET" if all(r["passed"] for r in table) else "NOT MET",
        "newton": dict(_NEWTON["cfg"]),
        "analytic_depletion": dep,
        "criteria": {k: v for k, v in w.items()},
        "nodes": {
            "3d": r3[0].get("nodes") if r3 else None,
            "3d_fine": r3f[0].get("nodes") if r3f else None,
            "2d_si": r2[0].get("nodes") if r2 else None,
        },
        "coupling_report_3d": r3[0].get("coupling_report") if r3 else None,
        "rows": table,
    }


def run_probe(h_nm: float, workdir: Path, geo: WallGeometry | None = None) -> dict[str, Any]:
    """Run the plate benchmark, then mesh (Kuhn) and solve the wall geometry. Never raises."""
    geo = geo or WallGeometry()
    report: dict[str, Any] = {
        "label": "feasibility probe, not a G3 result; no dVth computed",
        "fidelity": "F0 numerics (classical Boltzmann Poisson, equilibrium, fixture parameters)",
        "geometry_nm": asdict(geo),
        "geometry_classification": WALL_CLASSIFICATION,
        "fixture": FIXTURE,
        "backends": backend_status(),
    }
    if not report["backends"]["devsim"]["available"]:
        report["status"] = "unavailable"
        return report
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        report["plate_check"] = plate_check(workdir)
        msh = workdir / "wall3d.msh"
        stats = build_wall_mesh_kuhn(geo, h_nm, msh)
        report["mesh"] = stats
        report["solve"] = solve_wall_poisson(msh, geo, stats, "devsim")
        report["status"] = report["solve"]["status"]
    except Exception as exc:  # report a status, never a number
        report["status"] = "error"
        report["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    report["peak_rss_mb"] = peak_rss_mb()
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--h-nm", type=float, default=2.0, help="target cell size in nm")
    ap.add_argument("--h-list", type=float, nargs="+", default=None, help="h values (nm)")
    ap.add_argument("--workdir", type=Path, default=Path("wall3d_work"))
    ap.add_argument("--json", type=Path, default=None)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--w0", action="store_true", help="run only the W0 refinement table")
    mode.add_argument("--w0b", action="store_true", help="run only the W0b MOS benchmark")
    mode.add_argument("--w0b-tight", action="store_true", help="W0b with tight Newton tolerances")
    mode.add_argument("--crosscheck", action="store_true", help="wall: Kuhn vs Gmsh+P1-FEM")
    mode.add_argument(
        "--cost", action="store_true", help="Kuhn wall cost table (one process per h)"
    )
    args = ap.parse_args(argv)
    geo = WallGeometry()
    cfg: dict[str, Any] = {"geometry_nm": asdict(geo), "fixture": FIXTURE, "plate_tol": PLATE_TOL}
    if args.w0:
        rep: dict[str, Any] = w0_refinement(args.workdir)
        ok = {"pass", "unavailable"}
        cfg["mode"] = "w0"
    elif args.w0b or args.w0b_tight:
        rep = w0b_run(args.workdir, tight=args.w0b_tight)
        ok = {"MET", "unavailable"}
        cfg = {
            "mode": "w0b_tight" if args.w0b_tight else "w0b",
            "w0b": W0B,
            "newton": _NEWTON["cfg"],
        }
    elif args.crosscheck:
        hs = tuple(args.h_list or (2.0, 1.0, 0.7))
        rep = wall_crosscheck_series(args.workdir, hs)
        ok = {"ok"}
        cfg.update(mode="crosscheck", h_nm_list=hs, probe_points_nm=wall_probe_points_nm(geo))
    elif args.cost:
        hs = tuple(args.h_list or (2.0, 1.0, 0.7, 0.5))
        runs = []
        for h in hs:
            tmp = args.workdir / f"cost_{h}.json"
            args.workdir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [sys.executable, str(Path(__file__)), "--h-nm", str(h), "--json", str(tmp),
                 "--workdir", str(args.workdir / f"cost_{h}")],
                capture_output=True, check=False,
            )  # fmt: skip
            run = json.loads(tmp.read_text(encoding="utf-8"))
            runs.append(
                {
                    "h_nm": h,
                    "status": run.get("status"),
                    "nodes": run.get("mesh", {}).get("nodes"),
                    "tets": run.get("mesh", {}).get("tets"),
                    "mesh_seconds": run.get("mesh", {}).get("mesh_seconds"),
                    "import_seconds": run.get("solve", {}).get("import_seconds"),
                    "solve_seconds": run.get("solve", {}).get("solve_seconds"),
                    "peak_rss_mb": run.get("peak_rss_mb"),
                }
            )
        rep = {
            "label": "cost of the Kuhn + stock-coupling equilibrium Poisson solve; no dVth",
            "status": "converged" if all(r["status"] == "converged" for r in runs) else "error",
            "runs": runs,
        }
        ok = {"converged"}
        cfg.update(mode="cost", h_nm_list=hs)
    else:
        rep = run_probe(args.h_nm, args.workdir)
        ok = {"converged", "unavailable"}
        cfg.update(mode="probe", h_nm=args.h_nm)
    rep["provenance"] = provenance(cfg)
    text = json.dumps(rep, indent=2, default=str)
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    print(text)
    return 0 if rep["status"] in ok else 1


if __name__ == "__main__":
    sys.exit(main())
