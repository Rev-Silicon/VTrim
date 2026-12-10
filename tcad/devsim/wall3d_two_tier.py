"""3D wall pilot, stage 2: two-tier (n over p) Kuhn geometry and Tier P cross-coupling machinery.

Fidelity: F0 numerics, frozen-QF proxy, NOT transport. Every value is a fixture or `assumed`
(`is_fixture: true`). This module builds geometry and observables only. It computes no V2 or V1-C
verdict: those need a pre-registered config extension that the lead freezes separately (see
WALL3D_PILOT.md, sections on V2 and V1-C). The smoke run it offers shows the machinery works; it is
not a pilot result.

Geometry (nm inside the mesh builder; the dimensions are read from `configs/devices/{V1,V2}.yaml`
in SI and converted at that boundary; DEVSIM itself works in cm)
    x: gate oxide (left), channel width w, trim separation (SiO2), HZO film; trim electrode on the
       outer +x face of the film (ideal conductor, not meshed)
    y: stack, bottom to top (the p tier is lower, the n tier upper, as the F1 cross-section
       `cross_section_regions(..., upper_tier="n")`):
       [gate metal, not meshed] gate_ox_p | silicon_p | gate_ox_p [gate metal] fill_p | fill_n
       [gate metal] gate_ox_n | silicon_n | gate_ox_n [gate metal]
       Over the gate columns (x from -envelope to the channel width) the meshed fill spans exactly
       the config `isolation_thickness` (10 nm), between two gate-metal slabs (metal_thickness
       each, ideal conductors, not meshed), so the sheet centre-to-centre distance reproduces
       `inter_tier_spacing` (checked, see `TwoTierGeometry.checks`). Over the wall columns (x from
       the channel width to the trim electrode) there is no metal slab and the fill is continuous
       from the top of the p film to the bottom of the n film (about 20.67 nm).
    z: source extension, gate (length L_g, also the z extent of oxide, wall, film and fill),
       drain extension. As in the single-tier pilot, free faces are zero-flux and the source and
       drain extensions are bare (no padding dielectric).
    Regions: silicon_{n,p}, gate_ox_{n,p}, wall_sep_{n,p}, hzo_{n,p}, fill_p, fill_n. The
    isolation fill is one physical dielectric; it is split at its mid-plane into two regions
    (joined by a continuous interface) only so each half has an unambiguous gate contact.
    Contacts: gate_{n,p} (on the oxide), gatefill_{n,p} (on the fill faces that touch that
    tier's gate metal), source_{n,p}, drain_{n,p}, trim_hzo_{n,p} (outer HZO face), and for V2
    trim_fill_{n,p} (outer face of the fill between the films, the shared electrode bridge).
    Bias groups: one gate parameter per tier (`gate_mode="common"` ties them, as F1 A-052), trim
    parameters `trim_n`, `trim_p` (V1, segmented) or `trim_shared` (V2, one electrode).

Tier P (same definition as `wall3d_pilot_config.json`): Poisson with Boltzmann carriers and frozen
quasi-Fermi levels phi_n = phi_p = 0, source and drain ohmic at equilibrium. The n tier has n+
S/D and a p body; the p tier is the mirror (p+ S/D, n body). Gate work function 4.6 V on both
tiers and trim 4.15 V (V1/V2 config) are `assumed`.

Polarization: route P bound charge +dP (C/m^2, positive P along n_tc, toward the channel) on the
channel-side face of each HZO film, lumped on face nodes by dual area, independently per tier
(`dp_n`, `dp_p`). V2 (shared electrode, same P) is the case dp_n = dp_p.

Observables (both exposed, per tier t, evaluated on the silicon nodes of the plane z = L_g/2 with
dual-area weights w_i, A = sum w_i)
    psi_eff   = s Ut ln( (1/A) sum w_i exp(s psi_i / Ut) ),  s = +1 (n tier), -1 (p tier: a
                smooth minimum, the hole barrier). The s = -1 branch is an extension of the
                pilot's n-device definition and is not pre-registered.
    psi_area  = (1/A) sum w_i psi_i, the area mean. For piecewise-bilinear psi this equals the F1
                `channel_potential` (`electrostatics.coupling.channel_potential`: area-weighted
                mean of cell-corner averages) evaluated on the same cross-section.
    dVth(t)   = Vg* - Vg_read, Vg* the gate bias of the tier's gate that restores the unperturbed
                observable (secant, 15 iterations, 1e-6 V). Vth is signed; a positive-P bound
                charge on a n tier gives a negative dVth.
Cross-coupling: dVth of tier t caused by charge on the other tier's film only (dp_other != 0,
dp_t = 0). Superposition residual (V2 check machinery): shared response minus the sum of the two
single-tier responses. Nonconvergence and solve failures are statuses, never zero.

Units: nm and uC/cm^2 at the boundary; DEVSIM cm, V, C/cm^2 inside.
Assumed items (each also listed in `ASSUMED_ITEMS` and written to every JSON; docs/ASSUMPTIONS.md
A-063): gate work function (pilot config, not the device yaml), p-tier mirror doping, the V2 shared
electrode bridge (an interpretation of "shared control"), the s = -1 psi_eff, the fill extent and
mid-plane split, S/D length, z extents equal to L_g, and the gate dielectric (eps 25 over the full
2.337 nm gives EOT = 0.365 nm, against the config's 0.66 nm; inherited from the pilot and the F1
cross-section).

Run (WSL), from the repo root:
    python tcad/devsim/wall3d_two_tier.py --mesh-report docs/software/wall3d_two_tier_mesh.json
    python tcad/devsim/wall3d_two_tier.py --smoke --json docs/software/wall3d_two_tier_smoke.json
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import math
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
NM = 1.0e-7  # nm -> cm
TIERS = ("n", "p")
VARIANTS = ("V1", "V2")
LABEL = "F0 numerics, frozen-QF proxy, not transport; stage 2 machinery, no verdicts"
GRID_TOL_NM = 1e-6
CONVERGENCE_TOL_V = 1e-9  # a state is 'converged' if one more Newton solve moves psi by less
SURF_TOL_NM = 1e-3


def _sibling(name: str, key: str) -> Any:
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _probe() -> Any:
    return _sibling("wall3d_probe", "wall3d_probe_two_tier")


def _pilot() -> Any:
    return _sibling("wall3d_pilot", "wall3d_pilot_two_tier")


def _kuhn() -> Any:
    return _sibling("kuhn_mesh", "kuhn_mesh_two_tier")


ASSUMED_ITEMS: list[dict[str, str]] = [
    {
        "item": "gate work function 4.6 V (both tiers)",
        "classification": "assumed",
        "reason": "from wall3d_pilot_config.json (z-y fixture), not the device yaml; "
        "the same 4.6 V is used for the p tier",
    },
    {
        "item": "trim work function",
        "classification": "assumed (config value)",
        "reason": "read from <device>.trim_electrode_work_function (4.15 V in V1, V2); "
        "checked equal to the pilot value",
    },
    {
        "item": "p-tier mirror doping",
        "classification": "assumed",
        "reason": "p+ S/D and n body with the same magnitudes as the n tier (1e26 and 1e21 m^-3), "
        "ni 1e16 m^-3; no config entry",
    },
    {
        "item": "V2 shared-electrode bridge (trim_fill_* contacts)",
        "classification": "assumed",
        "reason": "interpretation: V2.yaml says only shared control; here one ideal "
        "electrode spans both films and the fill between them, one potential",
    },
    {
        "item": "psi_eff with s = -1 for the p tier",
        "classification": "assumed",
        "reason": "extension of the pilot's n-device definition; not pre-registered",
    },
    {
        "item": "isolation fill extent and mid-plane split",
        "classification": "assumed",
        "reason": "fill spans isolation_thickness only over the gate columns; over the "
        "wall columns it is continuous (about 20.67 nm); split in two regions at "
        "the mid-plane for contact labelling only; SiO2 eps 3.9",
    },
    {
        "item": "gate-metal thickness 3 nm",
        "classification": "derived (H-10 proposal, no registry evidence)",
        "reason": "(inter_tier_spacing - t - isolation)/2 - ox; equals the F1 assumed "
        "3 nm; ideal conductors, not meshed",
    },
    {
        "item": "gate dielectric eps 25 over the full 2.337 nm",
        "classification": "assumed (inherited from the pilot and F1)",
        "reason": "EOT = 2.337 * 3.9 / 25 = 0.365 nm, against the "
        "config logic_dielectric_eot 0.66 nm (0.35 nm SiO2 interlayer plus HfO2)",
    },
    {
        "item": "source/drain length 20 nm",
        "classification": "assumed",
        "reason": "no config entry; same fixture as the single-tier pilot",
    },
    {
        "item": "z extents of oxide, wall, film and fill equal to L_g",
        "classification": "assumed",
        "reason": "extra assumption inherited from the pilot; S/D extensions are bare, free faces "
        "zero-flux",
    },
    {
        "item": "gate mode",
        "classification": "assumed",
        "reason": "common gate (F1 A-052) by "
        "default; with a common gate the cross-tier dVth includes the other tier's response to the "
        "moved gate",
    },
]

NOTES = {
    "identity_note": "the dP = 0 identity (dVth = 0) is largely tautological: the root finder "
    "starts at the target, so identity_pass is not independent evidence; the path-independence "
    "test (tests/unit/test_wall3d_two_tier.py) is the real check",
    "common_gate_note": "with gate_mode = common the cross-tier dVth (tier t from the other "
    "tier's charge) is the Vg shift of the shared gate and includes the other tier's response "
    "to that moved gate",
    "mesh_checks_note": "mesh volume and contact-area checks share the layout logic with "
    "region_boxes; they verify the Kuhn split and writer against that layout, not the layout "
    "against the config",
    "area_mean_note": "psi_area uses trapezoid weights on the mid-gate plane; equals F1 "
    "channel_potential for the same node values (tested on a toy grid)",
}

TIMING_CAVEAT = (
    "single-run WSL2 numbers measured at host load average about 19 from other jobs: not "
    "benchmarks, upper bounds only. rss_estimate_MB is extrapolated from four single-tier probe "
    "points (power-law fit); peak_rss_MB is the process peak (includes the interpreter and "
    "mesh/parse overhead)."
)


# --------------------------------------------------------------------------- geometry from configs
@dataclass(frozen=True)
class TwoTierGeometry:
    """Two-tier dimensions in nm (converted from the SI config values at `from_config`).

    `classification` maps each field to its provenance (config classification or the reason an
    entry is assumed). `checks` records the config consistency checks.
    """

    device_id: str = "V1"
    width_nm: float = 16.0
    thickness_nm: float = 5.0
    gate_len_nm: float = 16.0
    sd_len_nm: float = 20.0
    gate_ox_nm: float = 2.337179487179487
    wall_sep_nm: float = 2.0
    hzo_nm: float = 10.0
    isolation_nm: float = 10.0
    metal_nm: float = 3.0
    trim_wf_V: float = 4.15
    classification: dict[str, str] = field(default_factory=dict)
    checks: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_config(cls, device_id: str = "V1", repo: Path = REPO) -> TwoTierGeometry:
        import yaml

        raw = yaml.safe_load(
            (repo / "configs" / "devices" / f"{device_id}.yaml").read_text("utf-8")
        )
        pre = device_id.lower() + "."
        par = {p["parameter_id"].removeprefix(pre): p for p in raw["parameters"]}

        def nm(key: str) -> float:
            return float(par[key]["value"]) * 1e9

        cls_map = {
            "width_nm": f"{par['channel_width']['classification']} ({pre}channel_width)",
            "thickness_nm": f"{par['channel_thickness']['classification']} "
            f"({pre}channel_thickness)",
            "gate_len_nm": f"{par['channel_length']['classification']} ({pre}channel_length; "
            "oxide, wall, film and fill z-extent = gate length: extra assumption)",
            "gate_ox_nm": f"{par['logic_dielectric_physical_thickness']['classification']} "
            f"({pre}logic_dielectric_physical_thickness)",
            "wall_sep_nm": f"{par['trim_logic_separation_dielectric']['classification']} "
            f"({pre}trim_logic_separation_dielectric)",
            "hzo_nm": f"{par['hzo_thickness']['classification']} ({pre}hzo_thickness)",
            "isolation_nm": f"{par['isolation_thickness']['classification']} "
            f"({pre}isolation_thickness; config defines it as the gate-envelope gap)",
            "sd_len_nm": "assumed (no config entry; same 20 nm fixture as the single-tier pilot, "
            "short to bound the mesh)",
        }
        width, thick = nm("channel_width"), nm("channel_thickness")
        ox, iso = nm("logic_dielectric_physical_thickness"), nm("isolation_thickness")
        spacing = nm("inter_tier_spacing")
        # center-to-center = t + 2 (ox + metal) + isolation  =>  metal = (...)/2 - ox
        metal = (spacing - thick - iso) / 2.0 - ox
        checks = {
            "inter_tier_spacing_nm": spacing,
            "metal_nm_derived_from_spacing": metal,
            "metal_nm_F1_assumed": 3.0,
            "metal_matches_F1_assumption": abs(metal - 3.0) < 1e-6,
            "sheet_pitch_nm": nm("sheet_pitch"),
            "sheet_pitch_note": "one sheet per tier: pitch is unused; consistency check only "
            "(config rule: pitch >= t_sheet + 2 t_ox + min metal fill)",
            "sheet_pitch_ge_t_plus_2ox": nm("sheet_pitch") >= thick + 2 * ox,
            "sheet_count": par["sheet_count"]["value"],
        }
        trim_wf = float(par["trim_electrode_work_function"]["value"])
        pilot_wf = _pilot().load_config()[0]["doping_and_workfunctions"]["phi_m_trim_V"]["V1"]
        if abs(trim_wf - pilot_wf) > 1e-12:
            raise ValueError(f"{device_id} trim work function {trim_wf} != pilot {pilot_wf}")
        checks["trim_wf_V"] = trim_wf
        checks["trim_wf_equals_pilot_value"] = True
        cls_map["trim_wf_V"] = (
            f"{par['trim_electrode_work_function']['classification']} "
            f"({pre}trim_electrode_work_function; equals the pilot value)"
        )
        for it in ASSUMED_ITEMS:
            cls_map["assumed: " + it["item"]] = f"{it['classification']}: {it['reason']}"
        cls_map["metal_nm"] = (
            f"derived from {pre}inter_tier_spacing (derived, H-10 proposal, no registry "
            f"evidence): (spacing - t - isolation)/2 - ox = {metal:.6g} nm; equals the F1 assumed "
            "3 nm metal thickness"
        )
        return cls(
            device_id=device_id,
            width_nm=width,
            thickness_nm=thick,
            gate_len_nm=nm("channel_length"),
            sd_len_nm=20.0,
            gate_ox_nm=ox,
            wall_sep_nm=nm("trim_logic_separation_dielectric"),
            hzo_nm=nm("hzo_thickness"),
            isolation_nm=iso,
            metal_nm=metal,
            trim_wf_V=trim_wf,
            classification=cls_map,
            checks=checks,
        )

    # derived coordinates (nm) ------------------------------------------------------------
    @property
    def envelope_nm(self) -> float:
        return self.gate_ox_nm + self.metal_nm

    @property
    def x_trim_nm(self) -> float:
        return self.width_nm + self.wall_sep_nm + self.hzo_nm

    def y_levels(self) -> dict[str, float]:
        """Named y coordinates of the stack (nm), bottom (p gate-oxide outer face) at 0."""
        ox, t, m, iso = self.gate_ox_nm, self.thickness_nm, self.metal_nm, self.isolation_nm
        y: dict[str, float] = {"p_ox_bot": 0.0}
        y["p_si_bot"] = ox
        y["p_si_top"] = ox + t
        y["p_ox_top"] = 2 * ox + t
        y["fill_bot"] = y["p_ox_top"] + m
        y["fill_mid"] = y["fill_bot"] + iso / 2.0
        y["fill_top"] = y["fill_bot"] + iso
        y["n_ox_bot"] = y["fill_top"] + m
        y["n_si_bot"] = y["n_ox_bot"] + ox
        y["n_si_top"] = y["n_si_bot"] + t
        y["n_ox_top"] = y["n_si_top"] + ox
        return y

    def centre_to_centre_nm(self) -> float:
        y = self.y_levels()
        return 0.5 * (y["n_si_bot"] + y["n_si_top"]) - 0.5 * (y["p_si_bot"] + y["p_si_top"])


def region_boxes(geo: TwoTierGeometry) -> dict[str, list[tuple[float, ...]]]:
    """Region name -> disjoint boxes (x0, y0, z0, dx, dy, dz) in nm."""
    w, t, lg, lsd = geo.width_nm, geo.thickness_nm, geo.gate_len_nm, geo.sd_len_nm
    ox, sep, fe, env = geo.gate_ox_nm, geo.wall_sep_nm, geo.hzo_nm, geo.envelope_nm
    xt = geo.x_trim_nm
    y = geo.y_levels()
    boxes: dict[str, list[tuple[float, ...]]] = {}
    for tier in TIERS:
        y0 = y[f"{tier}_si_bot"]
        boxes[f"silicon_{tier}"] = [(0.0, y0, -lsd, w, t, lg + 2 * lsd)]
        boxes[f"gate_ox_{tier}"] = [
            (-ox, y0 - ox, 0.0, ox, t + 2 * ox, lg),
            (0.0, y0 - ox, 0.0, w, ox, lg),
            (0.0, y0 + t, 0.0, w, ox, lg),
        ]
        boxes[f"wall_sep_{tier}"] = [(w, y0, 0.0, sep, t, lg)]
        boxes[f"hzo_{tier}"] = [(w + sep, y0, 0.0, fe, t, lg)]
    # fill: lower half (fill_p) spans from the p wall top to the mid-plane over the wall columns,
    # and from the lower gate-metal slab top to the mid-plane over the gate columns; mirror above.
    boxes["fill_p"] = [
        (w, y["p_si_top"], 0.0, xt - w, y["fill_mid"] - y["p_si_top"], lg),
        (-env, y["fill_bot"], 0.0, w + env, y["fill_mid"] - y["fill_bot"], lg),
    ]
    boxes["fill_n"] = [
        (w, y["fill_mid"], 0.0, xt - w, y["n_si_bot"] - y["fill_mid"], lg),
        (-env, y["fill_mid"], 0.0, w + env, y["fill_top"] - y["fill_mid"], lg),
    ]
    return boxes


def analytic_volume_nm3(boxes: dict[str, list[tuple[float, ...]]]) -> dict[str, float]:
    return {r: sum(b[3] * b[4] * b[5] for b in bs) for r, bs in boxes.items()}


def grid_lines(geo: TwoTierGeometry, h_nm: float, mid_plane: bool = True) -> tuple[Any, Any, Any]:
    """Tensor grid with planes on every material interface (x, y, z), nm."""
    km = _kuhn()
    w, lg, lsd = geo.width_nm, geo.gate_len_nm, geo.sd_len_nm
    ox, sep, env = geo.gate_ox_nm, geo.wall_sep_nm, geo.envelope_nm
    xt = geo.x_trim_nm
    u = km.uniform_lines
    xs = km.merge_lines(
        u(-env, -ox, h_nm),
        u(-ox, 0.0, h_nm),
        u(0.0, w, h_nm),
        u(w, w + sep, h_nm),
        u(w + sep, xt, h_nm),
    )
    y = geo.y_levels()
    seq = [
        "p_ox_bot",
        "p_si_bot",
        "p_si_top",
        "p_ox_top",
        "fill_bot",
        "fill_mid",
        "fill_top",
        "n_ox_bot",
        "n_si_bot",
        "n_si_top",
        "n_ox_top",
    ]
    ys = km.merge_lines(*[u(y[a], y[b], h_nm) for a, b in zip(seq[:-1], seq[1:], strict=True)])
    n_gate = max(1, math.ceil(lg / h_nm - 1e-9))
    if mid_plane and n_gate % 2:
        n_gate += 1
    zs = km.merge_lines(
        km.geometric_lines(-lsd, 0.0, h_nm, 1.0, fine_at="b"),
        u(0.0, lg, lg / n_gate),
        km.geometric_lines(lg, lg + lsd, h_nm, 1.0, fine_at="a"),
    )
    return xs, ys, zs


def build_two_tier_mesh(
    geo: TwoTierGeometry,
    h_nm: float,
    out_file: Path,
    variant: str = "V1",
    mid_plane: bool = True,
) -> dict[str, Any]:
    """Write the two-tier Kuhn mesh (numpy only, no Gmsh or DEVSIM). Returns mesh statistics."""
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}, got {variant!r}")
    km = _kuhn()
    xs, ys, zs = grid_lines(geo, h_nm, mid_plane)
    boxes = region_boxes(geo)
    lg, lsd, ox, w = geo.gate_len_nm, geo.sd_len_nm, geo.gate_ox_nm, geo.width_nm
    xt = geo.x_trim_nm
    y = geo.y_levels()

    def inside(c: tuple[float, float, float], b: tuple[float, ...]) -> bool:
        return all(b[i] < c[i] < b[i] + b[i + 3] for i in range(3))

    def material(cx: float, cy: float, cz: float) -> str | None:
        for name, items in boxes.items():
            if any(inside((cx, cy, cz), b) for b in items):
                return name
        return None

    def near(a: float, b: float) -> bool:
        return abs(a - b) < SURF_TOL_NM

    def contact(mat: str, axis: int, side: int, coord: float) -> str | None:
        base, tier = mat.rsplit("_", 1)
        if base == "silicon" and axis == 2:
            if side < 0 and near(coord, -lsd):
                return f"source_{tier}"
            if side > 0 and near(coord, lg + lsd):
                return f"drain_{tier}"
        elif base == "gate_ox":
            y_lo, y_hi = y[f"{tier}_ox_bot"], y[f"{tier}_ox_top"]
            if axis == 0 and side < 0 and near(coord, -ox):
                return f"gate_{tier}"
            if axis == 1 and (near(coord, y_lo) or near(coord, y_hi)):
                return f"gate_{tier}"
        elif base == "hzo":
            if axis == 0 and side > 0 and near(coord, xt):
                return f"trim_hzo_{tier}"
        elif base == "fill":
            if axis == 1 and (
                (tier == "p" and side < 0 and near(coord, y["fill_bot"]))
                or (tier == "n" and side > 0 and near(coord, y["fill_top"]))
            ):
                return f"gatefill_{tier}"
            if axis == 0 and side < 0 and near(coord, w):
                return f"gatefill_{tier}"  # face against the gate-metal slab beside the wall
            if variant == "V2" and axis == 0 and side > 0 and near(coord, xt):
                return f"trim_fill_{tier}"
        return None

    t0 = time.perf_counter()
    stats = km.write_kuhn_mesh(out_file, xs, ys, zs, material, contact)
    stats.update(
        h_nm=h_nm,
        variant=variant,
        mesh="kuhn",
        mesh_seconds=time.perf_counter() - t0,
        grid_planes={"x": len(xs), "y": len(ys), "z": len(zs)},
    )
    return stats


# --------------------------------------------------------------------------- mesh checks (numpy)
def parse_msh(path: Path) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    """Read the gmsh 2.2 file: (node xyz in nm, {region: tets (n,4)}, {surface group: tris})."""
    import numpy as np

    lines = path.read_text(encoding="ascii").splitlines()
    i = lines.index("$PhysicalNames")
    n_names = int(lines[i + 1])
    names: dict[int, tuple[int, str]] = {}
    for ln in lines[i + 2 : i + 2 + n_names]:
        dim, tag, nm = ln.split(maxsplit=2)
        names[int(tag)] = (int(dim), nm.strip('"'))
    j = lines.index("$Nodes")
    n = int(lines[j + 1])
    xyz = np.array([[float(v) for v in ln.split()[1:]] for ln in lines[j + 2 : j + 2 + n]]) / NM
    k = lines.index("$Elements")
    tets: dict[str, list[list[int]]] = {}
    tris: dict[str, list[list[int]]] = {}
    for ln in lines[k + 2 : lines.index("$EndElements")]:
        f = ln.split()
        etype, tag = int(f[1]), int(f[3])
        nm = names[tag][1]
        if etype == 4:
            tets.setdefault(nm, []).append([int(v) - 1 for v in f[-4:]])
        elif etype == 2:
            tris.setdefault(nm, []).append([int(v) - 1 for v in f[-3:]])
    return (
        xyz,
        {r: np.array(v) for r, v in tets.items()},
        {r: np.array(v) for r, v in tris.items()},
    )


def expected_contact_area_nm2(geo: TwoTierGeometry, variant: str) -> dict[str, float]:
    """Analytic exterior contact areas (nm^2) of the layout above."""
    w, t, lg = geo.width_nm, geo.thickness_nm, geo.gate_len_nm
    ox, env, m = geo.gate_ox_nm, geo.envelope_nm, geo.metal_nm
    y = geo.y_levels()
    out: dict[str, float] = {}
    for tier in TIERS:
        out[f"gate_{tier}"] = ((t + 2 * ox) + 2 * (w + ox)) * lg
        out[f"source_{tier}"] = out[f"drain_{tier}"] = w * t
        out[f"trim_hzo_{tier}"] = t * lg
        # fill face against the metal slab over the gate columns, plus the x = w face beside it
        out[f"gatefill_{tier}"] = ((w + env) + m) * lg
        if variant == "V2":
            h_fill = (
                (y["fill_mid"] - y["p_si_top"]) if tier == "p" else (y["n_si_bot"] - y["fill_mid"])
            )
            out[f"trim_fill_{tier}"] = h_fill * lg
    return out


def mesh_checks(msh: Path, geo: TwoTierGeometry, variant: str) -> dict[str, Any]:
    """Volume of every region and area of every contact against the analytic layout (no DEVSIM).

    `volume_ratio` = sum of tet volumes in the region over the sum of its box volumes; it is 1 to
    round-off when the Kuhn split fills every box exactly. These checks share the layout logic
    (`region_boxes`) with the mesh builder: they verify the split and the writer against that
    layout, not the layout against the config. The DEVSIM dual-cell consistency ratio is
    reported separately by `TwoTierDevice.coupling`.
    """
    import numpy as np

    xyz, tets, tris = parse_msh(msh)
    vol_an = analytic_volume_nm3(region_boxes(geo))
    regions: dict[str, Any] = {}
    for r, el in tets.items():
        p = xyz[el]
        v = np.abs(np.linalg.det(p[:, 1:, :] - p[:, :1, :])).sum() / 6.0
        regions[r] = {
            "tets": len(el),
            "volume_nm3": float(v),
            "analytic_nm3": vol_an[r],
            "volume_ratio": float(v / vol_an[r]),
        }
    area_an = expected_contact_area_nm2(geo, variant)
    contacts: dict[str, Any] = {}
    for c, el in tris.items():
        if c.startswith("if_"):
            continue
        p = xyz[el]
        a = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum()
        contacts[c] = {
            "area_nm2": float(a),
            "analytic_nm2": area_an.get(c),
            "area_ratio": None if c not in area_an else float(a / area_an[c]),
        }
    interfaces = sorted(c for c in tris if c.startswith("if_"))
    worst = max(abs(v["volume_ratio"] - 1.0) for v in regions.values())
    return {
        "regions": regions,
        "contacts": contacts,
        "interfaces": interfaces,
        "worst_volume_ratio_deviation": float(worst),
        "missing_regions": sorted(set(vol_an) - set(regions)),
    }


# --------------------------------------------------------------------------- cost estimate
# peak RSS (MB) vs nodes measured by the single-tier probe on the Kuhn path (docs/software/
# wall3d_probe_report.json, WSL2, one solve): used only to extrapolate, a measurement replaces it.
_RSS_POINTS = ((1728, 84.2), (9384, 235.8), (27840, 664.7), (64086, 1807.2))


def rss_estimate_mb(nodes: int) -> float:
    """Power-law fit through the probe's four (nodes, RSS) points (least squares in log-log)."""
    import numpy as np

    lx = np.log([p[0] for p in _RSS_POINTS])
    ly = np.log([p[1] for p in _RSS_POINTS])
    b, a = np.polyfit(lx, ly, 1)
    return float(np.exp(a) * nodes**b)


