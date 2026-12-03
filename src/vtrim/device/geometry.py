"""Rectangular CFET cross-sections with one sheet per tier and explicit dimensions."""

from __future__ import annotations

from dataclasses import dataclass, fields
from math import isfinite
from typing import Literal

Tier = Literal["n", "p"]


def _require_positive_dimensions(instance: CrossSectionDimensions | TrimWall) -> None:
    for field in fields(instance):
        value: float = getattr(instance, field.name)
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{field.name} must be finite and positive")


@dataclass(frozen=True)
class CrossSectionDimensions:
    """Sheet and gate dimensions in metres. Isolation separates the gate envelopes."""

    width_m: float
    sheet_thickness_m: float
    gate_dielectric_m: float
    metal_thickness_m: float
    tier_isolation_m: float
    padding_m: float

    def __post_init__(self) -> None:
        _require_positive_dimensions(self)


@dataclass(frozen=True)
class TrimWall:
    """Channel-facing isolation and film thickness for the B1/V1 wall footprint."""

    separation_m: float
    film_m: float

    def __post_init__(self) -> None:
        _require_positive_dimensions(self)


@dataclass(frozen=True)
class RegionRectangle:
    name: str
    material: str
    x0_m: float
    x1_m: float
    y0_m: float
    y1_m: float
    terminal: str | None = None


def cross_section_regions(
    device_id: str,
    dimensions: CrossSectionDimensions,
    *,
    upper_tier: Tier,
    wall: TrimWall | None,
) -> tuple[RegionRectangle, ...]:
    """Build B0 (four-sided), B1 (passive wall) or V1 (segmented trim) regions."""
    if device_id not in {"B0", "B1", "V1"}:
        raise ValueError(f"unsupported cross-section variant {device_id!r}")
    if upper_tier not in {"n", "p"}:
        raise ValueError("upper_tier must be 'n' or 'p'")
    if device_id == "B0" and wall is not None:
        raise ValueError("B0 does not have a trim wall")
    if device_id != "B0" and wall is None:
        raise ValueError(f"{device_id} requires explicit wall dimensions")

    d = dimensions
    width, oxide, metal = d.width_m, d.gate_dielectric_m, d.metal_thickness_m
    envelope = oxide + metal
    lower_tier = "p" if upper_tier == "n" else "n"
    lower_top = d.sheet_thickness_m + envelope
    upper_bottom = lower_top + d.tier_isolation_m + envelope
    gate_right = width + oxide if wall is None else width
    rectangles: list[RegionRectangle] = []
    for tier, y0 in ((lower_tier, 0.0), (upper_tier, upper_bottom)):
        y1 = y0 + d.sheet_thickness_m
        rectangles.extend(
            (
                RegionRectangle(f"channel_{tier}", "si", 0.0, width, y0, y1),
                RegionRectangle(f"oxide_left_{tier}", "hfo2", -oxide, 0.0, y0, y1),
                RegionRectangle(f"oxide_bottom_{tier}", "hfo2", -oxide, gate_right, y0 - oxide, y0),
                RegionRectangle(f"oxide_top_{tier}", "hfo2", -oxide, gate_right, y1, y1 + oxide),
                RegionRectangle(
                    "logic_gate",
                    "logic_metal",
                    -envelope,
                    -oxide,
                    y0 - envelope,
                    y1 + envelope,
                    "logic_gate",
                ),
                RegionRectangle(
                    "logic_gate",
                    "logic_metal",
                    -oxide,
                    gate_right,
                    y0 - envelope,
                    y0 - oxide,
                    "logic_gate",
                ),
                RegionRectangle(
                    "logic_gate",
                    "logic_metal",
                    -oxide,
                    gate_right,
                    y1 + oxide,
                    y1 + envelope,
                    "logic_gate",
                ),
            )
        )
        if wall is None:
            rectangles.extend(
                (
                    RegionRectangle(f"oxide_right_{tier}", "hfo2", width, gate_right, y0, y1),
                    RegionRectangle(
                        "logic_gate",
                        "logic_metal",
                        gate_right,
                        width + envelope,
                        y0 - envelope,
                        y1 + envelope,
                        "logic_gate",
                    ),
                )
            )
        else:
            film_start = width + wall.separation_m
            film_end = film_start + wall.film_m
            wall_end = film_end + metal
            if device_id == "B1":
                rectangles.append(
                    RegionRectangle(
                        f"passive_wall_{tier}",
                        "sio2",
                        width,
                        wall_end,
                        y0,
                        y1,
                    )
                )
            else:
                trim = f"trim_{tier}"
                rectangles.extend(
                    (
                        RegionRectangle(
                            f"trim_separation_{tier}", "sio2", width, film_start, y0, y1
                        ),
                        RegionRectangle(f"hzo_{tier}", "hzo", film_start, film_end, y0, y1),
                        RegionRectangle(trim, "trim_metal", film_end, wall_end, y0, y1, trim),
                    )
                )

    right = max(rectangle.x1_m for rectangle in rectangles)
    rectangles.append(
        RegionRectangle(
            "tier_isolation",
            "sio2",
            -envelope,
            right,
            lower_top,
            upper_bottom - envelope,
        )
    )
    return tuple(rectangles)
