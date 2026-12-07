# Adapted from DEVSIM's gmsh example (examples/mobility/gmsh_mos2d_create.py):
# Copyright 2013 DEVSIM LLC (original example)
#
# SPDX-License-Identifier: Apache-2.0
"""Poisson/Laplace capacitance of the gmsh oxide-on-silicon stack, solved in DEVSIM.

Imports the mesh with create_gmsh_mesh / add_gmsh_region / add_gmsh_contact / add_gmsh_interface
(API as in the official examples/mobility/gmsh_mos2d_create.py, Apache-2.0, DEVSIM LLC,
https://github.com/devsim/devsim/tree/438ccb280aec7308522cc0e4b01de3c3033bd78b/examples/mobility).
Both layers are treated as undoped dielectrics (no free charge), so the stack is a series
capacitor: C = W / (t_ox/eps_ox + t_si/eps_si) per cm of depth (F/cm). Units: cm, V.
"""

from __future__ import annotations

import itertools
import uuid
from pathlib import Path
from types import ModuleType
from typing import Any

EPS0_F_PER_CM = 8.85e-14
_counter = itertools.count()


def devsim_status() -> tuple[bool, str]:
    try:
        import devsim

        return True, str(devsim.__version__)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def stack_capacitance(
    msh_file: Path,
    width_cm: float,
    t_si_cm: float,
    t_ox_cm: float,
    eps_r_si: float = 11.7,
    eps_r_ox: float = 3.9,
    bias_v: float = 1.0,
) -> dict[str, Any]:
    import devsim as d

    n = f"{next(_counter)}_{uuid.uuid4().hex[:8]}"  # unique even if this module is loaded twice
    mesh, device = f"stack_mesh_{n}", f"stack_dev_{n}"
    try:
        return _stack_capacitance(
            d, mesh, device, msh_file, width_cm, t_si_cm, t_ox_cm, eps_r_si, eps_r_ox, bias_v
        )
    finally:
        if device in d.get_device_list():
            d.delete_device(device=device)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def _stack_capacitance(
    d: ModuleType,
    mesh: str,
    device: str,
    msh_file: Path,
    width_cm: float,
    t_si_cm: float,
    t_ox_cm: float,
    eps_r_si: float,
    eps_r_ox: float,
    bias_v: float,
) -> dict[str, Any]:
    from devsim.python_packages.model_create import (
        CreateContactNodeModel,
        CreateContinuousInterfaceModel,
        CreateEdgeModel,
        CreateEdgeModelDerivatives,
        CreateSolution,
    )

    d.create_gmsh_mesh(file=str(msh_file), mesh=mesh)
    d.add_gmsh_region(mesh=mesh, gmsh_name="silicon", region="silicon", material="Silicon")
    d.add_gmsh_region(mesh=mesh, gmsh_name="oxide", region="oxide", material="Oxide")
    d.add_gmsh_contact(
        mesh=mesh, gmsh_name="body_contact", region="silicon", name="body", material="metal"
    )
    d.add_gmsh_contact(
        mesh=mesh, gmsh_name="gate_contact", region="oxide", name="gate", material="metal"
    )
    d.add_gmsh_interface(
        mesh=mesh, gmsh_name="si_ox_interface", region0="silicon", region1="oxide", name="si_ox"
    )
    d.finalize_mesh(mesh=mesh)
    d.create_device(mesh=mesh, device=device)

    for region, eps_r in (("silicon", eps_r_si), ("oxide", eps_r_ox)):
        d.set_parameter(
            device=device, region=region, name="Permittivity", value=eps_r * EPS0_F_PER_CM
        )
        CreateSolution(device, region, "Potential")
        efield = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
        CreateEdgeModel(device, region, "ElectricField", efield)
        CreateEdgeModelDerivatives(device, region, "ElectricField", efield, "Potential")
        flux = "Permittivity*ElectricField"
        CreateEdgeModel(device, region, "PotentialEdgeFlux", flux)
        CreateEdgeModelDerivatives(device, region, "PotentialEdgeFlux", flux, "Potential")
        d.equation(
            device=device,
            region=region,
            name="PotentialEquation",
            variable_name="Potential",
            edge_model="PotentialEdgeFlux",
            variable_update="default",
        )
    for contact in ("body", "gate"):
        CreateContactNodeModel(device, contact, f"{contact}_bc", f"Potential - {contact}_bias")
        CreateContactNodeModel(device, contact, f"{contact}_bc:Potential", "1")
        d.contact_equation(
            device=device,
            contact=contact,
            name="PotentialEquation",
            node_model=f"{contact}_bc",
            edge_charge_model="PotentialEdgeFlux",
        )
        d.set_parameter(device=device, name=f"{contact}_bias", value=0.0)
    name = CreateContinuousInterfaceModel(device, "si_ox", "Potential")
    d.interface_equation(
        device=device,
        interface="si_ox",
        name="PotentialEquation",
        interface_model=name,
        type="continuous",
    )
    d.set_parameter(device=device, name="gate_bias", value=bias_v)
    d.solve(type="dc", absolute_error=1.0, relative_error=1e-10, maximum_iterations=30)

    q_gate = d.get_contact_charge(device=device, contact="gate", equation="PotentialEquation")
    q_body = d.get_contact_charge(device=device, contact="body", equation="PotentialEquation")
    c_sim = abs(q_gate) / bias_v
    inv = t_ox_cm / (eps_r_ox * EPS0_F_PER_CM) + t_si_cm / (eps_r_si * EPS0_F_PER_CM)
    c_analytic = width_cm / inv
    return {
        "devsim_version": str(d.__version__),
        "gate_charge_C_per_cm": q_gate,
        "body_charge_C_per_cm": q_body,
        "capacitance_F_per_cm": c_sim,
        "analytic_F_per_cm": c_analytic,
        "rel_error": abs(c_sim - c_analytic) / c_analytic,
    }
