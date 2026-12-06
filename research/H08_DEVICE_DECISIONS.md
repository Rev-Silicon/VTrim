# H-08 device choices for review

Recommendations for the next simulations. Human approval is pending.
The H-08 owners select the tier order, wall segmentation, and physical
latch mapping. The integration owner selects the transport geometry and
verification route. Pulse, dielectric-stress and read conditions need
separate review against the chosen material stack.

| Choice | Proposal and verification | Human confirmation |
| --- | --- | --- |
| Tier order | Use n-over-p for the first paired case. TSMC at 48 nm gate pitch and imec at 60 nm gate pitch give precedent. Imec's bottom-PMOS demonstrator adds direct backside contact and compares backside dielectric isolation with an offset spacer. Compare p-over-n with controlled boundary reflection, then restore the physical substrate, contacts and routing to measure asymmetry. The hybrid-channel SiCN isolation work demonstrates tier-specific orientation. [TSMC, abstract and Fig. 3](https://doi.org/10.1109/IEDM45741.2023.10413672) · [Imec 2024, IEDM paper 2-7 abstract](https://ieee-iedm.org/wp-content/uploads/2026/05/IEDM2024Archive.pdf#page=35) · [Imec 2025, SiCN and channel orientation, Figs. 6–7](https://www.imec-int.com/en/articles/performance-boosters-scale-monolithic-cfet-across-multiple-logic-technology-nodes) | Pending |
| Wall geometry | Start with one facing wall and two independently contacted tier segments. Keep B0 four-sided, B1 passive with matched V1 footprint, B2 nonpolar and biased with its own dielectric/flat-band reference, and V2 with shared trim. Simulate segment gap, spacer, face overlap and finite wall length. Specify the radius used to evaluate edge fields. A continuous FE across a metal break may still couple domains. The forksheet result demonstrates a lateral insulating wall with dual work functions at 17 nm n/p spacing. [Mertens et al., paper title and abstract](https://ieeexplore.ieee.org/document/9508730/) · [Imec, replacement metal gate paragraph and TEM](https://www.imec-int.com/en/press/imec-reports-first-electrical-demonstration-integrated-forksheet-devices-extend-nanosheets) | Pending |
| Segmentation gate | Compare gate capacitance, both coupling singular values, off-diagonals, available program states and inhibit disturb. A shared electrode controls one local direction and can suffice if it aligns with circuit offset sensitivity. Compare V1 and V2 at equal pulse and area budgets. | Pending |
| StrongARM topology | Retain Razavi Fig. 1(b)'s 11-MOS topology for circuit review. The repo already has the clocked differential NMOS pair, tail, two regeneration pairs, and four PMOS reset devices for both intermediate and output nodes. The input pair gives direct early offset leverage. Regeneration, precharge, delay and kickback still depend on the other pairs. Compare E06 signed per-device offset sensitivities at fixed common mode, load and decision timing. A physical CFET pairing may be possible in complementary branches sharing a gate. The two NMOS inputs have distinct gate nets and need separate sites. Require a node-to-tier/routing/program-access map before any physical claim. [Repo instance map](../src/vtrim/circuit/netlist.py) · [Razavi Fig. 1(b)](https://doi.org/10.1109/MSSC.2015.2418155) · [Kobayashi et al.](https://globals.ieice.org/en_transactions/electronics/10.1587/e76-c_5_863/_p) | Pending |

A separate measured p-over-n inverter uses a top SiGe nanosheet pFET and
bottom Si nanosheet nFET. The demonstration establishes feasibility for that
heterogeneous flow. It does not isolate the impact of reversing order in
the same Si process. [p-SiGe/n-Si CFET](https://doi.org/10.1021/acsaelm.4c00411).

```text
                  upper n Si sheet | spacer / HZO | trim_n
    stacked gate envelopes + gap --- segment break / isolation ---
                  lower p Si sheet | spacer / HZO | trim_p

         Logic gate wraps the other faces. Source → drain is out of plane.
```

## Program, verify and read

Specify clamps on source, drain, body and logic gate during programming.
Disable latch evaluation, establish nonselected trim inhibit bias, specify
rise/fall and settling, then verify threshold on the device or offset after
latch reset. The W/HZO/W study gives 0.8–2 V across 8 nm and durations
200 ns–7.6 ms. A separate TiN/HZO/TiN MFM study uses 3 MV/cm, 3 μs for
wake-up. The dual-port 22 nm FDSOI experiment reports ±4 V, 1 μs write
pulses. Use these as source-specific references for a local-field and
duration sweep. Transfer needs the field distribution, pulses, state and
interfaces of the selected device. [W variant](https://doi.org/10.1109/LED.2018.2872124) ·
[TiN variant](https://doi.org/10.1021/acsomega.2c06237) ·
[Dual-port Fig. 3](https://arxiv.org/html/2305.01484).

**F1 assumed stress example.** A 10 nm FE film with background $k_f=30$
in series with 2 nm SiO₂ ($k_i=3.9$) at $P=0$ requires 3.81 V across both
layers to achieve 1.5 MV/cm in HZO. From $D$ continuity the SiO₂ field is
11.5 MV/cm. Carrier charge, remanence and edge fringing change those
numbers. Require both sufficient local switching and acceptable
logic/interfacial stress in the same geometry, with exposed neighbors
tracked. Approve pulse and dielectric stress limits from relevant data.

For the first transport reads, compare a grounded trim reference, a
defined finite clamp and a floating trim with a known isolation history.
Use signed drain bias magnitudes 25–50 mV as an assumed low-drain test,
followed by the selected circuit bias. This interval is applied to
$|V_{DS}|$ to probe low-field conductance. The separate 10–50 mV VTrim
trim-shift range in AGENTS.md remains an unreproduced hypothesis. Record
the FE state before and after read, cumulative duration, leakage availability, and the temperature
and stress conditions. Measure retained shift for both states. The
[dual-port FDSOI results](https://doi.org/10.1021/acsami.3c07827) show the
importance of read-path and bias selection.

## Quantum correction and transport geometry

For a 5 nm Si sheet, the F0 infinite-well scale
$E_1=\pi^2\hbar^2/(2m_\perp t_\mathrm{Si}^2)$ is 16 meV at
$m_\perp=0.92m_0$ and 79 meV at $0.19m_0$, using (001) electron valley masses.
Thermal energy at 300 K is 25.9 meV. RibbonFET measurements show strong
threshold dependence below 4 nm and increased access resistance with
thinning. A quantitative threshold needs a confinement comparison with
Schrödinger–Poisson or a calibrated density-gradient correction. Include
finite barriers, carrier centroid, orientation and hole band mixing. Use
consistent correction in both reference and trimmed states. A common
subband offset may cancel in the difference while a polarization-driven
centroid change can survive. [Conduction masses, Sec. I](https://doi.org/10.1063/5.0267140) ·
[Agrawal et al., Fig. 6a–b and Fig. 6 discussion](https://doi.org/10.1109/IEDM50854.2024.10873367).

Use transverse F1 electrostatics for wall coupling and screening. Use an
explicit source–gate–drain longitudinal F2 reference with source/drain
extensions, gate stack, body/terminal models and low-drain conductance
checks. A 2D cut can check polarization directly where it represents the
relevant charged interfaces. For a lateral one-face wall, benchmark the
approximation in a small extruded 3D device with finite coverage and source
and drain access. Check zero polarization, both signs, and selected drain
biases. Route O applies the proposed shift as a gate offset and tests its
propagation. Comparing the extracted shift to the same injected shift is
circular as a test of the polarization mapping. Route P imposes FE charge
in the transport geometry and calculates the shift independently. For the
lateral wall, the independent check needs the 3D pilot or a separately
verified coupling. [ADR 0006 transport routes](../docs/decisions/0006-transport-dimensionality.md) ·
[DEVSIM](https://doi.org/10.21105/joss.03898).
