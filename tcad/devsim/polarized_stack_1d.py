"""F0 DEVSIM fixture for both bound-charge interfaces of a fixed-P film."""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import ModuleType
from typing import Literal
from uuid import uuid4

# Assumed geometry from the two-layer F1 fixture in tests/physics/test_polarization.py.
# Split its 3 nm unpolarized dielectric equally across both sides of the film.
THICKNESSES_M = (1.5e-9, 2e-9, 1.5e-9)
PERMITTIVITIES_F_PER_M = (5e-11, 3e-10, 5e-11)
REGIONS = ("left_dielectric", "film", "right_dielectric")
TAGS = ("left_plate", "left_film_face", "right_film_face", "right_plate")
M_TO_CM = 100.0
CM2_PER_M2 = M_TO_CM**2


@dataclass(frozen=True)
class LayerSolution:
    x_m: tuple[float, ...]
    potential_V: tuple[float, ...]
    electric_field_V_per_m: tuple[float, ...]
    displacement_C_per_m2: tuple[float, ...]


@dataclass(frozen=True)
class StackSolution:
    layers: tuple[LayerSolution, ...]
    left_charge_C_per_m2: float
    right_charge_C_per_m2: float
    fidelity: Literal["F0"] = "F0"
    is_fixture: Literal[True] = True
    classification: Literal["assumed"] = "assumed"


def solve_stack(polarization_C_per_m2: float, left_V: float, right_V: float) -> StackSolution:
    """Solve a dielectric/film/dielectric stack with fixed plate potentials in SI.

    Positive P points from the left plate to the right plate. DEVSIM's 1D models
    use cm and unit area in cm². The only polarization term is in the D edge flux.
    """
    if not all(math.isfinite(value) for value in (polarization_C_per_m2, left_V, right_V)):
        raise ValueError("polarization and plate voltages must be finite")

    import devsim as d

    uuid = uuid4().hex
    mesh, device = f"polarized_mesh_{uuid}", f"polarized_device_{uuid}"
    try:
        return _solve_stack(d, mesh, device, polarization_C_per_m2, left_V, right_V)
    finally:
        if device in d.get_device_list():
            d.delete_device(device=device)
        if mesh in d.get_mesh_list():
            d.delete_mesh(mesh=mesh)


def _solve_stack(
    d: ModuleType,
    mesh: str,
    device: str,
    polarization_C_per_m2: float,
    left_V: float,
    right_V: float,
) -> StackSolution:
    from devsim.python_packages.model_create import (
        CreateContactNodeModel,
        CreateContinuousInterfaceModel,
        CreateEdgeModel,
        CreateEdgeModelDerivatives,
        CreateSolution,
    )

    d.create_1d_mesh(mesh=mesh)
    for index, tag in enumerate(TAGS):
        x_cm = sum(THICKNESSES_M[:index]) * M_TO_CM
        d.add_1d_mesh_line(mesh=mesh, pos=x_cm, ps=0.5e-9 * M_TO_CM, tag=tag)
    contacts = ("left_plate", "right_plate")
    for contact in contacts:
        d.add_1d_contact(mesh=mesh, name=contact, tag=contact, material="metal")
    for region, start, end in zip(REGIONS, TAGS[:-1], TAGS[1:], strict=True):
        d.add_1d_region(mesh=mesh, region=region, material="Dielectric", tag1=start, tag2=end)
    for interface in TAGS[1:-1]:
        d.add_1d_interface(mesh=mesh, name=interface, tag=interface)
    d.finalize_mesh(mesh=mesh)
    d.create_device(mesh=mesh, device=device)

    # Shift both plate potentials in this dielectric with no free charge so DEVSIM's
    # relative Newton norm stays well defined even when a plateau lies at 0 V.
    reference_V = (
        1.0
        + max(abs(left_V), abs(right_V))
        + abs(polarization_C_per_m2) * THICKNESSES_M[1] / PERMITTIVITIES_F_PER_M[1]
    )
    polarization = (0.0, polarization_C_per_m2, 0.0)
    for region, eps, pol in zip(REGIONS, PERMITTIVITIES_F_PER_M, polarization, strict=True):
        CreateSolution(device, region, "Potential")
        d.edge_from_node_model(device=device, region=region, node_model="x")
        d.set_parameter(device=device, region=region, name="Permittivity", value=eps / M_TO_CM)
        d.set_parameter(device=device, region=region, name="Polarization", value=pol / CM2_PER_M2)
        CreateEdgeModel(device, region, "XDirection", "(x@n1 - x@n0)*EdgeInverseLength")
        field = "(Potential@n0 - Potential@n1)*EdgeInverseLength"
        CreateEdgeModel(device, region, "ElectricField", field)
        CreateEdgeModelDerivatives(device, region, "ElectricField", field, "Potential")
        flux = "Permittivity*ElectricField + Polarization*XDirection"
        CreateEdgeModel(device, region, "Displacement", flux)
        CreateEdgeModelDerivatives(device, region, "Displacement", flux, "Potential")
        d.equation(
            device=device,
            region=region,
            name="PotentialEquation",
            variable_name="Potential",
            edge_model="Displacement",
            variable_update="default",
        )
    for contact, bias in zip(contacts, (left_V, right_V), strict=True):
        d.set_parameter(device=device, name=f"{contact}_bias", value=bias + reference_V)
        name = f"{contact}_bc"
        CreateContactNodeModel(device, contact, name, f"Potential - {contact}_bias")
        CreateContactNodeModel(device, contact, f"{name}:Potential", "1")
        d.contact_equation(
            device=device,
            contact=contact,
            name="PotentialEquation",
            node_model=name,
            edge_charge_model="Displacement",
        )
    for interface in TAGS[1:-1]:
        name = CreateContinuousInterfaceModel(device, interface, "Potential")
        d.interface_equation(
            device=device,
            interface=interface,
            name="PotentialEquation",
            interface_model=name,
            type="continuous",
        )
    d.solve(type="dc", absolute_error=1e-14, relative_error=1e-12, maximum_iterations=30)

    layers = []
    for region in REGIONS:
        x = d.get_node_model_values(device=device, region=region, name="x")
        potential = d.get_node_model_values(device=device, region=region, name="Potential")
        direction = d.get_edge_model_values(device=device, region=region, name="XDirection")
        field = d.get_edge_model_values(device=device, region=region, name="ElectricField")
        flux = d.get_edge_model_values(device=device, region=region, name="Displacement")
        layers.append(
            LayerSolution(
                tuple(value / M_TO_CM for value in x),
                tuple(value - reference_V for value in potential),
                tuple(value * sign * M_TO_CM for value, sign in zip(field, direction, strict=True)),
                tuple(
                    value * sign * CM2_PER_M2 for value, sign in zip(flux, direction, strict=True)
                ),
            )
        )
    left, right = (
        d.get_contact_charge(device=device, contact=contact, equation="PotentialEquation")
        for contact in contacts
    )
    return StackSolution(tuple(layers), left * CM2_PER_M2, right * CM2_PER_M2)