def mesh_report(
    geo: TwoTierGeometry, levels: list[float], workdir: Path, variant: str = "V1"
) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    rows = []
    for h in levels:
        msh = workdir / f"two_tier_{variant}_{h:g}.msh"
        st = build_two_tier_mesh(geo, h, msh, variant)
        chk = mesh_checks(msh, geo, variant)
        rows.append(
            {
                "h_nm": h,
                "nodes": st["nodes"],
                "tets": st["tets"],
                "cells": st["cells"],
                "grid_cells": st["grid_cells"],
                "mesh_seconds": st["mesh_seconds"],
                "rss_estimate_MB": rss_estimate_mb(st["nodes"]),
                "under_8GB_estimate": rss_estimate_mb(st["nodes"]) < 8000.0,
                "checks": chk,
            }
        )
        msh.unlink()
    return {
        "variant": variant,
        "levels": rows,
        "rss_estimate_basis": "power-law fit to the single-tier probe (nodes, peak RSS) points "
        f"{list(_RSS_POINTS)}; an estimate, replaced by the measured value where a solve was run",
    }


def plane_area_mean(x: list[float], y: list[float], psi: list[float]) -> float:
    """Area mean of psi over a tensor plane from its node values (trapezoid dual-area weights).

    The same weights `TwoTierDevice` uses for `area_mean`; for piecewise-bilinear psi this equals
    the F1 `channel_potential` (area-weighted mean of cell-corner averages).
    """
    dw = _pilot()._dual_widths
    wx, wy = dw(x), dw(y)
    w = [wx[round(a, 12)] * wy[round(b, 12)] for a, b in zip(x, y, strict=True)]
    return sum(wi * p for wi, p in zip(w, psi, strict=True)) / sum(w)


