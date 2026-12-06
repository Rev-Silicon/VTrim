"""Figure 5: conceptual exploded axonometric view of the V1 stack. Polygons only."""

from __future__ import annotations

from dataclasses import dataclass

import common as c
from matplotlib.axes import Axes
from matplotlib.colors import to_rgb
from matplotlib.patches import Polygon

A, B = 0.55, 0.32  # oblique projection: z runs up and to the right on the page


def proj(x: float, y: float, z: float) -> tuple[float, float]:
    return (x + A * z, y + B * z)


def shade(color: str, f: float) -> tuple[float, float, float]:
    r, g, b = to_rgb(color)
    if f > 1:
        return (r + (1 - r) * (f - 1), g + (1 - g) * (f - 1), b + (1 - b) * (f - 1))
    return (r * f, g * f, b * f)


@dataclass
class Prism:
    x0: float
    x1: float
    y0: float
    y1: float
    z0: float
    z1: float
    color: str
    name: str = ""


def draw_prism(ax: Axes, p: Prism, z: int) -> None:
    faces = [
        ([(p.x0, p.y0, p.z0), (p.x1, p.y0, p.z0), (p.x1, p.y1, p.z0), (p.x0, p.y1, p.z0)], 1.0),
        ([(p.x0, p.y1, p.z0), (p.x1, p.y1, p.z0), (p.x1, p.y1, p.z1), (p.x0, p.y1, p.z1)], 1.25),
        ([(p.x1, p.y0, p.z0), (p.x1, p.y0, p.z1), (p.x1, p.y1, p.z1), (p.x1, p.y1, p.z0)], 0.78),
    ]
    for pts, f in faces:
        ax.add_patch(
            Polygon(
                [proj(*q) for q in pts],
                closed=True,
                fc=shade(p.color, f),
                ec="#333333",
                lw=0.5,
                zorder=z,
            )
        )


def tier(y0: float, color: str, name: str) -> list[Prism]:
    t, d, g, gap = 1.6, 0.4, 0.9, 0.9
    zg0, zg1 = 5.0, 11.0
    out = [Prism(0, 6, y0, y0 + t, 0, 16, color, f"{name}-channel")]
    out.append(Prism(-d, 6, y0 + t, y0 + t + d, zg0, zg1, c.COL["gate_dielectric"], "diel"))
    out.append(Prism(-d, 6, y0 - d, y0, zg0, zg1, c.COL["gate_dielectric"], "diel"))
    out.append(Prism(-d, 0, y0, y0 + t, zg0, zg1, c.COL["gate_dielectric"], "diel"))
    gy = y0 + t + d + gap
    out.append(Prism(-d - gap - g, 6, gy, gy + g, zg0, zg1, c.COL["gate"], "gate"))
    out.append(
        Prism(-d - gap - g, 6, y0 - d - gap - g, y0 - d - gap, zg0, zg1, c.COL["gate"], "gate")
    )
    out.append(
        Prism(-d - gap - g, -d - gap, y0 - d - gap - g, gy + g, zg0, zg1, c.COL["gate"], "gate")
    )
    out.append(Prism(6.8, 7.6, y0, y0 + t, 4, 12, c.COL["isolation"], "sep"))
    out.append(Prism(8.4, 9.8, y0, y0 + t, 4, 12, c.COL["hzo"], "hzo"))
    out.append(Prism(10.6, 12.0, y0, y0 + t, 4, 12, c.COL["trim"], "trim"))
    return out


