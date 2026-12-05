"""vtrim.circuit.netlist - templated level-1 MOS netlist builder (synthetic F0 fixture).

Each transistor gets its own model card with an explicit signed threshold
``vth_nom + dvth_mismatch + dvth_trim`` so mismatch and trim stay separate named
terms. Vth is signed (Vth_p < 0) and a positive delta always raises the signed
Vth: an nFET gets harder to turn on, a pFET's Vth moves toward zero (easier).
The generic card parameters carry no claim of any technology.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from string import Template

NETLIST_DIR = Path(__file__).resolve().parents[3] / "netlists"

# Generic, VTrim-authored level-1 parameters (synthetic fixture, not a real process).
_CARD_PARAMS = {"n": "kp=2e-4 lambda=0.05 phi=0.7", "p": "kp=8e-5 lambda=0.05 phi=0.7"}


def _g(x: float) -> str:
    return f"{x:.9g}"


@dataclass(frozen=True)
class MosSpec:
    """One transistor. SI units; signed thresholds (Vth_p < 0)."""

    name: str
    polarity: str  # "n" or "p"
    drain: str
    gate: str
    source: str
    bulk: str
    w_m: float
    l_m: float
    vth_nom_V: float
    dvth_mismatch_V: float = 0.0
    dvth_trim_V: float = 0.0

    def __post_init__(self) -> None:
        if self.polarity not in ("n", "p"):
            raise ValueError(f"polarity must be 'n' or 'p', got {self.polarity!r}")
        if (self.polarity == "n") != (self.vth_nom_V > 0):
            raise ValueError("nominal Vth must be > 0 for n and < 0 for p (signed convention)")
        if self.w_m <= 0 or self.l_m <= 0:
            raise ValueError("W and L must be positive (metres)")

    @property
    def vth_V(self) -> float:
        return self.vth_nom_V + self.dvth_mismatch_V + self.dvth_trim_V

    @property
    def model_name(self) -> str:
        return f"{self.polarity}ch_{self.name}".lower()

    def card(self) -> str:
        kind = "nmos" if self.polarity == "n" else "pmos"
        return (
            f"* {self.name}: vto = nom {_g(self.vth_nom_V)} + mismatch "
            f"{_g(self.dvth_mismatch_V)} + trim {_g(self.dvth_trim_V)}\n"
            f".model {self.model_name} {kind} level=1 vto={_g(self.vth_V)} "
            f"{_CARD_PARAMS[self.polarity]}"
        )

    def instance(self) -> str:
        return (
            f"M{self.name} {self.drain} {self.gate} {self.source} {self.bulk} "
            f"{self.model_name} W={_g(self.w_m)} L={_g(self.l_m)}"
        )


def render(template: str, **fields: str) -> str:
    """Fill ``netlists/<template>`` (a string.Template file); missing fields raise KeyError."""
    return Template((NETLIST_DIR / template).read_text(encoding="utf-8")).substitute(fields)


def _cards_and_instances(devices: list[MosSpec]) -> dict[str, str]:
    return {
        "cards": "\n".join(d.card() for d in devices),
        "instances": "\n".join(d.instance() for d in devices),
    }


def build_dc_sweep_deck(
    mos: MosSpec,
    *,
    vds_V: float,
    vg_start_V: float,
    vg_stop_V: float,
    vg_step_V: float,
    temperature_K: float = 300.15,
    rawfile: str = "out.raw",
) -> str:
    """Id-Vg deck for one transistor (source and bulk are node 0; p-type: negative biases)."""
    dev = replace(mos, drain="d", gate="g", source="0", bulk="0")
    return render(
        "transistor/dc_sweep.cir.tmpl",
        temp_C=_g(temperature_K - 273.15),
        drain="d",
        gate="g",
        vds_V=_g(vds_V),
        vg_start_V=_g(vg_start_V),
        vg_stop_V=_g(vg_stop_V),
        vg_step_V=_g(vg_step_V),
        rawfile=rawfile,
        vectors="v(g) i(vds)",
        **_cards_and_instances([dev]),
    )


def build_inverter_deck(
    mn: MosSpec,
    mp: MosSpec,
    *,
    vdd_V: float,
    load_F: float,
    mode: str,
    temperature_K: float = 300.15,
    clock_period_s: float | None = None,
    rawfile: str = "out.raw",
) -> str:
    """CMOS inverter deck. mode 'vtc' sweeps Vin 0..VDD; mode 'tran' applies one input pulse."""
    n = replace(mn, drain="out", gate="in", source="0", bulk="0")
    p = replace(mp, drain="out", gate="in", source="vdd", bulk="vdd")
    if mode == "vtc":
        vin_spec, analysis = "DC 0", f".dc VIN 0 {_g(vdd_V)} {_g(vdd_V / 200)}"
    elif mode == "tran":
        if clock_period_s is None or clock_period_s <= 0:
            raise ValueError("tran mode needs a positive clock_period_s")
        T = clock_period_s
        vin_spec = (
            f"PULSE(0 {_g(vdd_V)} {_g(T / 10)} {_g(T / 100)} {_g(T / 100)} "
            f"{_g(T * 0.4)} {_g(T * 10)})"
        )
        analysis = f".tran {_g(T / 2000)} {_g(T)}"
    else:
        raise ValueError(f"unknown inverter mode {mode!r}")
    return render(
        "inverter/inverter.cir.tmpl",
        mode=mode,
        temp_C=_g(temperature_K - 273.15),
        vdd_V=_g(vdd_V),
        load_F=_g(load_F),
        vin_spec=vin_spec,
        analysis=analysis,
        rawfile=rawfile,
        **_cards_and_instances([n, p]),
    )


# StrongARM roles -> (polarity, drain, gate, source, bulk). Topology: assumed (H-08).
STRONGARM_TOPOLOGY: dict[str, tuple[str, str, str, str, str]] = {
    "MN0": ("n", "tail", "clk", "0", "0"),  # clocked tail
    "MN1": ("n", "n1", "inp", "tail", "0"),  # input pair, +input
    "MN2": ("n", "n2", "inn", "tail", "0"),  # input pair, -input
    "MN3": ("n", "outn", "outp", "n1", "0"),  # NMOS latch
    "MN4": ("n", "outp", "outn", "n2", "0"),
    "MP5": ("p", "outn", "outp", "vdd", "vdd"),  # PMOS latch
    "MP6": ("p", "outp", "outn", "vdd", "vdd"),
    "MP7": ("p", "outn", "clk", "vdd", "vdd"),  # precharge
    "MP8": ("p", "outp", "clk", "vdd", "vdd"),
    "MP9": ("p", "n1", "clk", "vdd", "vdd"),
    "MP10": ("p", "n2", "clk", "vdd", "vdd"),
}


CLOCK_EDGE_FRAC = 0.01  # clock rise/fall time as a fraction of the period


def build_strongarm_deck(
    devices: dict[str, MosSpec],
    *,
    vdd_V: float,
    vcm_V: float,
    dvin_V: float,
    load_F: float,
    clock_period_s: float,
    n_cycles: int = 1,
    temperature_K: float = 300.15,
    rawfile: str = "out.raw",
) -> str:
    """StrongARM transient deck. ``devices`` maps each role in STRONGARM_TOPOLOGY to a MosSpec.

    Input: inp = vcm + dvin/2, inn = vcm - dvin/2 (dvin = V(inp) - V(inn)). The clock is low
    (precharge) for the first half of each period and high (evaluate) for the second half.
    """
    if set(devices) != set(STRONGARM_TOPOLOGY):
        raise ValueError(f"devices must have exactly the roles {sorted(STRONGARM_TOPOLOGY)}")
    if clock_period_s <= 0 or n_cycles < 1:
        raise ValueError("need clock_period_s > 0 and n_cycles >= 1")
    placed = []
    for role, (pol, d, g, s, b) in STRONGARM_TOPOLOGY.items():
        if devices[role].polarity != pol:
            raise ValueError(f"{role} must be polarity {pol!r}")
        placed.append(replace(devices[role], name=role[1:], drain=d, gate=g, source=s, bulk=b))
    T = clock_period_s
    edge = T * CLOCK_EDGE_FRAC
    clk = f"PULSE(0 {_g(vdd_V)} {_g(T / 2)} {_g(edge)} {_g(edge)} {_g(T / 2 - 2 * edge)} {_g(T)})"
    return render(
        "sense_amp/strongarm.cir.tmpl",
        temp_C=_g(temperature_K - 273.15),
        vdd_V=_g(vdd_V),
        vinp_V=_g(vcm_V + dvin_V / 2),
        vinn_V=_g(vcm_V - dvin_V / 2),
        load_F=_g(load_F),
        cint_F=_g(load_F / 4),
        clk_spec=clk,
        analysis=f".tran {_g(T / 2000)} {_g(T * n_cycles)} 0 {_g(T / 1000)}",
        rawfile=rawfile,
        **_cards_and_instances(placed),
    )
