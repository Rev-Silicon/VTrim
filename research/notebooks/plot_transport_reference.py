"""Render the analytical MOS, transport and screening fixtures."""

from pathlib import Path

from matplotlib import pyplot as plt
from numpy import cosh, linspace
from transport_reference import COX, long_id, mos_charge


def main() -> None:
    plt.switch_backend("Agg")
    fig, ((mos, idvg), (idvd, screening)) = plt.subplots(
        2, 2, figsize=(10, 6.2), layout="constrained"
    )
    fig.suptitle("Analytical transport benchmarks", fontsize=17, ha="center")
    surface = linspace(-0.12, 0.96, 250)
    charges = [-mos_charge(float(v), 1e23, 1e9) for v in surface]
    applied = [v + qg / COX for v, qg in zip(surface, charges, strict=True)]
    mos.plot(applied, [qg * 1000 for qg in charges], color="#005f75", linewidth=2)
    mos.set(xlabel="Vg − Vfb (V)", ylabel="Gate charge (mC/m²)")
    mos.axvline(1.026035, color="#7b5700", linestyle=":", label="Surface inversion criterion")
    mos.legend(frameon=False, fontsize=8)

    for polarity in (1, -1):
        nmos = polarity == 1
        label, color, vt, mu = (
            ("NMOS", "#005f75", 0.35, 0.05) if nmos else ("PMOS", "#a54800", -0.37, 0.02)
        )
        for drain, style in ((0.025, "--"), (0.35, "-")):
            gate_axis = linspace(0.22, 0.7, 180)
            transfer = [
                1e6 * abs(long_id(float(v) * polarity, drain * polarity, vt, mu, polarity))
                for v in gate_axis
            ]
            idvg.plot(gate_axis, transfer, style, color=color, label=f"{label}, {drain:g} V")
        for gate, style in ((0.45, "--"), (0.60, "-")):
            drain_axis = linspace(0.0, 0.4, 180)
            output = [
                1e6 * abs(long_id(gate * polarity, float(v) * polarity, vt, mu, polarity))
                for v in drain_axis
            ]
            idvd.plot(drain_axis, output, style, color=color, label=f"{label}, {gate:g} V")
    idvg.set(xlabel="|VGS| (V)", ylabel="|ID| (µA)")
    idvd.set(xlabel="|VDS| (V)", ylabel="|ID| (µA)")
    idvg.legend(title="Device, |VDS|", frameon=False, fontsize=8)
    idvd.legend(title="Device, |VGS|", frameon=False, fontsize=8)

    x = linspace(-3, 3, 181)
    screening.plot(x, cosh(x) / cosh(3), color="#005f75", linewidth=2, label="Mobile charge")
    screening.axhline(1, color="#7b5700", linestyle=":", label="Fixed charge")
    screening.set(
        xlabel="Distance from center / Debye length",
        ylabel="Potential / face potential",
        ylim=(0, 1.1),
    )
    screening.legend(frameon=False, fontsize=8)
    for axes, title in (
        (mos, "A   MOS capacitor · F1"),
        (idvg, "B   Gradual-channel transfer · F0"),
        (idvd, "C   Gradual-channel output · F0"),
        (screening, "D   Linearized slab screening · F1"),
    ):
        axes.set_title(title, loc="left", fontsize=11, fontweight="bold")
        axes.grid(alpha=0.2)
        axes.spines[["top", "right"]].set_visible(False)
    fig.text(0.99, 0.994, "Assumed fixtures", ha="right", va="top", fontsize=10, weight="bold")
    fig.savefig(Path(__file__).with_name("transport_reference.png"), dpi=160)


if __name__ == "__main__":
    main()
