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
        gl + gate_side * 0.1, y + 0.05, gate, fontsize=7, ha=ha, va="center", color=c.COL["muted"]
    )
    ax.text(
        x - gate_side * 0.3,
        y + 0.85,
        name,
        fontsize=8.5,
        fontweight="bold",
        ha="left" if gate_side < 0 else "right",
        va="center",
    )
    if trim:
        tx = x - gate_side * 0.55
        c.rect(ax, tx, y - h, 0.28, 2 * h, c.COL["hzo"], z=4, lw=0.5)
        c.rect(
            ax,
            tx + (0.28 if gate_side < 0 else -0.28),
            y - h,
            0.28,
            2 * h,
            c.COL["trim"],
            z=4,
            lw=0.5,
        )
        c.arrow(ax, (tx + 0.22, y + 0.12), (tx + 0.06, y + 0.12), lw=1.2, ms=6, z=9)


def panel(ax: Axes, x0: float, vtrim: bool) -> None:
    ax.plot([x0 - 1.2, x0 + 13.5], [RAIL_Y, RAIL_Y], color=c.COL["text"], lw=2.0)
    ax.text(x0 + 5.7, RAIL_Y + 0.3, "VDD", fontsize=8, fontweight="bold")
    xl, xr = x0 + 3.6, x0 + 8.4
    # PMOS latch (MP5, MP6): gates are the opposite output, source at VDD
    for x, nm, g, side in ((xl, "MP5", "outp", -1), (xr, "MP6", "outn", 1)):
        mos(ax, x, 9.8, nm, "p", g, gate_side=side)
        wire(ax, [(x, 9.8 + 0.9), (x, RAIL_Y)])
    # precharge MP7/MP8 on the outputs, MP9/MP10 on the n1/n2 nodes
    for x, nm, side in ((x0 + 2.0, "MP7", -1), (x0 + 10.0, "MP8", 1)):
        mos(ax, x, 9.8, nm, "p", "clk", gate_side=side)
        wire(ax, [(x, 9.8 + 0.9), (x, RAIL_Y)])
    wire(ax, [(x0 + 2.0, 8.9), (x0 + 2.0, 8.3), (xl, 8.3)])
    wire(ax, [(x0 + 10.0, 8.9), (x0 + 10.0, 8.3), (xr, 8.3)])
    for x, nm, side, xn in ((x0 - 0.6, "MP9", -1, xl), (x0 + 12.6, "MP10", 1, xr)):
        mos(ax, x, 7.2, nm, "p", "clk", gate_side=side)
        wire(ax, [(x, 7.2 + 0.9), (x, RAIL_Y)])
        wire(ax, [(x, 6.3), (x, 5.2), (xn, 5.2)])
    # NMOS latch MN3/MN4, input pair MN1/MN2, tail MN0
    mos(ax, xl, 6.5, "MN3", "n", "outp", gate_side=-1)
    mos(ax, xr, 6.5, "MN4", "n", "outn", gate_side=1)
    wire(ax, [(xl, 8.9), (xl, 7.4)])
    wire(ax, [(xr, 8.9), (xr, 7.4)])
    ax.text(xl + 0.2, 8.55, "outn", fontsize=7.5, color=c.COL["muted"])
    ax.text(xr - 0.2, 8.55, "outp", fontsize=7.5, color=c.COL["muted"], ha="right")
    wire(ax, [(xl, 5.6), (xl, 4.9)])
    wire(ax, [(xr, 5.6), (xr, 4.9)])
    ax.text(xl + 0.25, 5.25, "n1", fontsize=7.5, color=c.COL["muted"])
    ax.text(xr - 0.25, 5.25, "n2", fontsize=7.5, color=c.COL["muted"], ha="right")
    mos(ax, xl, 4.0, "MN1", "n", "inp", gate_side=-1, trim=vtrim)
    mos(ax, xr, 4.0, "MN2", "n", "inn", gate_side=1, trim=vtrim)
    wire(ax, [(xl, 3.1), (xl, 2.5), (xr, 2.5), (xr, 3.1)])
    ax.text(x0 + 6.0, 2.75, "tail", fontsize=7.5, color=c.COL["muted"], ha="center")
    wire(ax, [(x0 + 6.0, 2.5), (x0 + 6.0, 2.0)])
    mos(ax, x0 + 6.0, 1.1, "MN0", "n", "clk", gate_side=-1)
    wire(ax, [(x0 + 6.0, 0.2), (x0 + 6.0, -0.2)])
    ax.plot([x0 + 5.5, x0 + 6.5], [-0.2, -0.2], color=c.COL["text"], lw=1.6)
    ax.plot([x0 + 5.7, x0 + 6.3], [-0.4, -0.4], color=c.COL["text"], lw=1.6)


def build() -> None:
    fig, ax = c.new_fig(15, 7.6)
    ax.set_xlim(-2, 36.5)
    ax.set_ylim(-3.2, 14.6)
    ax.text(
        -1.5,
        14.0,
        "StrongARM sense amplifier: baseline and VTrim",
        fontsize=13,
        fontweight="bold",
        va="center",
    )
    ax.text(
        -1.5,
        13.2,
        "Device names follow the F0 netlist; topology and sizing are assumed pending H-08",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
    )
    panel(ax, 2.5, vtrim=False)
    panel(ax, 20.5, vtrim=True)
    ax.text(1.3, 12.3, "Baseline (no trim)", fontsize=10.5, fontweight="bold")
    ax.text(19.3, 12.3, "VTrim: trim walls on the input pair", fontsize=10.5, fontweight="bold")
    ax.text(
        -1.5,
        -1.6,
        "Illustrative: which devices are trimmed is unresolved (H-08).",
        fontsize=9,
        fontweight="bold",
        color=c.COL["arrow"],
    )
    ax.text(
        -1.5,
        -2.3,
        "Input pair MN1/MN2 shown with a trim wall each; the latch devices could "
        "also be candidates. Net labels stand in for the cross-coupled wiring. Not a layout.",
        fontsize=8,
        color=c.COL["muted"],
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
        fs=7.5,
        title=c.COLOR_NOTE,
    )
    c.add_caption(fig, c.caption_for("circuit"))
    c.save(fig, "methodology/strongarm_baseline_vs_vtrim")


if __name__ == "__main__":
    build()
