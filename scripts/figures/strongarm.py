"""Figure 9: StrongARM schematic, baseline versus VTrim. Names follow the netlist (MN0-MP10)."""

from __future__ import annotations

import common as c
from matplotlib.axes import Axes
from matplotlib.patches import Circle

RAIL_Y = 11.6


def wire(ax: Axes, pts: list[tuple[float, float]]) -> None:
    ax.plot(
        [p[0] for p in pts],
        [p[1] for p in pts],
        color=c.COL["text"],
        lw=1.3,
        zorder=3,
        solid_capstyle="round",
    )


def mos(
    ax: Axes,
    x: float,
    y: float,
    name: str,
    kind: str,
    gate: str,
    *,
    gate_side: int = -1,
    trim: bool = False,
) -> None:
    """Vertical MOS symbol centered at (x, y); drain on top for n, on the bottom for p."""
    h = 0.55
    wire(ax, [(x, y - h), (x, y + h)])  # channel
    ax.plot([x + gate_side * -0.0, x], [y, y], alpha=0)
    gx = x + gate_side * 0.28
    wire(ax, [(gx, y - h + 0.1), (gx, y + h - 0.1)])  # gate plate
    gl = x + gate_side * 0.9
    wire(ax, [(gx, y), (gl, y)])
    if kind == "p":
        ax.add_patch(
            Circle((gx + gate_side * 0.1, y), 0.1, fc="white", ec=c.COL["text"], lw=1.0, zorder=5)
        )
    wire(ax, [(x, y + h), (x, y + h + 0.35)])
    wire(ax, [(x, y - h), (x, y - h - 0.35)])
    ha = "right" if gate_side < 0 else "left"
    ax.text(
        gl + gate_side * 0.1, y + 0.05, gate, fontsize=11, ha=ha, va="center", color=c.COL["muted"]
    )
    ax.text(
        x - gate_side * 0.3,
        y + 0.85,
        name,
        fontsize=11,
        fontweight="bold",
        ha="left" if gate_side < 0 else "right",
        va="center",
    )
    if trim:
        # HZO wall then trim metal, touching the channel line on the side away from the gate
        d = -gate_side
        c.rect(ax, x + (0.04 if d > 0 else -0.44), y - h, 0.40, 2 * h, c.COL["hzo"], z=4, lw=0.5)
        c.rect(ax, x + (0.44 if d > 0 else -0.74), y - h, 0.30, 2 * h, c.COL["trim"], z=4, lw=0.5)
        px = x + d * 0.24
        c.arrow(ax, (px + d * 0.12, y), (px - d * 0.12, y), lw=1.2, ms=6, z=9)


