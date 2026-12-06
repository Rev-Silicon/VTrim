"""Figures 6 and 7: coupling chain and Vth-correction mechanism. Conceptual only."""

from __future__ import annotations

import common as c
from matplotlib.axes import Axes


def stack(
    ax: Axes, x: float, y: float, h: float = 6.0, ly: float = 0.0
) -> dict[str, tuple[float, float, float, float]]:
    """Channel | SiO2 separation | HZO | trim metal, as on the +x face of the sheet."""
    parts = {
        "ch": (x, y, 5.0, h, c.COL["nmos"]),
        "sep": (x + 5.0, y, 1.0, h, c.COL["isolation"]),
        "hzo": (x + 6.0, y, 3.0, h, c.COL["hzo"]),
        "trim": (x + 9.0, y, 2.0, h, c.COL["trim"]),
    }
    out = {}
    for k, (px, py, w, hh, col) in parts.items():
        c.rect(ax, px, py, w, hh, col)
        out[k] = (px, py, w, hh)
    ax.text(
        x + 2.5,
        y + h / 2 + ly,
        "channel",
        color="white",
        ha="center",
        va="center",
        fontsize=8.5,
        fontweight="bold",
        zorder=11,
    )
    return out


def charges(ax: Axes, hz: tuple[float, float, float, float]) -> None:
    """+ on the channel-side HZO face and - on the trim-side face (P points toward the channel)."""
    for yy in (2.6, 4.5, 6.4):
        ax.text(
            hz[0],
            yy,
            "+",
            color=c.COL["arrow"],
            fontsize=15,
            ha="center",
            va="center",
            fontweight="bold",
            zorder=12,
        )
        ax.text(
            hz[0] + hz[2],
            yy,
            "−",
            color="white",
            fontsize=15,
            ha="center",
            va="center",
            fontweight="bold",
            zorder=12,
        )


def coupling() -> None:
    fig, ax = c.new_fig(13.5, 6.4)
    ax.set_xlim(-1, 52)
    ax.set_ylim(-8.5, 14)
    ax.text(
        -0.5,
        13.0,
        "From polarization to a channel-potential shift",
        fontsize=13,
        fontweight="bold",
        va="center",
    )
    ax.text(
        -0.5,
        11.5,
        "Qualitative sketch of the proposed mechanism; no values are shown; "
        "electrode screening is not drawn",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
    )
    xs = [0.0, 18.0, 36.0]
    heads = [
        "1  Polarization state P in the HZO wall",
        "2  Bound charge at the wall faces",
        "3  Channel potential shift",
    ]
    for x, hd in zip(xs, heads, strict=True):
        ax.text(x, 9.4, hd, fontsize=9.5, fontweight="bold", va="center")
        s = stack(ax, x, 1.5, ly=(-2.0 if x == xs[2] else 0.0))
        hz = s["hzo"]
        if x == xs[0]:
            c.arrow(ax, (hz[0] + hz[2] - 0.4, 4.5), (hz[0] + 0.4, 4.5), lw=3.0, ms=16)
            ax.text(
                hz[0] + hz[2] / 2,
                6.6,
                "P",
                color="white",
                ha="center",
                fontsize=11,
                fontweight="bold",
                zorder=11,
            )
            ax.text(
                x,
                -0.5,
                "Set by a trim pulse; retained after the pulse.\n"
                "Drawn toward the channel; the sign is programmable.",
                fontsize=8.5,
                va="top",
            )
        if x == xs[1]:
            charges(ax, hz)
            ax.text(
                x,
                -0.5,
                "Bound sheet charge on the two HZO faces, σ_b = P · n\n"
                "(sign follows the normal n of each face).",
                fontsize=8.5,
                va="top",
            )
        if x == xs[2]:
            charges(ax, hz)
            for yy in (3.8, 4.8, 5.8):
                c.arrow(ax, (hz[0] - 0.1, yy), (x + 2.2, yy), lw=1.4, ms=9, ls="--")
            c.arrow(ax, (x + 2.5, 8.0), (x + 2.5, 9.0), lw=2.6, ms=13)
            ax.text(x + 3.2, 8.5, "Δψ: channel potential shift", fontsize=8.5, va="center")
            ax.text(
                x,
                -0.5,
                "Field from the bound charge reaches the channel:\n"
                "Δψ = K_ψ · ΔP  (K_ψ from electrostatics).",
                fontsize=8.5,
                va="top",
            )
    for xa in (14.6, 32.6):
        c.arrow(ax, (xa, 4.5), (xa + 2.6, 4.5), color=c.COL["text"], lw=2.0, ms=14)
    c.legend(
        ax,
        [
            ("Channel (n shown)", c.COL["nmos"], None),
            ("SiO2 separation", c.COL["isolation"], None),
            ("HZO", c.COL["hzo"], None),
            ("Trim electrode", c.COL["trim"], None),
            ("P, charge and field marks", c.COL["arrow"], None),
        ],
        loc="lower center",
        anchor=(0.5, 0.0),
        ncol=5,
        fs=7.5,
        title=c.COLOR_NOTE,
    )
    c.add_caption(fig, c.caption_for("method"))
    c.save(fig, "methodology/polarization_channel_coupling")


