# H-10 parameter audit and proposed inputs

**Outcome.** The 54 proposal inputs (42 assumed, 10 derived, 2 literature) are now wired into `configs/devices/` and `configs/materials/` in SI; 10 entries stayed unresolved (five `sheet_pitch`, the B2 work function, and the four HZO coercive-field, saturation-polarization and switching-time entries). HZO Ec+, Ec− and Ps were later wired as assumed inputs from [HZO_FE_EVIDENCE.md](HZO_FE_EVIDENCE.md) (PR #49), so 7 remain unresolved. The paragraphs below record the audit as of f6d0e98 and are kept unchanged as history.

The checked-in configs at f6d0e98 contain **54 device and 10 material**
unresolved entries. B0/B1 have 9 each, B2/V1/V2 have 12 each, and UB has
zero. The material counts are 7 HZO and 1 each HfO₂, Si and SiO₂.
The [64-row audit](h10_parameter_audit.csv) maps every original ID to its
status, unit, candidate and registry evidence. The [research overlay](h10_proposed_parameters.json)
expresses the same proposal in SI with shared geometry and variant overrides.
These are F1 electrostatic inputs and uncalibrated F2 sensitivity inputs.
Null entries need a model-specific input or evidence before use.
Status (2026-12-07): the project lead adopted the non-null proposals into the
executable configs (PR #41), including the Si and SiO₂ permittivities. HZO Ec+,
Ec− and Ps were then adopted as assumed inputs from
[HZO_FE_EVIDENCE.md](HZO_FE_EVIDENCE.md) (PR #49). Current totals (recounted from configs after the 2026-12-07 sheet-pitch, work-function and kinetics wiring): 69 of 70 at that date (74 of 75 at 322963b after the five A-064 interlayer values, #76)
values wired (57 assumed, 10 derived, 2 literature) and 1 `unresolved` (stand-alone HZO tau; six kinetic-set entries were added). Mentor review is still pending; see H-10 in
[OPEN_QUESTIONS.md](OPEN_QUESTIONS.md).

## Paired geometry and dielectric

Use the 16 nm width, 5 nm thickness, 16 nm gate length and 0.66 nm EOT as a
**joint design reference** from Kola and Li's modeled device. Keep geometry
and dielectric fixed across B0/B1/B2/V1/V2 except for the wall and gate-face
changes that define the variant. Carry one sheet per tier in the initial F1
model. The source is a TCAD study and the paired trim structures are
VTrim scenarios. [Kola and Li, Table 1](https://doi.org/10.3390/nano15171306).

Keep measured architecture references separate.

- Loubet et al. reported three 5 nm Si sheets with 10 nm open spacing, so
  the within-tier pitch is 15 nm. The paper gives 15–45 nm widths as
  layout examples and demonstrated short-channel operation at 12 nm
  physical gate length. Use the geometry as a second, multi-sheet GAA
  comparison family. [Loubet et al., Nanosheet Structure, Figs. 4 and 11](https://doi.org/10.23919/VLSIT.2017.7998183).
- Imec's 2024 stacked-contact common-gate demonstration reported 18 nm gate
  length, 60 nm contacted gate pitch and 50 nm n/p vertical separation.
  The first-party report gives no common datum for mapping 50 nm to our
  gate-envelope gap. A separate IEDM proceeding reports the bottom-p/top-n
  backside-contact device at 60 nm gate pitch. [Demuynck et al., VLSI paper](https://doi.org/10.1109/VLSITechnologyandCir46783.2024.10631349) · [Imec dimension report, paragraph beginning “At the 2024 VLSI Symposium,” accessed 2026-12-06](https://www.imec-int.com/en/press/imec-demonstrates-functional-monolithic-cfet-devices-stacked-bottom-and-top-contacts) · [Vandooren et al., IEDM abstract](https://doi.org/10.1109/IEDM50854.2024.10873520).

For the proposed F1 scenario, assume 0.35 nm SiO₂ at each
logic Si interface and an HfO₂ relative permittivity of 25. From
$EOT=t_\mathrm{IL}+t_\mathrm{HK}(3.9/k_\mathrm{HK})$, the physical stack is
2.34 nm. Fix EOT and recompute the physical thickness when changing either
permittivity or interfacial thickness. The existing one-dielectric mesh can
match this physical thickness and planar capacitance via an effective
permittivity of about 13.81. Local interface fields require an explicit
two-layer stack, especially for dielectric stress. Table II reports
$k=25\pm1$ at 100 kHz for a film and $3.9\pm0.1$ for the thermal SiO₂
comparison. Ultrathin stacked capacitor literature motivates a lower
effective HfO₂ sensitivity. The Si lattice benchmark uses bulk
$11.7\pm0.2$ at 1 MHz and excludes mobile screening.
[Gaskins et al. Table II](https://doi.org/10.1149/2.0091710jss) · [ALD HfO₂/SiO₂ study](https://www.sciencedirect.com/science/article/pii/S0038110103001709) · [Dunlap and Watters, abstract](https://doi.org/10.1103/PhysRev.92.1396).

Given a 3 nm assumed metal envelope and 10 nm gate-envelope isolation gap,
the one-sheet vertical center spacing is 25.67 nm. Treat this as derived from
the [rectangular geometry](../src/vtrim/device/geometry.py). Apply the 5–20 nm
gap sweep to that envelope gap and derive the dependent center spacing each
time. The overlay's sheet pitch is conditional on a multi-sheet geometry.
For B1, explicitly carry over the same wall footprint as V1 in the mesh
handoff. The device YAML has no B1-specific thickness keys. Confirm which
physical dielectric the trim separation refers to before applying it to
logic-edge stress. The current wall inserts SiO₂ between the channel and FE.

For the TiN capacitor, Fig. 4d gives the graph-read total coercive width
$W\simeq 2.47$ MV/cm and inner field $E_i\simeq 0.265$ MV/cm.
Its definitions give $E_c^+=W/2+E_i$ and $E_c^-=-W/2+E_i$.
The resulting estimates are \(+1.50\) and \(-0.97\) MV/cm.
[Retention Improvement, Fig. 4d](https://doi.org/10.1021/acsomega.2c06237).

## HZO profile choices

| Reference profile | Values and operating conditions | Applicability and uncertainty |
| --- | --- | --- |
| TiN / HZO / TiN without deliberate TiO₂ inset | 10 nm full-ALD HZO, 50 µm contact, crystallization during top TiN ALD at 400 °C. About 0.14 C/m² is half the woken-up double remanence after 100,000 cycles at 3 MV/cm, 3 µs. | Use the zero-to-0.14 C/m² magnitude sweep to test incomplete retention in each direction. Branch separation and imprint from Fig. 4d imply source-axis $E_c^+\approx1.50\times10^8$ and $E_c^-\approx-0.97\times10^8$ V/m. Graph reading supplies approximate values. The sign orientation and uncertainty of the actual wall remain open. The paper uses $k\sim30$ as a series model input, with no wall measurement. [ACS Omega, Fig. 4 and Eq. 1](https://doi.org/10.1021/acsomega.2c06237) |
| W / HZO / W kinetic comparison | 8 nm ALD HZO at 300 °C deposition and 500 °C anneal for 30 s in N₂. After wake-up, fitted over 0.8–2 V and 200 ns–7.6 ms, $P_s=0.264$ C/m², $\tau_\infty=236$ ns, $E_a=2.42\times10^8$ V/m, field exponent 3.73, stretch exponent 2.06. | Use the jointly fitted parameters in this alternate MFM profile. Pulse duration and local field both matter. Test measurement temperature is unspecified in the paper text reviewed. Fit-method variation reported by the authors is under 1%, independent of transfer uncertainty. [Alessandri et al., Figs. 4–5 and Eq. 3](https://doi.org/10.1109/LED.2018.2872124) |
| Pristine TiN/HZO alignment | Effective work-function energy 4.15 eV in the oxygen-poor interface example, versus 4.55 eV for the TiN/HfO₂ example. | Convert energy divided by $q$ to volts, keeping a defined flat-band reference. B2 needs its own interface calibration. The assumed 4.0–4.8 V sweep probes variation in effective offsets. [Band-alignment study, Fig. 5 and Eq. 5](https://doi.org/10.1002/adfm.202307120) |

The TiN profile supplies a fixed-polarization electrostatic starting case.
A temperature-resolved switching law with signed threshold distributions
for the wall needs its own pulse-width/field dataset. The W profile supports
kinetic sensitivity at its documented conditions. Extend thickness and
permittivity one factor at a time, checking depolarization, switching and
charge conservation in each case. Neither profile identifies interface
trapping or endurance for a nanosheet wall.

## Mobility and mismatch

- Use companion long-channel $I_D$ and inversion charge to fit
  $\mu_\mathrm{eff}=L|I_D|/(|V_{DS}|W_\mathrm{eff}|Q_\mathrm{inv}|)$
  after removing access resistance. Record orientation, temperature,
  inversion density and drain bias. Agrawal et al. Fig. 6c show normalized
  mobility loss of about 10% at the reported 2.5 nm n and 4.5 nm p
  thicknesses. Yeung et al. demonstrated different n/p width dependence.
  Takagi et al. supply a 300 K planar baseline as a function of normal
  field for (100) devices with 200 µm length, 100 µm width, 25 nm thermal
  oxide, 10 mV drain bias and inversion charge from integrated gate-to-channel
  capacitance (0.4–1.0 kHz). The overlay's constant-mobility sweeps probe
  transport sensitivity. Extracted values for VTrim remain unresolved.
  [Agrawal et al., Fig. 6c](https://doi.org/10.1109/IEDM50854.2024.10873367) · [Yeung et al., Abstract, third sentence](https://research.ibm.com/publications/channel-geometry-impact-and-narrow-sheet-effect-of-stacked-nanosheet) · [Takagi et al., Sec. II, Eq. 2, Figs. 1–2](https://doi.org/10.1109/16.337449).
- Kola and Li report simulated pooled relative Vth deviations of 4.9% n
  and 6.1% p under simultaneous modeled sources. Here 6.1% is the
  modeled relative pFET threshold standard deviation. The identical
  percentage in AGENTS.md concerns the separate, unreproduced VTrim
  trim-leverage hypothesis. Multiplying the threshold deviations by their
  nominal 0.260 V magnitude gives approximate single-device scales of
  12.7 and 15.9 mV if the ensemble mean is close to nominal. Shahin et al.
  report 16 and 15 mV from work-function variability and random dopants
  in a separate 15 nm gate-length TCAD model at 300 K and 0.75 V drain
  bias. These are single-device simulated distributions. For equal marginal variance,
  $\sigma_\mathrm{pair}=\sqrt{2(1-\rho)}\,\sigma_\mathrm{device}$.
  Sweep pair spread at 0/10/20/40 mV as assumed scenarios that bracket
  those scales, and vary common versus local components separately.
  Preserve the same draws across variants. Pelgrom's area/distance law is
  a model form based on older planar pairs. A VTrim-ready matched dataset
  needs n/n and p/p pairs, layout and area, pair spacing, measurement
  conditions and enough samples to estimate covariance and tails.
  [Kola and Li, Tables 1–2](https://doi.org/10.3390/nano15171306) · [Shahin et al., Sec. III A and Fig. 6](https://doi.org/10.1109/JXCDC.2025.3568622) · [Pelgrom et al., p. 1434 Eq. (5) and p. 1437 Figs. 5a and 6a](https://ewh.ieee.org/r5/denver/sscs/References/1989_10_Pelgrom.pdf#page=2).

## Review and promotion

Request the selected channel cross-section and reference planes, the intended
film/metal/interface stack and its budget, and pair-mismatch statistics
with the extraction definition. F1 may exercise the bounded geometry and
fixed-P scenarios after selection. Dynamic switching and an E08 population
claim depend on separately justified kinetics, geometry and statistical
inputs. Reviewer evidence should include the exact transferred row IDs,
assumptions, and the signature of the approving human. The proposal inputs
were subsequently wired into the executable configs.
