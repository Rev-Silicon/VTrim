"""Figure 1: README hero, V1 cross-section with annotations. Conceptual only."""

from __future__ import annotations

import common as c
from matplotlib.patches import FancyBboxPatch


def build() -> None:
    fig, ax = c.new_fig(13, 6.6)
    ax.set_xlim(-30, 56)
    ax.set_ylim(-14, 26.5)
    info = c.draw_xsec(ax, "V1", 0.0, 0.0, upper="n")
    tiers = info["tiers"]
    n, p = tiers["n"], tiers["p"]
    top = info["top"]

    # threshold-correction region on each tier: channel edge plus the wall
    for t in ("n", "p"):
        y0 = tiers[t]["y0"]
        ax.add_patch(
            FancyBboxPatch(
                (c.W - 3.2, y0 - 0.5),
                3.2 + c.SEP + c.FILM + 0.7,
                c.T + 1.0,
                boxstyle="round,pad=0.0,rounding_size=0.6",
                fc=c.COL["highlight"],
                alpha=0.28,
                ec="#b38f00",
                lw=1.2,
                ls="--",
                zorder=5,
            )
        )
        # polarization arrow inside the HZO film (toward the channel; sign is programmable)
        hx, hy, hw, hh = tiers[t]["wall"]["hzo"]
        c.arrow(ax, (hx + hw - 0.25, hy + hh / 2), (hx + 0.25, hy + hh / 2), lw=2.4, ms=12, z=12)
        ax.text(
            c.W / 2 - 0.5,
            y0 + c.T / 2,
            f"{t}-channel",
            ha="center",
            va="center",
            fontsize=8.5,
            color="white",
            fontweight="bold",
            zorder=11,
        )

    # terminals
    gx = info["left"] - 5.0
    ys = [tiers[t]["y0"] + c.T / 2 for t in ("p", "n")]
    for yc in ys:
        ax.plot([info["left"] + c.M / 2, gx], [yc, yc], color=c.COL["text"], lw=1.6, zorder=6)
    ax.plot([gx, gx], ys, color=c.COL["text"], lw=1.6, zorder=6)
    ax.plot([gx], [sum(ys) / 2], marker="o", ms=7, color=c.COL["text"], zorder=7)
    c.label(
        ax,
        (gx - 0.8, sum(ys) / 2),
        "Logic-gate terminal\n(one conductor, both tiers)",
        ha="right",
        weight="bold",
    )
    for t in ("n", "p"):
        tx, ty, tw, th = tiers[t]["wall"]["trim"]
        xe = tx + tw + 5.0
        ax.plot([tx + tw, xe], [ty + th / 2, ty + th / 2], color=c.COL["trim"], lw=1.6, zorder=6)
        ax.plot([xe], [ty + th / 2], marker="o", ms=7, color=c.COL["trim"], zorder=7)
        c.label(ax, (xe + 0.9, ty + th / 2), f"Trim-programming terminal ({t} tier)", weight="bold")

    # callouts, left
    c.label(
        ax,
        (-11.0, top + 2.6),
        "Logic gate (wraps three sides)",
        ha="right",
        to=(-c.OX - c.M / 2, top - 2.0),
    )
    c.label(
        ax,
        (-11.0, top - 0.2),
        "Gate dielectric",
        ha="right",
        to=(3.0, n["y0"] + c.T + c.OX / 2),
    )
    # callouts, right (ordered so leaders do not cross)
    wx = n["wall"]
    ytgt = n["y0"] + c.T
    c.label(
        ax,
        (21.0, 22.0),
        "SiO2 separation (trim stack does not touch Si)",
        to=(wx["sep"][0] + c.SEP / 2, ytgt),
    )
    c.label(
        ax,
        (21.0, 20.0),
        "HZO wall: polarization P (red arrow);\nsign set by the trim pulse",
        to=(wx["hzo"][0] + c.FILM / 2, ytgt),
    )
    c.label(ax, (21.0, 17.6), "Trim electrode (metal)", to=(wx["trim"][0] + c.TM / 2, ytgt))
    iso = info["isolation"]
    c.label(
        ax,
        (21.0, iso[1] + c.ISO / 2),
        "Inter-tier isolation dielectric",
        to=(iso[0] + iso[2], iso[1] + c.ISO / 2),
    )
    c.label(
        ax,
        (21.0, -4.5),
        "Threshold-correction region\n(channel edge facing the HZO wall)",
        weight="bold",
        color="#7a6200",
        to=(c.W + 1.0, p["y0"] - 0.5),
    )
    ax.text(
        -29.5, 25.2, "VTrim V1: separate n and p trim electrodes", fontsize=13, fontweight="bold"
    )
    ax.text(
        -29.5,
        23.3,
        "illustrative (stacking order unresolved, H-08); one sheet per tier, illustrative",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
    )
    ax.text(
        c.W / 2,
        info["bottom"] - 1.4,
        "no dimensions or scale implied",
        fontsize=7.5,
        color=c.COL["muted"],
        ha="center",
        va="top",
        style="italic",
    )

    c.draw_sd_inset(ax, 38.0, -12.0)
    items = list(c.DEVICE_LEGEND)
    items.append(("Threshold-correction region", c.COL["highlight"], None))
    items.append(("P and field arrows", c.COL["arrow"], None))
    c.legend(ax, items, loc="lower left", anchor=(0.0, 0.0), ncol=2, fs=7.5, title=c.COLOR_NOTE)
    c.add_caption(fig, c.caption_for("device"))
    c.save(fig, "device/vtrim_cfet_hero")


if __name__ == "__main__":
    build()
