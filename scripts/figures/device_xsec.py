"""Figures 2-4: B0, V1 and B0 | B1 | V1 comparison cross-sections. Conceptual only."""

from __future__ import annotations

import common as c
from matplotlib.axes import Axes

SUB = "illustrative (stacking order unresolved, H-08); one sheet per tier, illustrative"
TITLES = {
    "B0": "B0: conventional CFET, four-sided logic gate, no trim",
    "B1": "B1: three-sided gate, passive wall (no ferroelectric)",
    "V1": "V1: three-sided gate, HZO wall, separate n and p trim electrodes",
}


def terminals(ax: Axes, info: dict, variant: str, *, text: bool = True) -> None:
    tiers = info["tiers"]
    gx = info["left"] - 3.2
    ys = [tiers[t]["y0"] + c.T / 2 for t in ("p", "n")]
    for yc in ys:
        ax.plot([info["left"] + c.M / 2, gx], [yc, yc], color=c.COL["text"], lw=1.4, zorder=6)
    ax.plot([gx, gx], ys, color=c.COL["text"], lw=1.4, zorder=6)
    ax.plot([gx], [sum(ys) / 2], marker="o", ms=6, color=c.COL["text"], zorder=7)
    if text:
        ax.text(
            gx - 0.6,
            sum(ys) / 2,
            "Logic-gate\nterminal",
            ha="right",
            va="center",
            fontsize=8.5,
            fontweight="bold",
        )
    if variant == "V1":
        for t in ("n", "p"):
            tx, ty, tw, th = tiers[t]["wall"]["trim"]
            xe = tx + tw + 3.0
            ax.plot([tx + tw, xe], [ty + th / 2] * 2, color=c.COL["trim"], lw=1.4, zorder=6)
            ax.plot([xe], [ty + th / 2], marker="o", ms=6, color=c.COL["trim"], zorder=7)
            if text:
                ax.text(
                    xe + 0.6,
                    ty + th / 2,
                    f"Trim terminal\n({t} tier)",
                    va="center",
                    fontsize=8.5,
                    fontweight="bold",
                )


def channel_labels(ax: Axes, info: dict) -> None:
    for t, d in info["tiers"].items():
        ax.text(
            c.W / 2,
            d["y0"] + c.T / 2,
            f"{t}-channel",
            ha="center",
            va="center",
            fontsize=8.5,
            color="white",
            fontweight="bold",
            zorder=11,
        )


def one(variant: str, rel: str, *, title: str) -> None:
    fig, ax = c.new_fig(10.5, 6.4)
    ax.set_xlim(-22, 34)
    ax.set_ylim(-9.5, 24)
    info = c.draw_xsec(ax, variant, 0.0, 0.0, upper="n")
    channel_labels(ax, info)
    terminals(ax, info, variant)
    top = info["top"]
    iso = info["isolation"]
    c.label(ax, (-8.0, top + 2.4), "Logic gate", ha="right", to=(-c.OX - c.M / 2, top - 2.0))
    c.label(
        ax,
        (-8.0, top - 0.3),
        "Gate dielectric",
        ha="right",
        to=(3.0, info["tiers"]["n"]["y0"] + c.T + c.OX / 2),
    )
    c.label(
        ax,
        (21.0, iso[1] + c.ISO / 2),
        "Inter-tier isolation",
        to=(iso[0] + iso[2], iso[1] + c.ISO / 2),
    )
    wall = info["tiers"]["n"]["wall"]
    ytgt = info["tiers"]["n"]["y0"] + c.T
    if variant == "V1":
        c.label(ax, (19.0, 22.0), "SiO2 separation", to=(wall["sep"][0] + c.SEP / 2, ytgt))
        c.label(ax, (19.0, 20.0), "HZO wall", to=(wall["hzo"][0] + c.FILM / 2, ytgt))
        c.label(ax, (19.0, 18.0), "Trim electrode", to=(wall["trim"][0] + c.TM / 2, ytgt))
        for t in ("n", "p"):
            hx, hy, hw, hh = info["tiers"][t]["wall"]["hzo"]
            c.arrow(
                ax, (hx + hw - 0.25, hy + hh / 2), (hx + 0.25, hy + hh / 2), lw=2.2, ms=11, z=12
            )
        ax.text(
            -21.5,
            -8.4,
            "Red arrow: HZO polarization P (programmable sign)",
            fontsize=8,
            color=c.COL["arrow"],
            va="center",
        )
    if variant == "B0":
        ax.text(
            -21.5,
            -8.4,
            "Gate dielectric and logic gate also cover the fourth (right) face",
            fontsize=8,
            color=c.COL["muted"],
            va="center",
        )
    ax.text(-21.5, 22.6, title, fontsize=12, fontweight="bold", va="center")
    ax.text(-21.5, 20.8, SUB, fontsize=8, color=c.COL["muted"], va="center")
    c.legend(
        ax,
        c.DEVICE_LEGEND,
        loc="lower right",
        anchor=(1.0, 0.0),
        ncol=1,
        fs=7.5,
        title=c.COLOR_NOTE,
    )
    c.add_caption(fig, c.caption_for("device"))
    c.save(fig, rel)


