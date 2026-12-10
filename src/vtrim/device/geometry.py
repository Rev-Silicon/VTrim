"""Rectangular CFET cross-sections with one sheet per tier and explicit dimensions."""

from __future__ import annotations

from dataclasses import dataclass, fields
from math import isfinite
from typing import Literal

Tier = Literal["n", "p"]


def _require_positive_dimensions_field(instance: object, name: str) -> None:
    value: float = getattr(instance, name)
    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")


def _require_positive_dimensions(instance: CrossSectionDimensions | TrimWall) -> None:
    for field in fields(instance):
        _require_positive_dimensions_field(instance, field.name)


@dataclass(frozen=True)
class CrossSectionDimensions:
    """Sheet and gate dimensions in metres. Isolation separates the gate envelopes."""

    width_m: float
    sheet_thickness_m: float
    gate_dielectric_m: float
    metal_thickness_m: float
    tier_isolation_m: float
    padding_m: float
    # SiO2 interlayer inside ``gate_dielectric_m`` (adjacent to the channel); the rest is HfO2.
    # 0 keeps the single-layer HfO2 dielectric. ``gate_dielectric_m`` stays the TOTAL thickness.
    gate_interlayer_m: float = 0.0

    def __post_init__(self) -> None:
        for f in fields(self):
            if f.name != "gate_interlayer_m":
                _require_positive_dimensions_field(self, f.name)
        il = self.gate_interlayer_m
        if not isfinite(il) or il < 0 or il >= self.gate_dielectric_m:
            raise ValueError("gate_interlayer_m must be finite, >= 0 and < gate_dielectric_m")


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


def _oxide_layers(
    tier: str, d: CrossSectionDimensions, y0: float, y1: float, gate_right: float, b0: bool
) -> tuple[RegionRectangle, ...]:
    """Left, bottom and top gate dielectric of one sheet; IL (sio2) first when ``il > 0``."""
    ox, il, w = d.gate_dielectric_m, d.gate_interlayer_m, d.width_m
    if il == 0.0:
        return (
            RegionRectangle(f"oxide_left_{tier}", "hfo2", -ox, 0.0, y0, y1),
            RegionRectangle(f"oxide_bottom_{tier}", "hfo2", -ox, gate_right, y0 - ox, y0),
            RegionRectangle(f"oxide_top_{tier}", "hfo2", -ox, gate_right, y1, y1 + ox),
        )
    il_right = w + il if b0 else w  # B0 wraps the right side too (A-064)
    return (
        RegionRectangle(f"oxide_il_left_{tier}", "sio2", -il, 0.0, y0, y1),
        RegionRectangle(f"oxide_il_bottom_{tier}", "sio2", -il, il_right, y0 - il, y0),
        RegionRectangle(f"oxide_il_top_{tier}", "sio2", -il, il_right, y1, y1 + il),
        RegionRectangle(f"oxide_left_{tier}", "hfo2", -ox, -il, y0 - il, y1 + il),
        RegionRectangle(f"oxide_bottom_{tier}", "hfo2", -ox, gate_right, y0 - ox, y0 - il),
        RegionRectangle(f"oxide_top_{tier}", "hfo2", -ox, gate_right, y1 + il, y1 + ox),
    )


def _oxide_right(
    tier: str, d: CrossSectionDimensions, y0: float, y1: float
) -> tuple[RegionRectangle, ...]:
    """B0 right side gate dielectric (IL then HfO2)."""
    ox, il, w = d.gate_dielectric_m, d.gate_interlayer_m, d.width_m
    if il == 0.0:
        return (RegionRectangle(f"oxide_right_{tier}", "hfo2", w, w + ox, y0, y1),)
    return (
        RegionRectangle(f"oxide_il_right_{tier}", "sio2", w, w + il, y0, y1),
        RegionRectangle(f"oxide_right_{tier}", "hfo2", w + il, w + ox, y0 - il, y1 + il),
    )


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
                *_oxide_layers(tier, d, y0, y1, gate_right, wall is None),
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
                    *_oxide_right(tier, d, y0, y1),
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