# --------------------------------------------------------------------------- DEVSIM device
class TwoTierDevice:
    """One DEVSIM device holding both tiers on a Kuhn mesh at target size h (Tier P)."""

    def __init__(
        self,
        geo: TwoTierGeometry,
        variant: str,
        h_nm: float,
        workdir: Path,
        gate_mode: str = "common",
    ) -> None:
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

        if gate_mode not in ("common", "separate"):
            raise ValueError("gate_mode must be 'common' or 'separate'")
        pr, pil = _probe(), _pilot()
        cfg, _sha = pil.load_config()
        self.d, self.geo, self.variant, self.h_nm = d, geo, variant, h_nm
        self.cfg, self.gate_mode = cfg, gate_mode
        wf = cfg["doping_and_workfunctions"]
        self.vt = pr.KB_EV * cfg["tier_p"]["temperature_K"]
        self.phi_i, self.phi_g = wf["phi_i_V"], wf["phi_m_gate_V"]
        self.phi_t = geo.trim_wf_V  # from the device yaml (equals the pilot value, checked)
        self.newton = dict(cfg["solver"]["newton"])
        workdir.mkdir(parents=True, exist_ok=True)
        tag = uuid.uuid4().hex[:8]
        self.mesh_name, self.device = f"tt_mesh_{tag}", f"tt_dev_{tag}"
        msh = workdir / f"two_tier_{variant}_{h_nm:g}_{tag}.msh"
        self.stats = build_two_tier_mesh(geo, h_nm, msh, variant)
        self.mesh_checks = mesh_checks(msh, geo, variant)
        dev, mesh = self.device, self.mesh_name

        eps_r = cfg["materials_eps_r"]
        regions: dict[str, float] = {}
        for t in TIERS:
            regions[f"silicon_{t}"] = eps_r["si"]
            regions[f"gate_ox_{t}"] = eps_r["hfo2"]
            regions[f"wall_sep_{t}"] = eps_r["sio2"]
            regions[f"hzo_{t}"] = eps_r["hzo"]
            regions[f"fill_{t}"] = eps_r["sio2"]
        self.regions = regions
        t_imp = time.perf_counter()
        d.create_gmsh_mesh(file=str(msh), mesh=mesh)
        for name in regions:
            d.add_gmsh_region(
                mesh=mesh,
                gmsh_name=name,
                region=name,
                material="Silicon" if name.startswith("silicon") else "Oxide",
            )
        contacts: dict[str, str] = {}
        for t in TIERS:
            contacts[f"source_{t}"] = f"silicon_{t}"
            contacts[f"drain_{t}"] = f"silicon_{t}"
            contacts[f"gate_{t}"] = f"gate_ox_{t}"
            contacts[f"gatefill_{t}"] = f"fill_{t}"
            contacts[f"trim_hzo_{t}"] = f"hzo_{t}"
            if variant == "V2":
                contacts[f"trim_fill_{t}"] = f"fill_{t}"
        for c, region in contacts.items():
            d.add_gmsh_contact(mesh=mesh, gmsh_name=c, region=region, name=c, material="metal")
        pairs: dict[str, tuple[str, str]] = {}
        for t in TIERS:
            pairs[f"if_gate_ox_{t}_silicon_{t}"] = (f"gate_ox_{t}", f"silicon_{t}")
            pairs[f"if_silicon_{t}_wall_sep_{t}"] = (f"silicon_{t}", f"wall_sep_{t}")
            pairs[f"if_hzo_{t}_wall_sep_{t}"] = (f"hzo_{t}", f"wall_sep_{t}")
        present = set(self.mesh_checks["interfaces"])
        # interfaces to the fill exist only where the layout produces them
        for a in self.regions:
            for b in self.regions:
                nm = f"if_{a}_{b}"
                if a < b and nm in present and nm not in pairs:
                    pairs[nm] = (a, b)
        missing = sorted(set(pairs) - present)
        if missing:
            raise RuntimeError(f"expected interface groups missing from the mesh: {missing}")
        self.pairs = pairs
        for i, (r0, r1) in pairs.items():
            d.add_gmsh_interface(mesh=mesh, gmsh_name=i, region0=r0, region1=r1, name=i)
        d.finalize_mesh(mesh=mesh)
        d.create_device(mesh=mesh, device=dev)
        self.import_seconds = time.perf_counter() - t_imp
        self.coupling = [pr.coupling_report(dev, r) for r in regions]

        ni = wf["ni_m3"] * 1e-6
        nb, nsd = wf["body_p_m3"] * 1e-6, wf["sd_n_m3"] * 1e-6
        lg_cm, wj_cm = geo.gate_len_nm * NM, wf["junction_width_nm"] * NM
        for param, val in (("V_t", self.vt), ("n_i", ni), ("q", pr.Q_C)):
            d.set_parameter(device=dev, name=param, value=val)
        for t in TIERS:
            d.set_parameter(device=dev, name=f"SurfSigma_{t}", value=0.0)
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
            base, tier = region.rsplit("_", 1)
            if base == "silicon":
                sgn = 1.0 if tier == "n" else -1.0  # p tier: p+ S/D, n body (mirror doping)
                c = f"0.5*(tanh(z/{wj_cm}) - tanh((z-{lg_cm})/{wj_cm}))"
                CreateNodeModel(dev, region, "NetDoping", f"{sgn}*({nsd}*(1-{c}) - {nb}*{c})")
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
            elif base == "hzo":
                CreateNodeModel(dev, region, "FixedShape", "0")
                CreateNodeModel(dev, region, "FixedCharge", f"-SurfSigma_{tier}*FixedShape")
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
        # bias parameters: one per gate tier, trim per tier (V1) or one shared (V2)
        self.bias_param: dict[str, str] = {}
        for c in contacts:
            if c.startswith(("source", "drain")):
                continue
            if c.startswith(("gate_", "gatefill_")):
                self.bias_param[c] = f"bc_gate_{c[-1]}"
            else:  # trim_hzo_t, trim_fill_t
                self.bias_param[c] = "bc_trim_shared" if variant == "V2" else f"bc_trim_{c[-1]}"
        for p in set(self.bias_param.values()):
            d.set_parameter(device=dev, name=p, value=0.0)
        for c in contacts:
            if c.startswith(("source", "drain")):
                expr = "Potential - V_t*asinh(NetDoping/(2*n_i))"
            else:
                expr = f"Potential - {self.bias_param[c]}"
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
        self.plane_idx: dict[str, list[int]] = {}
        self.plane_w: dict[str, list[float]] = {}
        for t in TIERS:
            self._plane_weights(t)
            self._face_shape(t)
        self.state: dict[str, float] = {"vg_n": 0.0, "vg_p": 0.0, "dp_n": 0.0, "dp_p": 0.0}
        self.n_solves = 0
        self.solve_seconds: list[float] = []

    # ------------------------------------------------------------------ geometry helpers
    def _nodes(self, region: str, name: str) -> list[float]:
        return list(self.d.get_node_model_values(device=self.device, region=region, name=name))

    def _plane_weights(self, tier: str) -> None:
        region = f"silicon_{tier}"
        x, y, z = (self._nodes(region, n) for n in ("x", "y", "z"))
        z_mid = 0.5 * self.geo.gate_len_nm * NM
        idx = [i for i in range(len(z)) if abs(z[i] - z_mid) < 1e-4 * NM]
        if not idx:
            raise RuntimeError("no grid plane at z = L_g/2")
        dw = _pilot()._dual_widths
        wx, wy = dw([x[i] for i in idx]), dw([y[i] for i in idx])
        self.plane_idx[tier] = idx
        self.plane_w[tier] = [wx[round(x[i], 12)] * wy[round(y[i], 12)] for i in idx]
        expect = self.geo.width_nm * self.geo.thickness_nm * NM * NM
        if abs(sum(self.plane_w[tier]) - expect) > 1e-9 * expect:
            raise RuntimeError("plane weights do not sum to the channel cross-section")

    def _face_shape(self, tier: str) -> None:
        """FixedShape = dual face area / NodeVolume on the channel-side face of the HZO film."""
        g, region = self.geo, f"hzo_{tier}"
        x_face = (g.width_nm + g.wall_sep_nm) * NM
        x, y, z = (self._nodes(region, n) for n in ("x", "y", "z"))
        vol = self._nodes(region, "NodeVolume")
        idx = [i for i in range(len(x)) if abs(x[i] - x_face) < 1e-4 * NM]
        dw = _pilot()._dual_widths
        wy, wz = dw([y[i] for i in idx]), dw([z[i] for i in idx])
        shape = [0.0] * len(x)
        total = 0.0
        for i in idx:
            a = wy[round(y[i], 12)] * wz[round(z[i], 12)]
            shape[i] = a / vol[i]
            total += a
        expect = g.thickness_nm * g.gate_len_nm * NM * NM
        if abs(total - expect) > 1e-9 * expect:
            raise RuntimeError(f"face area {total} != {expect}")
        self.d.set_node_values(device=self.device, region=region, name="FixedShape", values=shape)

    # ------------------------------------------------------------------ solving
    def _set(self, s: dict[str, float], newton: dict[str, Any] | None = None) -> None:
        d, dev = self.d, self.device
        base = self.phi_i - self.phi_g
        d.set_parameter(device=dev, name="bc_gate_n", value=s["vg_n"] + base)
        d.set_parameter(device=dev, name="bc_gate_p", value=s["vg_p"] + base)
        trim = self.phi_i - self.phi_t
        for p in set(self.bias_param.values()):
            if p.startswith("bc_trim"):
                d.set_parameter(device=dev, name=p, value=trim)
        for t in TIERS:
            d.set_parameter(device=dev, name=f"SurfSigma_{t}", value=s[f"dp_{t}"] * 1e-6)
        t0 = time.perf_counter()
        d.solve(type="dc", **(newton or self.newton))
        self.solve_seconds.append(time.perf_counter() - t0)
        self.n_solves += 1

    def goto(
        self,
        vg: tuple[float, float] | None = None,
        dp: tuple[float, float] | None = None,
        newton: dict[str, Any] | None = None,
    ) -> None:
        """Ramp (Vg_n, Vg_p, dP_n, dP_p) from the last state, Vg steps at most bias_step_max_V."""
        s0 = dict(self.state)
        tgt = dict(s0)
        if vg is not None:
            tgt["vg_n"], tgt["vg_p"] = vg
        if dp is not None:
            tgt["dp_n"], tgt["dp_p"] = dp
        step = self.cfg["solver"]["bias_step_max_V"]
        dv = max(abs(tgt["vg_n"] - s0["vg_n"]), abs(tgt["vg_p"] - s0["vg_p"]))
        n = max(1, math.ceil(dv / step))
        for k in range(1, n + 1):
            f = k / n
            s = {key: s0[key] + (tgt[key] - s0[key]) * f for key in s0}
            self._set(s, newton)
            self.state = s

    def converged_check(self, tol_V: float | None = None) -> dict[str, Any]:
        """Convergence status of the current state from a stated tolerance.

        One more Newton solve is run from the current state; `converged` iff it moves psi by less
        than `tol_V` (default CONVERGENCE_TOL_V = 1e-9 V) at every node of every region, otherwise
        `NOT_CONVERGED`. A solver failure is `SOLVE_FAILED`. Never a silent pass.
        """
        tol = CONVERGENCE_TOL_V if tol_V is None else tol_V
        try:
            before = {r: self._nodes(r, "Potential") for r in self.regions}
            self._set(dict(self.state))
            dmax = max(
                max(abs(a - b) for a, b in zip(before[r], self._nodes(r, "Potential"), strict=True))
                for r in self.regions
            )
        except Exception as exc:
            return {
                "status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:120]}",
                "post_solve_max_dpsi_V": None,
                "tolerance_V": tol,
            }
        status = "converged" if dmax < tol else "NOT_CONVERGED"
        return {"status": status, "post_solve_max_dpsi_V": dmax, "tolerance_V": tol}

    def observable(self, tier: str, metric: str) -> float:
        psi = self._nodes(f"silicon_{tier}", "Potential")
        w, idx = self.plane_w[tier], self.plane_idx[tier]
        a = sum(w)
        if metric == "area_mean":
            return sum(wi * psi[i] for i, wi in zip(idx, w, strict=True)) / a
        if metric == "psi_eff":
            s = 1.0 if tier == "n" else -1.0
            m = sum(wi * math.exp(s * psi[i] / self.vt) for i, wi in zip(idx, w, strict=True)) / a
            return s * self.vt * math.log(m)
        raise ValueError(metric)

    def _vg_tuple(self, tier: str, vg: float, vg_read: float) -> tuple[float, float]:
        if self.gate_mode == "common":
            return (vg, vg)
        return (vg, vg_read) if tier == "n" else (vg_read, vg)

    def find_vg(
        self,
        tier: str,
        metric: str,
        target: float,
        vg_read: float,
        tol: float | None = None,
        nmax: int | None = None,
    ) -> dict[str, Any]:
        """Secant for observable(tier; Vg) = target at the current dP state. Status, never zero."""
        rc = self.cfg["observable"]["root_finder"]
        tol, nmax = tol or rc["residual_V"], nmax or rc["max_iterations"]

        def f(vg: float) -> float:
            self.goto(vg=self._vg_tuple(tier, vg, vg_read))
            return self.observable(tier, metric) - target

        try:
            va = vg_read
            ra = f(va)
            hist = [(va, ra)]
            if abs(ra) <= tol:
                return {
                    "status": "converged",
                    "vg_star_V": va,
                    "dvth_V": 0.0,
                    "iterations": 0,
                    "residual_V": ra,
                }
            vb = va - ra / 1.0
            for it in range(1, nmax + 1):
                rb = f(vb)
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
        except Exception as exc:  # DEVSIM nonconvergence: a status, not a number
            return {
                "status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:120]}",
                "dvth_V": None,
            }

    def alpha_g(self, tier: str, metric: str, vg_read: float, step: float) -> float:
        vals = []
        for v in (vg_read + step, vg_read - step):
            self.goto(vg=self._vg_tuple(tier, v, vg_read))
            vals.append(self.observable(tier, metric))
        self.goto(vg=(vg_read, vg_read))
        return (vals[0] - vals[1]) / (2 * step)

    def close(self) -> None:
        d = self.d
        if self.device in d.get_device_list():
            d.delete_device(device=self.device)
        if self.mesh_name in d.get_mesh_list():
            d.delete_mesh(mesh=self.mesh_name)


