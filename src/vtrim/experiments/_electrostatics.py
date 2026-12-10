"""Shared V1 cross-section and mesh study for E01, E03 and E07 (F1, fixture, assumed inputs).

Geometry: H-10 V1 values where they exist (width, sheet thickness, oxide, isolation, film,
trim-channel separation); metal thickness and padding have no H-10 entry (assumed). Relative
permittivities are assumed (configs/materials).

Gate dielectric (A-064): a two-layer stack, SiO2 interlayer (adjacent to the channel) plus
HfO2, whose thicknesses and permittivities are read from configs/devices/V1.yaml and
configs/materials/ by :mod:`vtrim.experiments.gate_stack` (total 2.337 nm, EOT 0.66 nm).
Before A-064 the
whole 2.337 nm was HfO2 (EOT 0.365 nm); that behaviour is reachable only with
``single_layer=True`` (before/after comparison and its test).
"""

from __future__ import annotations

import functools
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from vtrim.device.geometry import CrossSectionDimensions, TrimWall
from vtrim.device.mesh import RectilinearMesh, build_cfet_mesh
from vtrim.electrostatics.coupling import CouplingResult, extract_coupling
from vtrim.experiments.gate_stack import GateStack, gate_stack, material_eps

NM = 1e-9
EPS0 = 8.8541878128e-12
STACK: GateStack = gate_stack("V1")  # config-derived IL + HfO2 (EOT = config EOT, checked)
DIMS = CrossSectionDimensions(
    16 * NM, 5 * NM, STACK.physical_thickness_m, 3 * NM, 10 * NM, 10 * NM, STACK.il_thickness_m
)
WALL = TrimWall(2 * NM, 10 * NM)
EPS_R: dict[str, float] = {
    "si": material_eps("si"),
    "hfo2": STACK.hfo2_eps_r,
    "sio2": STACK.il_eps_r,
    "hzo": material_eps("hzo"),
}
LEVELS = (4, 8, 16)  # mesh-refinement study, ratio 2 ((2, 4, 8) is non-monotone and fails)
REFINEMENT_RATIO = 2.0
GCI_LIMIT = 0.02  # V-E01-13 pass limit (<= 2%)
EPS_KEYS = {"eps_r_si": "si", "eps_r_hfo2": "hfo2", "eps_r_sio2": "sio2", "eps_r_hzo": "hzo"}


def eps_r_table(overrides: dict[str, float] | None = None) -> dict[str, float]:
    """Relative permittivities with ``eps_r_<material>`` overrides applied (unknown raises)."""
    table = dict(EPS_R)
    for k, v in (overrides or {}).items():
        if k not in EPS_KEYS:
            raise ValueError(f"unknown permittivity key {k!r}; allowed {sorted(EPS_KEYS)}")
        table[EPS_KEYS[k]] = v
    return table


def build_mesh(
    sub: int, eps_r: dict[str, float] | None = None, *, single_layer: bool = False
) -> tuple[RectilinearMesh, Any]:
    """F1 V1 cross-section. ``single_layer`` restores the pre-A-064 all-HfO2 dielectric."""
    table = eps_r or EPS_R
    dims = replace(DIMS, gate_interlayer_m=0.0) if single_layer else DIMS
    mesh = build_cfet_mesh("V1", dims, upper_tier="n", wall=WALL, subdivisions=sub)
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    eps = np.vectorize(lambda r: table.get(mesh.geometry.materials[int(r)], 3.9) * EPS0)(ids)
    return mesh, eps


@dataclass(frozen=True)
class CouplingLevels:
    levels: tuple[CouplingResult, ...]  # coarse to fine, subdivisions = LEVELS


@functools.lru_cache(maxsize=8)
def coupling_levels(eps_items: tuple[tuple[str, float], ...] = ()) -> CouplingLevels:
    """Coupling extraction on every mesh level (cached per permittivity override set)."""
    table = eps_r_table(dict(eps_items))
    out = []
    for sub in LEVELS:
        mesh, eps = build_mesh(sub, table)
        out.append(extract_coupling(mesh, eps, subdivisions=sub, is_fixture=True))
    return CouplingLevels(tuple(out))