def comparison() -> None:
    fig, ax = c.new_fig(13.5, 6.0)
    ax.set_xlim(-6, 68)
    ax.set_ylim(-11.5, 23)
    xs = {"B0": 0.0, "B1": 23.0, "V1": 46.0}
    for v, x in xs.items():
        info = c.draw_xsec(ax, v, x, 0.0, upper="n")
        channel_labels_at(ax, info, x)
        ax.text(x - 3.0, 20.8, v, fontsize=15, fontweight="bold", va="center")
        ax.text(
            x + 0.0,
            20.8,
            {
                "B0": "four-sided gate, no trim",
                "B1": "three-sided gate, passive wall",
                "V1": "three-sided gate, HZO wall,",
            }[v],
            fontsize=8.5,
            va="center",
            ha="left",
        )
        if v == "B1":
            wx, wy, ww, _ = info["tiers"]["n"]["wall"]["passive"]
            lx, ly = x + 8.0, -5.0
            ax.text(
                lx,
                ly,
                "Passive SiO2 wall (hatched):\nno ferroelectric, no trim",
                fontsize=8,
                va="center",
                ha="center",
            )
            wy0 = info["tiers"]["p"]["wall"]["passive"][1]
            ax.plot(
                [lx + 3.0, wx + ww / 2], [ly + 0.9, wy0], color=c.COL["muted"], lw=0.7, zorder=8
            )
        if v == "V1":
            ax.text(x, 19.3, "separate n and p trim electrodes", fontsize=8.5, va="center")
            for t in ("n", "p"):
                hx, hy, hw, hh = info["tiers"][t]["wall"]["hzo"]
                c.arrow(
                    ax, (hx + hw - 0.25, hy + hh / 2), (hx + 0.25, hy + hh / 2), lw=2.0, ms=10, z=12
                )
    ax.text(
        41.0,
        -6.5,
        "V2 (variant, not drawn): same stack with"
        + chr(10)
        + "one shared trim electrode for n and p",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
        style="italic",
    )
    ax.text(
        -5.5,
        -6.5,
        "illustrative (stacking order unresolved, H-08);\none sheet per tier, "
        "illustrative; no dimensions or scale implied",
        fontsize=8,
        color=c.COL["muted"],
        va="center",
    )
    items = list(c.DEVICE_LEGEND) + [("P arrow", c.COL["arrow"], None)]
    c.legend(ax, items, loc="lower center", anchor=(0.5, 0.0), ncol=4, fs=7.5, title=c.COLOR_NOTE)
    c.add_caption(fig, c.caption_for("device"))
    c.save(fig, "device/cfet_comparison")


def channel_labels_at(ax: Axes, info: dict, x: float) -> None:
    for t, d in info["tiers"].items():
        ax.text(
            x + c.W / 2,
            d["y0"] + c.T / 2,
            f"{t}-ch",
            ha="center",
            va="center",
            fontsize=8,
            color="white",
            fontweight="bold",
            zorder=11,
        )


if __name__ == "__main__":
    one("B0", "device/conventional_cfet_xsec", title=TITLES["B0"])
    one("V1", "device/vtrim_cfet_xsec", title=TITLES["V1"])
    comparison()
