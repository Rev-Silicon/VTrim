"""Print an E01 mesh and fixed-voltage fixture summary as JSON."""

from __future__ import annotations

import argparse
import json
from typing import TypedDict

import numpy as np

from vtrim.core.interfaces import SimStatus
from vtrim.core.results import RunStatus
from vtrim.device.geometry import CrossSectionDimensions, Tier, TrimWall
from vtrim.device.mesh import build_cfet_mesh
from vtrim.electrostatics.poisson import solve_dirichlet_grid


class FieldSummary(TypedDict):
    model_level: str
    terminal_voltage_V: dict[str, float]
    terminal_charge_C_per_m: dict[str, float]
    potential_span_V: float


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("B0", "B1", "V1"), default="V1")
    parser.add_argument("--upper-tier", choices=("n", "p"), default="n")
    parser.add_argument("--subdivisions", type=int, choices=range(1, 17), default=2, metavar="1–16")
    args = parser.parse_args(argv)
    upper_tier: Tier = args.upper_tier

    # Synthetic test dimensions and permittivity. No production configs are loaded.
    unit_m = 1e-9
    dimensions = CrossSectionDimensions(
        8 * unit_m, 2 * unit_m, unit_m, unit_m, 3 * unit_m, 2 * unit_m
    )
    wall = None if args.variant == "B0" else TrimWall(unit_m, 2 * unit_m)
    mesh = build_cfet_mesh(
        args.variant, dimensions, upper_tier=upper_tier, wall=wall, subdivisions=args.subdivisions
    )
    geometry = mesh.geometry
    areas = np.outer(np.diff(mesh.y_edges_m), np.diff(mesh.x_edges_m)).ravel()
    area_by_region: dict[str, float] = {}
    for region_id, name in mesh.region_names.items():
        area = float(areas[geometry.region_ids == region_id].sum())
        area_by_region[name] = area_by_region.get(name, 0.0) + area

    field: FieldSummary | None = None
    status: str = RunStatus.NOT_RUN.value
    error: str | None = None
    if args.variant == "V1":
        bias = {"logic_gate": 0.0, "trim_n": 1.0, "trim_p": 0.0}
        shape = (mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
        try:
            solution = solve_dirichlet_grid(
                mesh.x_edges_m, mesh.y_edges_m, np.full(shape, 2e-11), geometry.terminals, bias
            )
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            status = SimStatus.FAILED.value
            error = str(exc)
        else:
            status = SimStatus.OK.value
            field = {
                "model_level": solution.model_level.value,
                "terminal_voltage_V": bias,
                "terminal_charge_C_per_m": solution.terminal_charge_C_per_m,
                "potential_span_V": float(np.ptp(solution.phi_V)),
            }
    print(
        json.dumps(
            {
                "is_fixture": True,
                "classification": "assumed",
                "variant": args.variant,
                "upper_tier": upper_tier,
                "subdivisions": args.subdivisions,
                "node_count": int(geometry.coords_m.shape[0]),
                "cell_count": int(geometry.cells.shape[0]),
                "terminal_node_counts": {
                    name: int(nodes.size) for name, nodes in geometry.terminals.items()
                },
                "region_area_m2": area_by_region,
                "field_status": status,
                "field": field,
                "error": error,
            },
            indent=2,
            allow_nan=False,
        )
    )
    return 1 if error is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
