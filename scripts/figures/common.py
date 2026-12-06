"""Shared drawing helpers for the conceptual VTrim figures.

Everything here is a schematic. Dimensions are arbitrary drawing units, there are no scale
bars, and no number drawn by these helpers is a simulation result. Colors are visualization
conventions only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["svg.hashsalt"] = "vtrim-figures-v1"  # deterministic SVG ids

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch, Rectangle  # noqa: E402

FIG_ROOT = Path(__file__).resolve().parents[2] / "docs" / "figures"

COL = {
    "nmos": "#3b78c4",
    "pmos": "#ef8a2d",
    "hzo": "#8a5cc2",
    "gate": "#9aa0a6",
    "gate_dielectric": "#bfeef2",
    "isolation": "#dcdcdc",
    "trim": "#4a4f55",
    "arrow": "#d6204a",
    "highlight": "#ffd84d",
    "text": "#1d2127",
    "muted": "#5c636b",
    "planned": "#8a8f96",
}

DEVICE_CAPTION = (
    "Conceptual proposed VTrim device architecture. Not to scale. Final geometry and "
    "physical feasibility remain subject to simulation and validation."
)

COLOR_NOTE = "Colors are visualization conventions only."


def caption_for(kind: str) -> str:
    """Caption text; non-device diagrams use adapted wording."""
    if kind == "device":
        return DEVICE_CAPTION
    what = {
        "method": "Conceptual illustration of the proposed VTrim mechanism",
        "arch": "Conceptual proposed VTrim simulation architecture",
        "circuit": "Conceptual illustration of the proposed VTrim sense-amplifier use",
    }[kind]
    return (
        f"{what}. Not to scale; no numerical results are shown. Details remain subject to "
        "simulation and validation."
    )


def new_fig(w: float, h: float) -> tuple[Figure, Axes]:
    fig = plt.figure(figsize=(w, h), facecolor="white")
    ax = fig.add_axes((0, 0.05, 1, 0.95))
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def add_caption(fig: Figure, text: str, fs: float = 8) -> None:
    fig.text(
        0.5,
        0.012,
        text,
        ha="center",
        va="bottom",
        fontsize=fs,
        color=COL["muted"],
        style="italic",
        wrap=True,
    )


def save(fig: Figure, rel: str) -> None:
    """Write SVG, PNG (200 dpi) and PDF next to docs/figures/<rel>."""
    base = FIG_ROOT / rel
    base.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("svg", "png", "pdf"):
        meta = {"svg": {"Date": None}, "pdf": {"CreationDate": None}, "png": None}[ext]
        fig.savefig(base.with_suffix(f".{ext}"), dpi=200, facecolor="white", metadata=meta)
    plt.close(fig)
    print(f"wrote {base}.{{svg,png,pdf}}")


def rect(
    ax: Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    color: str,
    *,
    z: int = 2,
    hatch: str | None = None,
    ec: str = "#333333",
    lw: float = 0.6,
    alpha: float = 1.0,
    **kw: Any,
) -> Rectangle:
    p = Rectangle(
        (x, y),
        w,
        h,
        facecolor=color,
        edgecolor=ec,
        linewidth=lw,
        zorder=z,
        hatch=hatch,
        alpha=alpha,
        **kw,
    )
    ax.add_patch(p)
    return p


def arrow(
    ax: Axes,
    p0: tuple[float, float],
    p1: tuple[float, float],
    *,
    color: str = "",
    lw: float = 1.6,
    style: str = "-|>",
    ls: str = "-",
    z: int = 9,
    rad: float = 0.0,
    ms: float = 11,
) -> FancyArrowPatch:
    a = FancyArrowPatch(
        p0,
        p1,
        arrowstyle=style,
        mutation_scale=ms,
        linewidth=lw,
        color=color or COL["arrow"],
        linestyle=ls,
        zorder=z,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=0,
        shrinkB=0,
    )
    ax.add_patch(a)
    return a


def label(
    ax: Axes,
    xy: tuple[float, float],
    text: str,
    *,
    to: tuple[float, float] | None = None,
    ha: str = "left",
    va: str = "center",
    fs: float = 9,
    color: str = "",
    weight: str = "normal",
    z: int = 10,
    lz: int = 8,
) -> None:
    ax.text(
        xy[0],
        xy[1],
        text,
        ha=ha,
        va=va,
        fontsize=fs,
        color=color or COL["text"],
        fontweight=weight,
        zorder=z,
    )
    if to is not None:
        ax.add_line(Line2D([xy[0], to[0]], [xy[1], to[1]], color=COL["muted"], lw=0.7, zorder=lz))


# Cross-section drawing units (arbitrary, not to scale).
W, T, OX, M, ISO, SEP, FILM, TM = 10.0, 3.2, 0.9, 1.6, 3.2, 0.9, 1.8, 1.8


def draw_xsec(
    ax: Axes,
    variant: str,
    ox: float = 0.0,
    oy: float = 0.0,
    *,
    upper: str = "n",
    sheet_hatch: bool = False,
) -> dict[str, Any]:
    """Draw the B0, B1 or V1 cross-section following device.geometry.cross_section_regions.

    One sheet per tier (illustrative), n over p (illustrative; stacking order unresolved,
    H-08). B0: four-sided gate. B1: passive SiO2 wall. V1: separation, HZO, trim metal.
    """
    env = OX + M
    lower = "p" if upper == "n" else "n"
    lower_top = T + env
    upper_bottom = lower_top + ISO + env
    gate_right = W + OX if variant == "B0" else W
    info: dict[str, Any] = {"tiers": {}}
    # inter-tier isolation (spans the full stack width, as in the builder)
    right = W + (OX + M if variant == "B0" else SEP + FILM + TM)
    rect(ax, ox - env, oy + lower_top, right + env, ISO, COL["isolation"], z=1)
    info["isolation"] = (ox - env, oy + lower_top, right + env, ISO)
    for tier, y0 in ((lower, 0.0), (upper, upper_bottom)):
        y0 += oy
        c = COL["nmos"] if tier == "n" else COL["pmos"]
        # gate dielectric: left, bottom, top (and right for B0)
        rect(ax, ox - OX, y0, OX, T, COL["gate_dielectric"])
        rect(ax, ox - OX, y0 - OX, gate_right + OX, OX, COL["gate_dielectric"])
        rect(ax, ox - OX, y0 + T, gate_right + OX, OX, COL["gate_dielectric"])
        # logic gate metal: left, bottom, top (and right for B0)
        rect(ax, ox - env, y0 - env, M, T + 2 * env, COL["gate"])
        rect(ax, ox - OX, y0 - env, gate_right + OX, M, COL["gate"])
        rect(ax, ox - OX, y0 + T + OX, gate_right + OX, M, COL["gate"])
        if variant == "B0":
            rect(ax, ox + W, y0, OX, T, COL["gate_dielectric"])
            rect(ax, ox + W + OX, y0 - env, M, T + 2 * env, COL["gate"])
        rect(ax, ox, y0, W, T, c, z=3, hatch="..." if sheet_hatch else None)
        wall: dict[str, tuple[float, float, float, float]] = {}
        if variant == "B1":
            rect(ax, ox + W, y0, SEP + FILM + TM, T, COL["isolation"], hatch="///", z=3)
            wall["passive"] = (ox + W, y0, SEP + FILM + TM, T)
        elif variant == "V1":
            rect(ax, ox + W, y0, SEP, T, COL["isolation"], z=3)
            rect(ax, ox + W + SEP, y0, FILM, T, COL["hzo"], z=3)
            rect(ax, ox + W + SEP + FILM, y0, TM, T, COL["trim"], z=3)
            wall = {
                "sep": (ox + W, y0, SEP, T),
                "hzo": (ox + W + SEP, y0, FILM, T),
                "trim": (ox + W + SEP + FILM, y0, TM, T),
            }
        info["tiers"][tier] = {"y0": y0, "channel": (ox, y0, W, T), "wall": wall}
    info["right"] = ox + right
    info["left"] = ox - env
    info["top"] = oy + upper_bottom + T + env
    info["bottom"] = oy - env
    return info


def legend(
    ax: Axes,
    items: list[tuple[str, str, str | None]],
    *,
    loc: str,
    anchor: tuple[float, float],
    ncol: int = 1,
    fs: float = 8,
    title: str | None = None,
) -> None:
    handles = [
        Patch(facecolor=c, edgecolor="#333333", linewidth=0.6, hatch=h, label=t)
        for t, c, h in items
    ]
    lg = ax.legend(
        handles=handles,
        loc=loc,
        bbox_to_anchor=anchor,
        ncol=ncol,
        fontsize=fs,
        frameon=True,
        title=title,
        title_fontsize=fs,
        framealpha=1.0,
        edgecolor="#bbbbbb",
    )
    lg.set_zorder(20)
    ax.add_artist(lg)


DEVICE_LEGEND: list[tuple[str, str, str | None]] = [
    ("NMOS channel", COL["nmos"], None),
    ("PMOS channel", COL["pmos"], None),
    ("HZO (ferroelectric)", COL["hzo"], None),
    ("Logic gate", COL["gate"], None),
    ("Gate dielectric", COL["gate_dielectric"], None),
    ("Isolation / separation", COL["isolation"], None),
    ("Trim electrode", COL["trim"], None),
]


def draw_sd_inset(ax: Axes, x: float, y: float, *, text: bool = True) -> None:
    """Small oblique prism: transport (S to D) runs along z, out of the cross-section plane."""
    fw, fh, dx, dy = 5.0, 3.4, 5.5, 3.2
    face = "#eef1f4"
    ax.add_patch(
        plt.Polygon(
            [(x, y + fh), (x + fw, y + fh), (x + fw + dx, y + fh + dy), (x + dx, y + fh + dy)],
            fc="#e3e7eb",
            ec="#555555",
            lw=0.7,
            zorder=2,
        )
    )
    ax.add_patch(
        plt.Polygon(
            [(x + fw, y), (x + fw + dx, y + dy), (x + fw + dx, y + fh + dy), (x + fw, y + fh)],
            fc="#d5dae0",
            ec="#555555",
            lw=0.7,
            zorder=2,
        )
    )
    ax.add_patch(Rectangle((x, y), fw, fh, fc=face, ec="#555555", lw=0.9, ls="--", zorder=3))
    ax.text(
        x + 1.4,
        y + fh - 0.7,
        "plane",
        ha="center",
        va="center",
        fontsize=7,
        color=COL["muted"],
        zorder=4,
    )
    arrow(ax, (x + 0.6 + dx, y + 0.5 + dy), (x + 0.6, y + 0.5), color=COL["text"], lw=1.2, ms=9)
    ax.text(x + fw + dx + 0.6, y + dy + 0.3, "S", fontsize=9, fontweight="bold", va="center")
    ax.text(x - 0.5, y + 0.1, "D", fontsize=9, fontweight="bold", va="center", ha="right")
    if text:
        ax.text(
            x + 1.0,
            y - 1.0,
            "S to D transport along z\n(out of the cross-section plane)",
            fontsize=7.5,
            va="top",
            ha="left",
            color=COL["text"],
        )


def box(
    ax: Axes,
    cx: float,
    cy: float,
    w: float,
    h: float,
    text: str,
    *,
    planned: bool = True,
    fc: str = "#ffffff",
    fs: float = 8.5,
    weight: str = "normal",
    z: int = 4,
) -> None:
    """Rounded box centered at (cx, cy); dashed outline means planned, solid means implemented."""
    from matplotlib.patches import FancyBboxPatch

    ax.add_patch(
        FancyBboxPatch(
            (cx - w / 2, cy - h / 2),
            w,
            h,
            boxstyle="round,pad=0,rounding_size=0.18",
            fc=fc,
            ec=COL["text"] if not planned else COL["planned"],
            lw=1.8 if not planned else 1.3,
            ls="--" if planned else "-",
            zorder=z,
        )
    )
    ax.text(
        cx,
        cy,
        text,
        ha="center",
        va="center",
        fontsize=fs,
        color=COL["text"],
        fontweight=weight,
        zorder=z + 1,
        linespacing=1.15,
    )


def poly_arrow(
    ax: Axes,
    pts: list[tuple[float, float]],
    *,
    planned: bool = True,
    color: str = "",
    lw: float = 1.5,
) -> None:
    """Orthogonal or diagonal polyline with an arrowhead at the last point."""
    col = color or (COL["planned"] if planned else COL["text"])
    ls = (0, (4, 3)) if planned else "-"
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if len(pts) > 2:
        ax.add_line(Line2D(xs[:-1], ys[:-1], color=col, lw=lw, ls=ls, zorder=3))
    a = FancyArrowPatch(
        pts[-2],
        pts[-1],
        arrowstyle="-|>",
        mutation_scale=11,
        linewidth=lw,
        color=col,
        linestyle=ls,
        zorder=3,
        shrinkA=0,
        shrinkB=0,
    )
    ax.add_patch(a)