# ------------------------------------------------------------------- cross-coupling machinery
METRICS = ("psi_eff", "area_mean")


def dvth_all(
    dev: TwoTierDevice,
    dp_uC_cm2: tuple[float, float],
    vg_read: float,
    targets: dict[str, dict[str, float]],
) -> dict[str, dict[str, Any]]:
    """dVth of both tiers, both observables, for one perturbation (dp_n, dp_p) in uC/cm^2.

    `targets[tier][metric]` are the unperturbed observables at Vg_read. The device is returned to
    the unperturbed read state afterwards.
    """
    out: dict[str, dict[str, Any]] = {}
    try:
        dev.goto(vg=(vg_read, vg_read), dp=dp_uC_cm2)
        for tier in TIERS:
            for m in METRICS:
                t0 = time.perf_counter()
                r = dev.find_vg(tier, m, targets[tier][m], vg_read)
                r["seconds"] = time.perf_counter() - t0
                out.setdefault(tier, {})[m] = r
                dev.goto(vg=(vg_read, vg_read))
    except Exception as exc:
        out["error"] = {"status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:120]}"}
    finally:
        with contextlib.suppress(Exception):
            dev.goto(vg=(vg_read, vg_read), dp=(0.0, 0.0))
    return out


def cross_coupling_case(
    dev: TwoTierDevice,
    level_uC_cm2: float,
    vg_read: float,
    targets: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Own-tier, cross-tier and shared responses at one dP level (uC/cm^2).

    cases: `charge_n_only` (own dVth_n, cross dVth_p), `charge_p_only` (own dVth_p, cross dVth_n:
    the V1-C quantity), `shared` (same dP on both films: the V2 case). `superposition_residual_V`
    = shared - (charge_n_only + charge_p_only) per tier and observable; null if any term is missing.
    """
    lv = level_uC_cm2
    cases = {
        "charge_n_only": dvth_all(dev, (lv, 0.0), vg_read, targets),
        "charge_p_only": dvth_all(dev, (0.0, lv), vg_read, targets),
        "shared": dvth_all(dev, (lv, lv), vg_read, targets),
    }

    def val(case: str, tier: str, m: str) -> float | None:
        return cases[case].get(tier, {}).get(m, {}).get("dvth_V")

    sup: dict[str, dict[str, float | None]] = {}
    for tier in TIERS:
        for m in METRICS:
            a, b, c = (
                val("charge_n_only", tier, m),
                val("charge_p_only", tier, m),
                val("shared", tier, m),
            )
            sup.setdefault(tier, {})[m] = None if None in (a, b, c) else c - (a + b)  # type: ignore[operator]
    return {
        "level_uC_cm2": lv,
        "cases": cases,
        "superposition_residual_V": sup,
        "common_gate_note": NOTES["common_gate_note"],
    }


def baseline(dev: TwoTierDevice, vg_read: float, tol_V: float | None = None) -> dict[str, Any]:
    """Tier P equilibrium at dP = 0: convergence status, observables, identity and alpha_g.

    If the equilibrium is not converged (status other than `converged`) nothing else is computed:
    no targets, so no level can be run on it.
    """
    t0 = time.perf_counter()
    try:
        dev.goto(vg=(vg_read, vg_read), dp=(0.0, 0.0))
    except Exception as exc:
        return {"status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:120]}"}
    status = dev.converged_check(tol_V)
    solve_s = time.perf_counter() - t0
    if status["status"] != "converged":
        return {
            "status": status["status"],
            "post_solve_max_dpsi_V": status["post_solve_max_dpsi_V"],
            "tolerance_V": status["tolerance_V"],
            "equilibrium_solve_seconds_incl_ramp": solve_s,
        }
    targets = {t: {m: dev.observable(t, m) for m in METRICS} for t in TIERS}
    ident = {
        t: {m: dev.find_vg(t, m, targets[t][m], vg_read)["dvth_V"] for m in METRICS} for t in TIERS
    }
    step = dev.cfg["observable"]["alpha_g_3d"]["step_V"]
    alpha = {t: {m: dev.alpha_g(t, m, vg_read, step) for m in METRICS} for t in TIERS}
    dev.goto(vg=(vg_read, vg_read))
    return {
        "status": status["status"],
        "post_solve_max_dpsi_V": status["post_solve_max_dpsi_V"],
        "tolerance_V": status["tolerance_V"],
        "equilibrium_solve_seconds_incl_ramp": solve_s,
        "targets_V": targets,
        "identity_dvth_V": ident,
        "identity_note": NOTES["identity_note"],
        "identity_pass_1e-6": all(
            v is not None and abs(v) <= 1e-6 for t in TIERS for v in ident[t].values()
        ),
        "alpha_g_3d": alpha,
        "alpha_g_note": "d observable / d Vg of each tier at Vg_read, central difference "
        "(common gate: both tiers' gates move); not compared with F1 here",
    }


def smoke(
    variant: str,
    h_nm: float,
    workdir: Path,
    levels: list[float] | None = None,
    gate_mode: str = "common",
    tol_V: float | None = None,
) -> dict[str, Any]:
    """dP = 0 plus +-1 uC/cm^2 at one mesh size. SMOKE only: no verdicts, no F1 comparison."""
    pr = _probe()
    if not pr.backend_status()["devsim"]["available"]:
        return {"status": "unavailable"}
    levels = levels or [1.0, -1.0]
    geo = TwoTierGeometry.from_config(variant)
    vg_read = 0.0
    t0 = time.perf_counter()
    dev = TwoTierDevice(geo, variant, h_nm, workdir, gate_mode)
    try:
        out: dict[str, Any] = {
            "label": LABEL,
            "kind": "SMOKE, not a pilot result, not preregistered, no verdicts",
            "variant": variant,
            "h_nm": h_nm,
            "gate_mode": gate_mode,
            "vg_read_V": vg_read,
            "is_fixture": True,
            "classification": "assumed",
            "mesh": {k: dev.stats[k] for k in ("nodes", "tets", "cells", "grid_cells")},
            "mesh_checks": dev.mesh_checks,
            "coupling_diagnostics": dev.coupling,
            "import_seconds": dev.import_seconds,
            "assumed_items": ASSUMED_ITEMS,
            "notes": NOTES,
            "timing_caveat": TIMING_CAVEAT,
        }
        base = baseline(dev, vg_read, tol_V)
        out["baseline"] = base
        rows = []
        if base["status"] == "converged":
            for lv in levels:
                rows.append(cross_coupling_case(dev, lv, vg_read, base["targets_V"]))
        out["levels"] = rows
        out["n_solves"] = dev.n_solves
        out["solve_seconds_mean"] = sum(dev.solve_seconds) / max(1, len(dev.solve_seconds))
        out["solve_seconds_max"] = max(dev.solve_seconds, default=None)
        out["peak_rss_MB"] = pr.peak_rss_mb()
        out["wall_seconds"] = time.perf_counter() - t0
        out["status"] = "done"
        return out
    finally:
        dev.close()


def solve_cost(variant: str, h_nm: float, workdir: Path) -> dict[str, Any]:
    """Build the DEVSIM device and run the dP = 0 equilibrium solve once; time and memory."""
    pr = _probe()
    if not pr.backend_status()["devsim"]["available"]:
        return {"status": "unavailable"}
    geo = TwoTierGeometry.from_config(variant)
    t0 = time.perf_counter()
    dev = TwoTierDevice(geo, variant, h_nm, workdir)
    try:
        t1 = time.perf_counter()
        dev.goto(vg=(0.0, 0.0), dp=(0.0, 0.0))
        chk = dev.converged_check()
        return {
            "status": chk["status"],
            "variant": variant,
            "h_nm": h_nm,
            "nodes": dev.stats["nodes"],
            "tets": dev.stats["tets"],
            "import_seconds": dev.import_seconds,
            "equilibrium_solve_seconds": time.perf_counter() - t1,
            "first_solve_seconds": dev.solve_seconds[0],
            "post_solve_max_dpsi_V": chk["post_solve_max_dpsi_V"],
            "coupling_diagnostics": dev.coupling,
            "peak_rss_MB": pr.peak_rss_mb(),
            "total_seconds": time.perf_counter() - t0,
        }
    except Exception as exc:
        return {
            "status": f"SOLVE_FAILED: {type(exc).__name__}: {str(exc)[:160]}",
            "h_nm": h_nm,
            "nodes": dev.stats["nodes"],
            "peak_rss_MB": pr.peak_rss_mb(),
        }
    finally:
        dev.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--variant", choices=VARIANTS, default="V1")
    ap.add_argument("--workdir", type=Path, default=Path("wall3d_two_tier_work"))
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--mesh-report", type=Path, default=None, help="write mesh/memory report here")
    ap.add_argument("--solve-cost", type=float, default=None, metavar="H_NM")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--h-nm", type=float, default=1.5)
    ap.add_argument("--levels", type=float, nargs="+", default=[1.0], help="dP, uC/cm^2")
    ap.add_argument("--solve-cost-levels", type=float, nargs="+", default=[1.5, 1.0])
    ap.add_argument("--gate-mode", choices=("common", "separate"), default="common")
    args = ap.parse_args(argv)
    pr = _probe()
    t0 = time.perf_counter()
    geo = TwoTierGeometry.from_config(args.variant)
    head = {
        "label": LABEL,
        "is_fixture": True,
        "classification": "assumed",
        "geometry_nm": {
            k: getattr(geo, k)
            for k in (
                "width_nm",
                "thickness_nm",
                "gate_len_nm",
                "sd_len_nm",
                "gate_ox_nm",
                "wall_sep_nm",
                "hzo_nm",
                "isolation_nm",
                "metal_nm",
            )
        },
        "geometry_classification": geo.classification,
        "assumed_items": ASSUMED_ITEMS,
        "notes": NOTES,
        "timing_caveat": TIMING_CAVEAT,
        "geometry_checks": {**geo.checks, "centre_to_centre_nm": geo.centre_to_centre_nm()},
        "y_levels_nm": geo.y_levels(),
    }
    if args.mesh_report:
        levels = [1.5, 1.0, 2.0 / 3.0]
        rep = {**head, **mesh_report(geo, levels, args.workdir, args.variant)}
        rep["variant_V2"] = mesh_report(geo, [1.5], args.workdir, "V2")
        costs = []
        for h in args.solve_cost_levels:
            costs.append(solve_cost(args.variant, h, args.workdir))
        rep["measured_solve_cost"] = costs
        rep["status"] = "done"
    elif args.solve_cost is not None:
        rep = {**head, **solve_cost(args.variant, args.solve_cost, args.workdir)}
    elif args.smoke:
        rep = {**head, **smoke(args.variant, args.h_nm, args.workdir, args.levels, args.gate_mode)}
    else:
        ap.error("choose --mesh-report, --solve-cost or --smoke")
    rep["wall_seconds"] = time.perf_counter() - t0
    rep["provenance"] = pr.provenance({"mode": "two_tier", "variant": args.variant})
    text = json.dumps(rep, indent=2, default=str)
    out = args.json or args.mesh_report
    if out:
        out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if rep.get("status") in {"done", "unavailable", "converged"} else 1


if __name__ == "__main__":
    sys.exit(main())