def ticks(ax: Axes, x: float, y: float, off: float, w: float = 8.0) -> None:
    ax.plot([x, x + w], [y, y], color=c.COL["muted"], lw=1.0, zorder=3)
    ax.plot([x + w / 2, x + w / 2], [y - 0.5, y + 0.5], color=c.COL["text"], lw=2.0, zorder=3)
    ax.text(x + w / 2, y - 0.9, "target Vth", ha="center", va="top", fontsize=8)
    xd = x + w / 2 + off
    ax.plot([xd, xd], [y - 0.5, y + 0.5], color=c.COL["pmos"], lw=2.6, zorder=3)
    ax.text(xd, y + 0.9, "device Vth", ha="center", va="bottom", fontsize=8, color=c.COL["pmos"])
    if abs(off) > 0.05:
        c.arrow(ax, (xd, y + 0.05), (x + w / 2, y + 0.05), lw=1.4, ms=9)


def vth_mechanism() -> None:
    fig, ax = c.new_fig(13.5, 5.2)
    ax.set_xlim(-1, 56)
    ax.set_ylim(-3, 14)
    ax.text(
        -0.5,
        13.0,
        "How a trim pulse would correct a threshold mismatch",
        fontsize=13,
        fontweight="bold",
        va="center",
    )
    ax.text(
        -0.5,
        11.5,
        "Conceptual; the mapping from potential shift to ΔVth is under "
        "investigation, and the sign convention is to be established",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
    )
    xs = [0.0, 14.0, 28.0, 42.0]
    titles = ["1  Mismatch", "2  Trim programming", "3  Shift mapping", "4  Corrected device"]
    for x, t in zip(xs, titles, strict=True):
        c.rect(ax, x, 1.0, 12.5, 8.6, "#f6f7f9", ec="#b0b5bb", lw=1.0, z=1)
        ax.text(x + 0.5, 8.7, t, fontsize=10, fontweight="bold", va="center")
    for x in xs[:-1]:
        c.arrow(ax, (x + 12.7, 5.3), (x + 13.8, 5.3), color=c.COL["text"], lw=2.0, ms=13)
    ticks(ax, 2.0, 5.6, -2.2)
    ax.text(
        0.5,
        2.9,
        "Device Vth differs from its\ntarget: ΔVth_mm\n(fabrication mismatch).",
        fontsize=8.5,
        va="center",
    )
    s = stack(ax, 15.0, 4.6, h=3.2)
    hz = s["hzo"]
    c.arrow(ax, (hz[0] + hz[2] - 0.4, 6.2), (hz[0] + 0.4, 6.2), lw=3.0, ms=14)
    ax.text(
        14.5,
        2.9,
        "A program pulse on the trim\nelectrode sets P; the state\nis retained.",
        fontsize=8.5,
        va="center",
    )
    ax.text(
        34.2,
        6.6,
        "ΔVth_trim ≈ −Δψ / α_g",
        fontsize=11.5,
        ha="center",
        va="center",
        fontweight="bold",
    )
    ax.text(
        28.5,
        2.9,
        "Under investigation; sign\nconvention to be established.\n"
        "α_g: gate control of the channel.",
        fontsize=8.5,
        va="center",
    )
    ticks(ax, 43.5, 5.6, 0.0)
    ax.text(
        42.5,
        2.9,
        "Trim shifts Vth toward the\ntarget; a residual error\nmay remain.",
        fontsize=8.5,
        va="center",
    )
    ax.text(
        -0.5,
        -1.0,
        "No values are shown. Whether the correction works, its range, drift and "
        "cross-coupling between the n and p tiers are open questions for simulation.",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
    )
    c.add_caption(fig, c.caption_for("method"))
    c.save(fig, "methodology/vth_correction_mechanism")


if __name__ == "__main__":
    coupling()
    vth_mechanism()
