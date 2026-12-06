"""Figure 8: proposed simulation and software pipeline. Solid = implemented, dashed = planned."""

from __future__ import annotations

import common as c

BW, BH = 4.0, 1.15
OPT = "#f3f3f3"


def build() -> None:
    fig, ax = c.new_fig(14, 7.95)
    ax.set_xlim(-0.2, 24.2)
    ax.set_ylim(-0.8, 17.4)
    ax.text(
        0.0,
        17.0,
        "Proposed VTrim simulation architecture",
        fontsize=13,
        fontweight="bold",
        va="center",
    )
    ax.text(
        0.0,
        16.2,
        "Solid: implemented today (literature rows, registry and configs exist; links between "
        "them are not yet automated).  Dashed: planned.  Optional components are shaded.",
        fontsize=8.5,
        color=c.COL["muted"],
        va="center",
    )

    # row 1
    y1 = 14.3
    c.box(ax, 2.5, y1, BW, BH, "Literature\n(sourced values)")
    c.box(ax, 7.5, y1, BW, BH, "Parameter registry", planned=False, fc="#eef4ff")
    c.box(ax, 12.5, y1, BW, BH, "Versioned config", planned=False, fc="#eef4ff")
    c.box(ax, 17.5, y1, BW, BH, "Gmsh geometry\nand mesh")
    for x0 in (2.5, 7.5, 12.5):
        c.poly_arrow(ax, [(x0 + BW / 2, y1), (x0 + 5 - BW / 2, y1)])

    # row 2
    y2 = 11.5
    c.box(ax, 15.5, y2, BW, BH, "SciPy electrostatics\n(F1 solver)", planned=False, fc="#eef4ff")
    c.box(ax, 20.5, y2, BW, BH, "DEVSIM transport", fc=OPT)
    c.box(ax, 2.5, y2, BW, BH, "FerroX\n(optional)", fc=OPT)
    c.box(ax, 7.5, y2, BW, BH, "Preisach\nferroelectric model", planned=False, fc="#eef4ff")
    # Gmsh -> solvers (SciPy electrostatics exists on its own meshes; Gmsh link is planned)
    c.poly_arrow(ax, [(17.5 - 0.6, y1 - BH / 2), (15.5 + 0.6, y2 + BH / 2)])
    c.poly_arrow(ax, [(17.5 + 0.6, y1 - BH / 2), (20.5 - 0.6, y2 + BH / 2)])
    # config -> Preisach, FerroX
    c.poly_arrow(
        ax,
        [
            (12.5 - 0.6, y1 - BH / 2),
            (12.5 - 0.6, 12.7),
            (7.5 + 0.6, 12.7),
            (7.5 + 0.6, y2 + BH / 2),
        ],
    )
    c.poly_arrow(
        ax,
        [
            (12.5 - 1.5, y1 - BH / 2),
            (12.5 - 1.5, 13.25),
            (2.5 + 0.6, 13.25),
            (2.5 + 0.6, y2 + BH / 2),
        ],
    )

    # row 3
    y3 = 9.0
    c.box(ax, 5.0, y3, 5.4, BH, "Polarization and\nbound charge", planned=False, fc="#eef4ff")
    c.poly_arrow(ax, [(7.5 - 0.5, y2 - BH / 2), (5.0 + 1.0, y3 + BH / 2)], planned=False)
    c.poly_arrow(ax, [(2.5 + 0.5, y2 - BH / 2), (5.0 - 1.0, y3 + BH / 2)])
    c.poly_arrow(ax, [(5.0 + 2.7, y3), (14.5, y3), (14.5, y2 - BH / 2)], planned=False)
    c.poly_arrow(ax, [(14.5, y3), (19.5, y3), (19.5, y2 - BH / 2)])

    # characterization and extraction
    c.box(ax, 19.0, 6.8, 7.0, BH, "Device characterization", fs=8.5)
    c.poly_arrow(ax, [(16.5, y2 - BH / 2), (16.5, 6.8 + BH / 2)])
    c.poly_arrow(ax, [(21.5, y2 - BH / 2), (21.5, 6.8 + BH / 2)])
    c.box(ax, 21.0, 4.0, BW, BH + 0.2, "Threshold and\ncompact-model\nextraction")
    c.poly_arrow(ax, [(21.0, 6.8 - BH / 2), (21.0, 4.0 + (BH + 0.2) / 2)])

    # row 4 (right to left)
    y4 = 4.0
    c.box(ax, 15.0, y4, BW, BH, "BSIM-CMG\n(optional)", fc=OPT)
    c.box(ax, 9.0, y4, BW, BH, "OpenVAF", fc=OPT)
    c.box(ax, 3.0, y4, BW, BH, "ngspice\n(level-1 today)", planned=False, fc="#eef4ff")
    c.poly_arrow(ax, [(21.0 - BW / 2, y4), (15.0 + BW / 2, y4)])
    c.poly_arrow(ax, [(15.0 - BW / 2, y4), (9.0 + BW / 2, y4)])
    c.poly_arrow(ax, [(9.0 - BW / 2, y4), (3.0 + BW / 2, y4)])
    c.poly_arrow(ax, [(21.0, y4 - (BH + 0.2) / 2), (21.0, 2.45), (3.8, 2.45), (3.8, y4 - BH / 2)])
    ax.text(
        12.0,
        2.18,
        "direct path",
        fontsize=7.5,
        color=c.COL["muted"],
        ha="center",
        va="top",
        style="italic",
    )

    # row 5
    y5 = 0.4
    c.box(ax, 3.0, y5, BW, BH, "Calibration and\nexperiments")
    c.box(ax, 9.0, y5, BW, BH + 0.2, "Monte Carlo, sensitivity\nand reliability")
    c.box(
        ax,
        15.0,
        y5,
        BW,
        BH,
        "Verified artifacts\n(run manifests; E06 only)",
        planned=False,
        fc="#eef4ff",
        fs=8,
    )
    c.box(ax, 21.0, y5, BW, BH + 0.2, "Figures, dashboard and\nfield visualization")
    c.poly_arrow(ax, [(2.2, y4 - BH / 2), (2.2, y5 + BH / 2)])
    for x0 in (3.0, 9.0, 15.0):
        c.poly_arrow(ax, [(x0 + BW / 2, y5), (x0 + 6 - BW / 2, y5)])

    c.legend(
        ax,
        [
            ("Implemented today (solid outline)", "#eef4ff", None),
            ("Optional component (shaded)", OPT, None),
        ],
        loc="upper left",
        anchor=(0.0, 0.43),
        fs=8,
    )
    c.poly_arrow(ax, [(0.2, 7.95), (1.6, 7.95)], planned=False)
    ax.text(1.9, 7.95, "Link implemented today", fontsize=8, va="center")
    c.poly_arrow(ax, [(0.2, 7.45), (1.6, 7.45)])
    ax.text(1.9, 7.45, "Link planned", fontsize=8, va="center")
    c.add_caption(fig, c.caption_for("arch"))
    c.save(fig, "architecture/software_integration")


if __name__ == "__main__":
    build()
