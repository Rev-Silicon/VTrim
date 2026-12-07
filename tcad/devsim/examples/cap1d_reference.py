# Copyright 2013 DEVSIM LLC (original example)
#
# SPDX-License-Identifier: Apache-2.0
"""Minimal reproduction of the official DEVSIM 1D capacitance example, with an analytic check.

Source: https://github.com/devsim/devsim/blob/438ccb280aec7308522cc0e4b01de3c3033bd78b/examples/capacitance/cap1d.py
(Apache-2.0, commit 438ccb280aec7308522cc0e4b01de3c3033bd78b). The model equations and solver
settings are unchanged; this version is wrapped in a function that returns numbers, takes its
parameters as arguments and imports devsim lazily so a missing or broken install reports
`unavailable` instead of crashing. DEVSIM units: cm, V, F/cm, C per cm^2 (1D: unit area).

Analytic check: a parallel-plate capacitor, C = eps * A / d, so Q = eps * A * V / d.
"""

from __future__ import annotations

import itertools
import uuid
from types import ModuleType
from typing import Any

EPS0_F_PER_CM = 8.85e-14  # the value used by the official example (not CODATA)
_counter = itertools.count()


def devsim_status() -> tuple[bool, str]:
    """(available, version or reason). Never raises: a broken install is `unavailable`."""
    try:
        import devsim

        return True, str(devsim.__version__)
    except Exception as exc:  # ImportError, or RuntimeError when BLAS/LAPACK cannot be loaded
        return False, f"{type(exc).__name__}: {exc}"


def capacitance_1d(
    length_cm: float = 1.0, rel_perm: float = 3.9, bias_v: float = 1.0, spacing_cm: float = 0.1
) -> dict[str, Any]:
    """Solve 1D Laplace between two metal contacts; return numbers and the analytic value."""
    import devsim as d

    n = f"{next(_counter)}_{uuid.uuid4().hex[:8]}"
    mesh, device = f"cap1d_mesh_{n}", f"cap1d_dev_{n}"
    try:
        return _capacitance_1d(d, mesh, device, length_cm, rel_perm, bias_v, spacing_cm)
    finally:
        if device in d.get_device_list():
            d.delete_device(device=device)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def _capacitance_1d(
    d: ModuleType,
    mesh: str,
    device: str,
    length_cm: float,
    rel_perm: float,
    bias_v: float,
    spacing_cm: float,
) -> dict[str, Any]:
    region = "MyRegion"
    d.create_1d_mesh(mesh=mesh)
    d.add_1d_mesh_line(mesh=mesh, pos=0.0, ps=spacing_cm, tag="contact1")
    d.add_1d_mesh_line(mesh=mesh, pos=length_cm, ps=spacing_cm, tag="contact2")
    d.add_1d_contact(mesh=mesh, name="contact1", tag="contact1", material="metal")
    d.add_1d_contact(mesh=mesh, name="contact2", tag="contact2", material="metal")
    d.add_1d_region(mesh=mesh, material="Si", region=region, tag1="contact1", tag2="contact2")
    d.finalize_mesh(mesh=mesh)
    d.create_device(mesh=mesh, device=device)

    eps = rel_perm * EPS0_F_PER_CM
    d.set_parameter(device=device, region=region, name="Permittivity", value=eps)
    d.node_solution(device=device, region=region, name="Potential")
    d.edge_from_node_model(device=device, region=region, node_model="Potential")
    d.edge_model(
        device=device,
        region=region,
        name="ElectricField",
        equation="(Potential@n0 - Potential@n1)*EdgeInverseLength",
    )
    d.edge_model(
        device=device,
        region=region,
        name="ElectricField:Potential@n0",
        equation="EdgeInverseLength",
    )
    d.edge_model(
        device=device,
        region=region,
        name="ElectricField:Potential@n1",
        equation="-EdgeInverseLength",
    )
    d.edge_model(device=device, region=region, name="DField", equation="Permittivity*ElectricField")
    d.edge_model(
        device=device,
        region=region,
        name="DField:Potential@n0",
        equation="diff(Permittivity*ElectricField, Potential@n0)",
    )
    d.edge_model(
        device=device, region=region, name="DField:Potential@n1", equation="-DField:Potential@n0"
    )
    d.equation(
        device=device,
        region=region,
        name="PotentialEquation",
        variable_name="Potential",
        edge_model="DField",
        variable_update="default",
    )
    for c in ("contact1", "contact2"):
        d.contact_node_model(
            device=device, contact=c, name=f"{c}_bc", equation=f"Potential - {c}_bias"
        )
        d.contact_node_model(device=device, contact=c, name=f"{c}_bc:Potential", equation="1")
        d.contact_equation(
            device=device,
            contact=c,
            name="PotentialEquation",
            node_model=f"{c}_bc",
            edge_charge_model="DField",
        )
    d.set_parameter(device=device, region=region, name="contact1_bias", value=bias_v)
    d.set_parameter(device=device, region=region, name="contact2_bias", value=0.0)
    d.solve(type="dc", absolute_error=1.0, relative_error=1e-10, maximum_iterations=30)

    q1 = d.get_contact_charge(device=device, contact="contact1", equation="PotentialEquation")
    q2 = d.get_contact_charge(device=device, contact="contact2", equation="PotentialEquation")
    c_sim = abs(q1) / bias_v
    c_analytic = eps / length_cm  # per unit area (1 cm^2)
    return {
        "devsim_version": str(d.__version__),
        "contact1_charge_C_per_cm2": q1,
        "contact2_charge_C_per_cm2": q2,
        "capacitance_F_per_cm2": c_sim,
        "analytic_F_per_cm2": c_analytic,
        "rel_error": abs(c_sim - c_analytic) / c_analytic,
    }


if __name__ == "__main__":
    for key, value in capacitance_1d().items():
        print(key, value)