def build() -> None:
    fig, ax = c.new_fig(13, 8.6)
    ax.set_xlim(-24, 27)
    ax.set_ylim(-5.5, 29)
    y_p, y_n = 3.0, 15.0
    parts = tier(y_p, c.COL["pmos"], "p") + tier(y_n, c.COL["nmos"], "n")
    parts.append(Prism(-5.0, 12.0, 9.2, 10.4, 3.0, 13.0, c.COL["isolation"], "iso"))
    parts.sort(key=lambda q: (q.y0, q.x0, -q.z0))
    for i, q in enumerate(parts):
        draw_prism(ax, q, 2 + i)

    def pt(q: Prism, fx: float = 0.5, fy: float = 0.5, fz: float = 0.5) -> tuple[float, float]:
        return proj(q.x0 + fx * (q.x1 - q.x0), q.y0 + fy * (q.y1 - q.y0), q.z0 + fz * (q.z1 - q.z0))

    def find(name: str, y_lo: float, y_hi: float) -> Prism:
        return next(q for q in parts if q.name == name and y_lo <= q.y0 <= y_hi)

    n_hzo = find("hzo", 14, 16)
    p_hzo = find("hzo", 2, 4)
    n_trim = find("trim", 14, 16)
    p_trim = find("trim", 2, 4)
    n_gate_l = next(q for q in parts if q.name == "gate" and q.y0 > 10 and q.x1 < 0)
    n_diel = next(q for q in parts if q.name == "diel" and q.y0 > 15)
    iso = find("iso", 9, 10)
    n_sep = find("sep", 14, 16)

    # P arrows (toward the channel) in each HZO film
    for q in (n_hzo, p_hzo):
        x1, y1 = proj(q.x1 - 0.15, (q.y0 + q.y1) / 2, q.z0 + 4.0)
        x0, y0_ = proj(q.x0 + 0.15, (q.y0 + q.y1) / 2, q.z0 + 4.0)
        c.arrow(ax, (x1, y1), (x0, y0_), lw=2.6, ms=13, z=80)

    # terminals
    gx, gy = pt(n_gate_l, 0.0, 0.5, 0.5)
    c.label(
        ax, (-5.5, 20.8), "Logic-gate terminal (common to both tiers)", weight="bold", ha="right"
    )
    ax.plot([-5.5, gx], [20.8, gy], color=c.COL["muted"], lw=0.8, zorder=90)
    for q, nm in ((n_trim, "n"), (p_trim, "p")):
        tx, ty = pt(q, 1.0, 0.5, 0.5)
        ax.plot([tx, tx + 3.2], [ty, ty], color=c.COL["trim"], lw=2.0, zorder=90)
        ax.plot([tx + 3.2], [ty], marker="o", ms=6, color=c.COL["trim"], zorder=91)
        c.label(ax, (tx + 3.6, ty), f"Trim terminal ({nm} tier)", weight="bold")

    # callouts
    c.label(
        ax,
        (-5.5, 25.6),
        "Logic gate (three slabs: wraps three sides)",
        ha="right",
        to=pt(n_gate_l, 0.5, 1.0, 0.5),
    )
    c.label(ax, (-5.5, 23.2), "Gate dielectric", ha="right", to=pt(n_diel, 0.2, 1.0, 0.5))
    c.label(ax, (-5.5, 12.0), "Inter-tier isolation", ha="right", to=pt(iso, 0.1, 0.5, 0.0))
    c.label(ax, (16.0, 27.2), "SiO2 separation", to=pt(n_sep, 0.5, 0.5, 0.0), lz=95)
    c.label(ax, (16.0, 25.6), "HZO wall: P (red arrow)", to=pt(n_hzo, 0.5, 1.0, 0.6), lz=95)
    c.label(ax, (16.0, 24.0), "Trim electrode", to=pt(n_trim, 0.5, 1.0, 0.8))
    ax.text(-23.5, 27.8, "VTrim V1: conceptual exploded view", fontsize=13, fontweight="bold")
    ax.text(
        -23.5,
        26.3,
        "illustrative (stacking order unresolved, H-08); one sheet per tier, illustrative; "
        "pieces separated for clarity, no dimensions",
        fontsize=8,
        color=c.COL["muted"],
    )

    # source to drain direction along the channel axis
    for yc in (y_n + 0.8, y_p + 0.8):
        a0 = proj(3.0, yc, 16.6)
        a1 = proj(3.0, yc, 0.0)
        c.arrow(ax, a0, a1, color=c.COL["text"], lw=1.4, ms=10, z=96)
    sx, sy = proj(6.6, y_n + 0.8, 17.0)
    ax.text(sx, sy + 0.2, "S", fontsize=10, fontweight="bold", zorder=96)
    dx, dy = proj(-0.5, y_n + 0.8, -0.2)
    ax.text(dx, dy, "D", fontsize=10, fontweight="bold", ha="right", zorder=96)
    bn = next(q for q in parts if q.name == "n-channel")
    bp = next(q for q in parts if q.name == "p-channel")
    c.label(
        ax,
        (-5.5, 17.6),
        "n-channel nanosheet (one per tier)",
        ha="right",
        to=pt(bn, 0.3, 1.0, 0.1),
        color=c.COL["nmos"],
        weight="bold",
    )
    c.label(
        ax,
        (-5.5, 7.0),
        "p-channel nanosheet (one per tier)",
        ha="right",
        to=pt(bp, 0.1, 0.5, 0.0),
        color=c.COL["pmos"],
        weight="bold",
    )
    c.label(
        ax,
        (-23.5, -1.0),
        "Black arrows: source to drain (S to D) transport along z,\nout of the cross-section plane",
        fs=8.5,
    )

    items = list(c.DEVICE_LEGEND) + [("P arrow", c.COL["arrow"], None)]
    c.legend(ax, items, loc="lower right", anchor=(1.0, 0.0), ncol=2, fs=7.5, title=c.COLOR_NOTE)
    c.add_caption(fig, c.caption_for("device"))
    c.save(fig, "device/vtrim_exploded")


if __name__ == "__main__":
    build()