def panel(ax: Axes, x0: float, vtrim: bool) -> None:
    xl, xr = x0 + 4.8, x0 + 10.2
    cx = (xl + xr) / 2
    ax.plot([x0 - 2.6, x0 + 17.6], [RAIL_Y, RAIL_Y], color=c.COL["text"], lw=2.0)
    ax.text(cx - 0.6, RAIL_Y + 0.3, "VDD", fontsize=11, fontweight="bold")
    # PMOS latch (MP5, MP6): gates are the opposite output, source at VDD
    for x, nm, g, side in ((xl, "MP5", "outp", -1), (xr, "MP6", "outn", 1)):
        mos(ax, x, 9.8, nm, "p", g, gate_side=side)
        wire(ax, [(x, 9.8 + 0.9), (x, RAIL_Y)])
    # precharge MP7/MP8 on the outputs, MP9/MP10 on the n1/n2 nodes
    xp7, xp8 = x0 + 1.8, x0 + 13.2
    for x, nm, side in ((xp7, "MP7", -1), (xp8, "MP8", 1)):
        mos(ax, x, 9.8, nm, "p", "clk", gate_side=side)
        wire(ax, [(x, 9.8 + 0.9), (x, RAIL_Y)])
    wire(ax, [(xp7, 8.9), (xp7, 8.3), (xl, 8.3)])
    wire(ax, [(xp8, 8.9), (xp8, 8.3), (xr, 8.3)])
    for x, nm, side, xn in ((x0 - 1.8, "MP9", -1, xl), (x0 + 16.8, "MP10", 1, xr)):
        mos(ax, x, 7.2, nm, "p", "clk", gate_side=side)
        wire(ax, [(x, 7.2 + 0.9), (x, RAIL_Y)])
        wire(ax, [(x, 6.3), (x, 5.2), (xn, 5.2)])
    # NMOS latch MN3/MN4, input pair MN1/MN2, tail MN0
    mos(ax, xl, 6.5, "MN3", "n", "outp", gate_side=-1)
    mos(ax, xr, 6.5, "MN4", "n", "outn", gate_side=1)
    wire(ax, [(xl, 8.9), (xl, 7.4)])
    wire(ax, [(xr, 8.9), (xr, 7.4)])
    ax.text(xl + 0.25, 8.45, "outn", fontsize=11, color=c.COL["muted"])
    ax.text(xr - 0.25, 8.45, "outp", fontsize=11, color=c.COL["muted"], ha="right")
    wire(ax, [(xl, 5.6), (xl, 4.9)])
    wire(ax, [(xr, 5.6), (xr, 4.9)])
    ax.text(xl + 0.3, 5.6, "n1", fontsize=11, color=c.COL["muted"])
    ax.text(xr - 0.3, 5.6, "n2", fontsize=11, color=c.COL["muted"], ha="right")
    mos(ax, xl, 4.0, "MN1", "n", "inp", gate_side=-1, trim=vtrim)
    mos(ax, xr, 4.0, "MN2", "n", "inn", gate_side=1, trim=vtrim)
    wire(ax, [(xl, 3.1), (xl, 2.5), (xr, 2.5), (xr, 3.1)])
    ax.text(cx, 2.8, "tail", fontsize=11, color=c.COL["muted"], ha="center")
    wire(ax, [(cx, 2.5), (cx, 2.0)])
    mos(ax, cx, 1.1, "MN0", "n", "clk", gate_side=-1)
    wire(ax, [(cx, 0.2), (cx, -0.2)])
    ax.plot([cx - 0.5, cx + 0.5], [-0.2, -0.2], color=c.COL["text"], lw=1.6)
    ax.plot([cx - 0.3, cx + 0.3], [-0.4, -0.4], color=c.COL["text"], lw=1.6)


def build() -> None:
    fig, ax = c.new_fig(21.5, 9.4)
    ax.set_xlim(-3, 50)
    ax.set_ylim(-4.6, 15.2)
    ax.text(
        -2.5,
        14.6,
        "StrongARM sense amplifier: baseline and VTrim",
        fontsize=15,
        fontweight="bold",
        va="center",
    )
    ax.text(
        -2.5,
        13.7,
        "Device names follow the F0 netlist; topology and sizing are assumed pending H-08",
        fontsize=11,
        color=c.COL["muted"],
        va="center",
    )
    panel(ax, 4.5, vtrim=False)
    panel(ax, 29.0, vtrim=True)
    ax.text(2.0, 12.5, "Baseline (no trim)", fontsize=13, fontweight="bold")
    ax.text(26.5, 12.5, "VTrim: trim walls on the input pair", fontsize=13, fontweight="bold")
    ax.text(
        -2.5,
        -2.0,
        "Illustrative: which devices are trimmed is unresolved (H-08).",
        fontsize=11,
        fontweight="bold",
        color=c.COL["arrow"],
    )
    ax.text(
        -2.5,
        -3.3,
        "Input pair MN1/MN2 shown with a trim wall each; the latch devices could also be "
        "candidates. Net labels stand in for the cross-coupled wiring. Not a layout.",
        fontsize=11,
        color=c.COL["muted"],
        va="center",
    )
    c.legend(
        ax,
        [
            ("HZO trim wall", c.COL["hzo"], None),
            ("Trim electrode", c.COL["trim"], None),
            ("P (illustrative)", c.COL["arrow"], None),
        ],
        loc="lower right",
        anchor=(1.0, 0.0),
        fs=11,
        title=c.COLOR_NOTE,
    )
    c.add_caption(fig, c.caption_for("circuit"), fs=11)
    c.save(fig, "methodology/strongarm_baseline_vs_vtrim")


if __name__ == "__main__":
    build()
