# Ferroelectric state and programming model (workstream B)

*Spec section 05 (Ferroelectric state & programming) and E02/E09. Owner: workstream B (Materials). Status: **model specification, v0.1 draft, 3 Dec 2026**. Only the MVP relay model described in the implementation note below is implemented (F0, synthetic fixtures); the rest is specification and VTrim has run no experiments. Every number below is either (a) a literature value with an inline citation, (b) arithmetic derived from such a value and labelled **derived (illustrative)**, or (c) an explicitly labelled assumption. Literature numbers describe other people's capacitors and FeFETs, not VTrim devices.*

> **Implementation status (3 Dec 2026, branch `feat/E02-preisach`).** The MVP relay model is implemented in `src/vtrim/ferroelectric/` (`base.py`, `state.py`, `preisach.py`, `pulses.py`) against the **current v0.1 draft** contract (§13.2 path, not the ADR 0002 shape). Implemented: the §4.1 state law with equal weights; `SeedSequence` population sampling (lognormal η, normal E_b and P_s spread, normal E_c for the static relay), with every distribution parameter an explicit input and no default material values; `static_relay` (§5.4); and **non-accumulating** `nls_deterministic` (§5.3), where every pulse is evaluated from age zero with the threshold E_th(t_p, T) on E_eff,i = ηᵢE_loc + E_b,i. The local field drives switching and `pulse.voltage_V` is never read. There is no depolarization feedback (`field_feedback = "none"`). The §9 JSON is a reduced form (population, spec and state; no ages, no switching seed, no scenario). Its sha256 is checked on load, and unknown keys are rejected. Because the draft `PolarizationState` has no population hash, the hash is carried in `model_id` (`preisach_relay/<mode>/<sha256>`). Not implemented: accumulation (§5.2), `nls_stochastic` (§8), relaxation, sub-stepping (§7.2), the LK backend (§10), reliability scenarios (§12) and registry-driven sampling (`sample_population` takes SI floats, not `Parameter` objects). Tests: `tests/physics/test_ferroelectric.py`, run on synthetic fixtures only. The text below is still the specification. Fidelity: F0.

Related: [ELECTROSTATICS.md](ELECTROSTATICS.md) (local field, depolarization), [COMPACT_MODEL.md](COMPACT_MODEL.md) (K matrix, ΔVth), [../INTERFACES.md](../INTERFACES.md) (contracts), `research/parameter_registry.csv` (candidate values), `configs/materials/hzo.yaml` (frozen values; all `unresolved` today).

---

## 1. Scope and claim boundary

The ferroelectric (FE) package turns a **pulse history** on one trim electrode into a **retained polarization state** of the HZO trim wall. It must reproduce, at reduced order:

- positive/negative programming, saturation, asymmetric thresholds (imprint);
- partial (multi-level) states and minor loops;
- finite switching time (pulse width–amplitude trade-off);
- persistence across save/reload;
- retention, imprint, fatigue, read disturb and temperature effects **as parameterized sensitivity scenarios** (spec §05), never as lifetime predictions.

Out of scope: phase-field microstructure, first-principles phase stability, leakage/breakdown physics, and any claim of experimental validation. The model's fidelity is **F0 (surrogate)** on its own and inherits **F1** only when driven by fields from the validated electrostatics solver.

## 2. Conventions

| Item | Convention |
|---|---|
| Units | SI inside the code: P in C/m², E in V/m, t in s, T in K, thickness in m. Convert µC/cm², MV/cm and nm only at user-facing boundaries (1 µC/cm² = 0.01 C/m²; 1 MV/cm = 1e8 V/m). |
| Normal | Each trim segment defines a unit normal **n̂** pointing from the trim metal through the HZO toward the channel. All scalar P and E in this package are components along n̂. |
| Sign of P | P > 0: polarization points toward the channel. This puts positive bound charge on the channel-side HZO surface. The *expected* consequence (more electrons attracted, lower n-Vth) must be confirmed by E03; signs of K are extracted, never assumed (spec §06). |
| Sign of a pulse | A positive trim voltage relative to the channel side produces E_loc > 0 along n̂ only if the electrostatics solution says so. The FE package never converts voltage to field itself (§7). |
| What P means | P in the state law is the **switchable (remanent) part only**. The linear background response lives in the HZO background permittivity ε_r used by the Poisson solver (D = ε₀ε_rE + P). Do not also put a linear term into P, or the dielectric response is counted twice (spec §04: "do not count polarization charge twice"). |
| Symbols | To avoid clashing with the Landau coefficients, the NLS exponents are written **m** (field exponent; "α" in Alessandri et al. 2018) and **n** (stretch exponent; "β" there). Landau coefficients carry a subscript L. |

## 3. Model overview

```mermaid
flowchart LR
  MAT[material params<br/>registry → hzo.yaml] --> POP[DomainPopulation<br/>sampled once from seed]
  GEO[trim face area<br/>domain size] --> POP
  ES[electrostatics<br/>LocalField E_loc, dE/dP] --> K
  POP --> K[switching kernel<br/>NLS age + relay]
  ST[PolarizationState s_i, P] --> K
  SC[reliability scenario<br/>imprint, T, fatigue] --> K
  K --> ST2[new PolarizationState]
```

The model is a **multi-domain relay (Preisach-type) ensemble whose switching thresholds come from nucleation-limited switching (NLS) kinetics**. One kernel handles programming pulses, read bias, and idle (retention) intervals; they differ only in the local field and duration they feed in. Three kernel modes share the same state and population:

| Mode | Time dependence | Randomness | Use |
|---|---|---|---|
| `static_relay` | none (quasi-static thresholds) | none after sampling | major/minor loops at fixed sweep rate; textbook Preisach checks |
| `nls_deterministic` | pulse width and accumulated exposure | none after sampling | default for calibration-loop development; reproducible |
| `nls_stochastic` | same | per-domain Bernoulli draws from a counter-based RNG | Monte Carlo (E08), small-domain-count granularity, disturb statistics |

## 4. State law and domain population

### 4.1 State law

For one electrode segment with N domains:

  **P = Σᵢ wᵢ · P_s,i · sᵢ**,  sᵢ ∈ {−1, +1},  Σᵢ wᵢ = 1  (spec §05)

so −P̄_s ≤ P ≤ +P̄_s with P̄_s = Σ wᵢP_s,i. This matches `PolarizationState` (`domain_state` = sᵢ as int8, `domain_weight` = wᵢ, `P_C_per_m2` = P). The kernel recomputes P from sᵢ after every update and asserts it matches the stored value (catches serialization corruption).

**Which literature number calibrates P_s.** The relay amplitude must be the *switchable* polarization. Alessandri et al. measured exactly that: switched charge is the difference of two read pulses, which removes the linear displacement current, and their NLS fit gives P_S = 26.4 µC/cm² for an 8 nm W/HZO/W capacitor [Alessandri 2018, Fig. 3 protocol, Fig. 4 caption]. Remanent values from P–E loops are the other candidate: 2P_r ≈ 28 µC/cm² for woken-up 10 nm TiN/HZO/TiN [Koroleva 2022, Fig. 4b]. Typical reported ranges are P_r 10–40 µC/cm² [Mulaosmanovic 2021, §2.1]. Values from loops that include a dielectric slope (P_max) are **not** relay amplitudes.

### 4.2 Domain count and weights

- **Count.** N = A_face / d², with A_face the HZO area under one trim segment and d a domain/grain size. Wang et al. model a 1 µm × 240 nm FeFET with 2000 domains and a 160 nm × 34 nm FeFET with 20 domains, assuming a domain size of about 10 nm [Wang 2020, §II]. Sharifi et al. use the Deng et al. model with 10 nm × 10 nm domains [Sharifi 2021, §III-A]. For VTrim, A_face is a geometry sweep variable from workstream A. A nanosheet face is small, so **N may be of order 10–100, not thousands** (derived, illustrative: a 30 nm × 30 nm face at d = 10 nm gives N = 9). Granularity is therefore a first-order effect: one domain flip changes P by 2wᵢP_s,i.
- **Weights.** Default wᵢ = 1/N. Option: grain-size-weighted wᵢ drawn from a lognormal area distribution (an assumption; no HZO grain-size distribution was sourced in this session). PFM-guided Gaussian-mixture descriptions of HZO films exist [Hacker/Glasmann 2025, abstract] but their parameters were not accessed.
- **Amplitude spread.** Optional P_s,i spread. Fehlings et al. use σ(P_s) = 2.7 µC/cm² on a 27 µC/cm² mean for device-to-device Monte Carlo of 625 µm² capacitors [Fehlings 2025, Table 2]. Whether that applies within one small face is unknown.

### 4.3 Sampling the switching thresholds

Each domain gets a **local-field factor ηᵢ** and an optional **internal bias field E_b,i** (imprint). Its effective field is

  E_eff,i = ηᵢ · E_loc + E_b,i       (assumption: the bias is local and not scaled by η)

Distributions for ηᵢ, all with unit mean so that E_loc keeps its meaning:

| Option | Form | Source / status |
|---|---|---|
| `gb2` (default when the Alessandri parameter set is selected) | generalized beta of the second kind, f(η) = \|a\|η^(ap−1) / [b^(ap) B(p,q) (1+(η/b)^a)^(p+q)], a = 9.0986, b = 1.3935, p = 1.1101, q = 15.197 | literature [Alessandri 2018, Eq. 5]. Derived check in this session: the mean b·B(p+1/a, q−1/a)/B(p,q) evaluates to 1.000, consistent with the paper's unity-mean condition. |
| `lognormal(σ)` | ln η ~ N(−σ²/2, σ²) | assumption; sweep σ |
| `normal_Ec(μ, σ)` | for `static_relay`: E_up,i ~ N(+E_c, σ) + E_b,i, E_down,i = −(E_up,i − E_b,i) + E_b,i | assumption; mirrors common multi-domain Preisach practice [Ni 2018; Gaidhane 2022] whose exact distributions were **not** verified in this session |

Sampling is done **once per (electrode_id, seed, parameter-set hash)** and stored as an immutable `DomainPopulation` (§13). Draw order is fixed (η first, then E_b, then P_s spread), so adding a new option never changes existing populations.

## 5. Switching criterion (pulse amplitude × duration)

### 5.1 NLS kernel (literature form)

Nucleation-limited switching treats the film as independently switching regions with a distribution of switching times [Tagantsev 2002; Jo 2007, both cited via Alessandri 2018, not fetched]. The form fitted to HZO by Alessandri et al. [Alessandri 2018, Eqs. 1–3]:

- single region: p(t) = 1 − exp[−(t/τ)ⁿ]
- field law: τ(E) = τ∞ · exp[(E_a/E)ᵐ]
- ensemble: P(E_ext, t) = −P_S + 2P_S ∫ p(t, τ(E_a, ηE_ext)) f(η) dη

Fitted values for the 8 nm W/HZO/W film: P_S = 26.4 µC/cm², τ∞ = 236 ns, E_a = 2.42 MV/cm, m = 3.73, n = 2.06, over 200 ns–7.6 ms and 0.8–2 V pulses [Alessandri 2018, Fig. 4]. These are registry rows `hzo.*.src1` and are **one sample's fit**. Treat τ∞ in particular as setup-specific: a 2025 preprint reports a material-limited switching time of about 210 ps in nanoscale polycrystalline HZO capacitors [Chiang 2025, abstract].

**Temperature extension.** Wang et al. use τ = τ₀ · exp[(T_ref/T)(E_a/E_FE)^α] together with the classical-nucleation picture τ = τ₀ exp(ΔG*/k_BT) [Wang 2020, Figs. 1 and 3a; form read from extracted figure text, confirm against the figure before implementing]. VTrim adopts

  τ(E, T) = τ∞ · exp[(T_ref/T) · (E_a/|E|)ᵐ]

with T_ref = the fit temperature of the parameter set. Alessandri et al. do not state a measurement temperature in the text read, so **T_ref is `unresolved`**. Using 300 K is an explicit, labelled assumption.

**Model debate.** The NLS interpretation is not settled. A 2026 preprint argues that KAI and NLS rely on a constant-field assumption and proposes a dynamic-field nucleation-and-growth model [Liang 2026, abstract]. VTrim keeps NLS because it has a published HZO parameter set and a natural multi-domain form, and records this as a limitation.

### 5.2 Accumulation across pulses (cumulative exposure)

Wang et al. compute, per domain and time step, the conditional probability P(t < t_s < t+Δt | t_s > t) = 1 − exp[(t/τᵢ)^β − ((t+Δt)/τᵢ)^β], and attribute retention loss to the accumulation of switching probability under the depolarization field [Wang 2020, Fig. 3a and §III]. The Deng et al. model is described as capturing "scalability, variation, stochasticity, and accumulation" with per-domain Monte Carlo [Wang 2020, §II; Deng 2020, primary not read].

VTrim generalizes this to time-varying fields with a per-domain **normalized age** aᵢ ≥ 0:

  aᵢ ← aᵢ + Δt / τ(E_eff,i, T)  only while E_eff,i opposes sᵢ (sign(E_eff,i) = −sᵢ)

  P_switch,step = 1 − exp(a_oldⁿ − a_newⁿ)

For a constant field this reproduces Wang's conditional probability exactly. For varying fields it is the standard cumulative-exposure assumption (**assumption**; flag it in results). Rules:

1. E_eff,i = 0 or field favouring sᵢ: no accumulation (τ → ∞). This guarantees the spec's zero-field test.
2. After a flip, aᵢ resets to 0.
3. Optional relaxation aᵢ ← aᵢ·exp(−Δt_off/τ_relax) between pulses (**assumption**, default off). Phase-field work shows accumulated polarization depends on pulse on/off times [Saha 2019], and accumulative reversal in nanoscale FeFETs is reported experimentally [Mulaosmanovic 2018, abstract only], but no HZO value for τ_relax was sourced.

### 5.3 Deterministic limit: pulse-width-indexed relay thresholds

In `nls_deterministic` mode a domain flips when its age reaches the median, aᵢ ≥ (ln 2)^(1/n). For a single rectangular pulse of width t_p at constant field, this is a relay with a **pulse-width-dependent coercive field**:

  E_c,i(t_p, T) = (E_a/ηᵢ) / { (T/T_ref)·ln[ t_p / (τ∞ (ln 2)^(1/n)) ] }^(1/m),  valid for t_p > τ∞(ln 2)^(1/n)

(derived here by inverting §5.1; to be unit-tested, §15). This links the two classic pictures: Preisach thresholds are NLS median times, so loops measured at different sweep rates map onto different relay thresholds.

**Derived (illustrative)** from the Alessandri parameter set at η = 1, T = T_ref:

| t_p | 1 µs | 10 µs | 100 µs | 1 ms |
|---|---|---|---|---|
| E_c(t_p) | 2.13 MV/cm | 1.68 MV/cm | 1.48 MV/cm | 1.36 MV/cm |

The minimum width for a median flip at any field is τ∞(ln 2)^(1/n) ≈ 198 ns. This is a property of one fitted 8 nm capacitor, not a VTrim prediction. It illustrates that a decade of pulse width is worth roughly 0.1–0.4 MV/cm of field, which is the trade-off the calibration controller can exploit.

### 5.4 Static relay mode

`static_relay` uses fixed thresholds (E_up,i, E_down,i) with E_up,i > E_down,i: flip up when E_eff,i ≥ E_up,i, flip down when E_eff,i ≤ E_down,i. These come from §4.3 or from §5.3 evaluated at a reference pulse width. It reproduces classical Preisach properties (return-point memory, wiping out) and is the reference for minor-loop tests.

### 5.5 KAI

The Kolmogorov–Avrami–Ishibashi form P(t) = P_S[1 − exp(−(t/t₀)ⁿ)] with a single t₀ is the N = 1, η ≡ 1 special case of §5.1. It is kept only as a regression check.

## 6. Minor loops, partial states and history

- **Partial states.** Any pulse that ages only part of the population leaves an intermediate P. In deterministic mode the reachable levels are P̄_s·(2k/N − 1) for equal weights, so the **trim resolution (LSB) is 2P_s/N times the coupling K** (derived). With N ≈ 10 this is coarse. That is the strongest argument for segmented faces or larger trim areas, to be quantified in E03/E07.
- **History.** Two identical pulses from different prior states give different results, because thresholds and ages differ (spec "history dependence").
- **Minor loops.** In `static_relay` mode, nested minor loops close (return-point memory). In NLS modes, ages make loops drift under repeated cycling (accumulation). This is physical per §5.2, but it means the wiping-out property is tested only in `static_relay` mode.
- **Analogous evidence (FeFETs, not VTrim).** More than 64 intermediate V_T states in a W = L = 1 µm HfO2 FeFET, and abrupt, "in some cases even digital" switching in scaled devices [Mulaosmanovic 2021, §2.1, §2.3]. Single-domain switching becomes visible with about 20 domains [Wang 2020, §II]. Write-verify programming of 2- and 3-bit FeFET cells [Sharifi 2021, Fig. 4] is prior art for any VTrim program-verify scheme.

## 7. Coupling to the local field (not the applied voltage)

The FE package **never computes E = V/t_HZO**. The spec requires the local HZO field from electrostatics (spec §05). The trim stack (trim metal / HZO / dielectric / Si) is MFIS-like, so the applied voltage divides between HZO, dielectric and semiconductor. The divider also changes as P changes.

### 7.1 What electrostatics provides

`LocalField(electrode_id, E_V_per_m)` today carries one scalar. Proposed optional additions (contract change, §13.3):

- `dE_dP_m_per_F`: ∂E_loc/∂P at the current state and bias (units V·m/C = m/F), obtained from two solves. This gives the depolarization feedback.
- `E_domain_V_per_m`: per-domain field array when the solver resolves field nonuniformity across the face (corners, edges). When present, the η spread should be reduced so that disorder is not double counted.

### 7.2 Self-consistent update within a pulse

Split each pulse into K sub-steps (adaptive: max |ΔP| per sub-step ≤ ΔP_tol). At each sub-step,
E_loc(P) = E₀ + (dE/dP)·(P − P₀), update ages, flip, recompute P. Without `dE_dP`, run with K = 1 and record `field_feedback="none"` in the result.

### 7.3 Depolarization: why it matters for a trim wall

For a ferroelectric of thickness t_f and background permittivity ε_f in series with a linear dielectric (capacitance per area C_d), with both outer plates at the same potential and no free interface charge, D-continuity gives (derived, textbook electrostatics):

  E_dep = −(P / ε₀ε_f) · C_f/(C_f + C_d),  C_f = ε₀ε_f/t_f

**Derived (illustrative)**: with P = 0.14 C/m² and ε_f = 30 (both from Koroleva 2022), the prefactor P/(ε₀ε_f) ≈ 5.3 MV/cm. Even a divider factor of 0.2–0.5 gives about 1–2.6 MV/cm, which is comparable to the 0.8–2.0 MV/cm coercive range [Park 2018]. The review literature reaches the same conclusion for FeFETs: in a typical HfO2 MFIS FeFET, E_dep and E_c are "comparable" [Mulaosmanovic 2021, §4.2]. Real devices also have semiconductor screening and trapped charge, so the actual value must come from E01 with the chosen screening model. The FE package only consumes it. Retention (§12.1) is this field acting through the §5.2 kernel.

### 7.4 Read and idle boundary

The spec requires the trim-terminal read boundary to be defined (grounded, floating or other; spec §08). Whichever it is, the FE package receives the resulting E_loc. A VTrim-specific consequence: **logic-gate swings couple into the HZO wall through the channel**. Every logic transition is a small "pulse" seen by the trim wall. The read-disturb scenario (§12.4) must include this gate-coupled field from E01, not only explicit trim-terminal reads.

## 8. Deterministic vs stochastic switching; seeding

- `nls_deterministic`: no random numbers after population sampling. Identical inputs give identical outputs, bit for bit.
- `nls_stochastic`: each domain flips with P_switch,step drawn as uᵢ < P_switch,step. Random numbers come from a **counter-based stream**, `numpy.random.default_rng([seed, electrode_key, pulse_count, substep])`, with electrode_key a stable 32-bit hash of `electrode_id`. A draw therefore depends only on (seed, electrode, pulse index, sub-step), so no RNG state needs to be serialized, and save/reload reproduces the next pulse exactly (spec Serialization test).
- Seeds come from the experiment seed registry (spec §09). The population seed and the switching seed are separate entries, so the same population can be replayed with different switching noise.

## 9. Serialization format

> **Authoritative layout:** [`schemas/fe_state.schema.json`](../../schemas/fe_state.schema.json), `schema_version` 1.0.0 (ADR 0003 A15, FE migration PR). It adds top-level `population_sha256` and `model_state`, and `model_id` no longer carries a hash. The block below is the original illustrative draft.

One JSON document per electrode segment (arrays as JSON lists: Python's `repr`-based float output round-trips float64 exactly; switch to a sidecar `.npz` only if N > 10⁴):

```json
{
  "schema": "vtrim.fe_state", "schema_version": "0.1.0",
  "model_id": "nls_relay", "model_version": "0.1.0", "mode": "nls_deterministic",
  "electrode_id": "trim_n",
  "population": {
    "seed": 42, "n_domains": 9, "sha256": "<hash of arrays + params>",
    "weight": [...], "Ps_C_per_m2": [...], "eta": [...], "E_bias_V_per_m": [...],
    "kinetics": {"tau_inf_s": null, "Ea_V_per_m": null, "m": null, "n": null, "T_ref_K": null},
    "parameter_ids": ["hzo.saturation_polarization", "..."],
    "classification": {"hzo.saturation_polarization": "literature", "...": "assumed"}
  },
  "state": {"domain_state": [1, -1, ...], "P_C_per_m2": 0.0, "last_update_s": 0.0, "pulse_count": 0,
            "population_sha256": "<same as population.sha256>",
            "model_state": {"age": [...], "switch_events": [0], "programming_exposure_s": [0.0]}},
  "switching_seed": 7,
  "scenario": {"id": "ideal", "parameters": {}},
  "units": "SI"
}
```

Rules: unknown keys and units are errors. `kinetics` values are `null` until resolved, and loading then raises `UnresolvedParameterError` unless an assumed scenario is explicitly enabled (`vtrim.core.provenance`). The `sha256` is checked on load. `state` mirrors `PolarizationState` in the ADR 0002 shape (`population_sha256` and `model_state` are ⟨pending⟩ names, §13). Everything needed to reproduce the next pulse is in the file, and nothing lives only in backend memory. ADR 0002 defers on-disk state schemas to their own reviewed issue, so this layout is a proposal for that issue. The NLS parameter-ID names above are proposals and are not yet in `hzo.yaml`.

## 10. Optional Landau–Khalatnikov (LK) backend

Spec form (spec §05): **γ_L dP/dt = E − α_L P − β_L P³ − δ_L P⁵**, i.e. γ_L dP/dt = −∂F/∂P with

  F(P) = (α_L/2)P² + (β_L/4)P⁴ + (δ_L/6)P⁶ − E·P

| Coefficient | SI unit (derived by dimensional analysis) | Note |
|---|---|---|
| α_L | m/F (= V·m/C) | α_L < 0 for a ferroelectric |
| β_L | m⁵/(F·C²) | |
| δ_L | m⁹/(F·C⁴) | |
| γ_L | Ω·m (= V·m·s/C) | kinetic ("viscosity") coefficient |

**Convention trap.** Many papers write F = αP² + βP⁴ + γP⁶, so E = 2αP + 4βP³ + 6γP⁵. Their coefficients map to the spec's as α_L = 2α, β_L = 4β, δ_L = 6γ. Record the source convention with every imported coefficient. Some papers use a normalized form: Saha et al. write a normalized time-dependent Landau–Ginzburg equation with P_n = P/P_C, E_n = E/E_C and a gradient term [Saha 2019, Eq. 1]. Convert to SI before use.

Single-domain checks (derived, δ_L = 0): P_r = √(−α_L/β_L) and |E_c| = 2(−α_L)^(3/2) / (3√3 · √β_L). Use these as unit tests.

**Limits.** Single-domain LK cannot produce partial retained states or history, and it fails to explain measured trends in HZO–dielectric stacks, which multi-domain phase-field simulations attribute to reverse-domain formation [Saha 2021, abstract]. The LK backend is therefore a **cross-check only** (loop shape, units, solver coupling) and is not used for trim programming. P in the LK backend is the spontaneous part, so the background ε_r in Poisson must not also contain the α_L response. No HZO LK coefficients were extracted in this session (the Saha 2021 parameter table is an image that was not read), so all LK coefficients are `unresolved`.

## 11. Programming energy

Report ∫V·I dt only when a terminal current exists (spec §05). Otherwise report the labelled approximation E_prog ≈ A·V·ΔP_switched + ½·C_lin·V² per pulse (capacitive estimate; flag `energy_method="capacitive_estimate"`). Track programming energy separately from sense-amplifier energy (spec §07).

## 12. Reliability scenarios (E09): parameterized sensitivity only

Every scenario is **off by default**, is driven by explicit parameters stored in the manifest, reports results only at the elapsed times actually simulated, and never emits a lifetime, "10-year" or extrapolated figure. Literature statements quoted below are context, not VTrim inputs, until the team freezes them.

### 12.1 Retention (depolarization-driven drift)

- **Mechanism.** §5.2 aging under E_loc at hold bias, where E_loc includes E_dep(P) from electrostatics (§7.3), at temperature T, for an explicit list of elapsed times.
- **Parameters.** hold-bias field map, T_K, times_s, kinetics set, field-feedback on/off.
- **Context.** Scaled FeFETs show step-wise, single-domain retention loss at 300 K that disappears at 4 K, attributed to thermally activated accumulation under the depolarization field [Wang 2020, Figs. 7–8]. In MFM TiN/HZO/TiN capacitors, imprint rather than depolarization was found to dominate retention loss, assessed with 85 °C bakes of 1, 7 and 50 days [Koroleva 2022, §3, Fig. 5]. An epitaxial HZO capacitor paper reports 10-year *extrapolations* that depend on write voltage [Lyu 2019 ACS AMI, Fig. 3]. VTrim does not reuse such extrapolations.
- **Output.** P(t), ΔVth(t) via K, and the domain-flip count at each requested time.

### 12.2 Imprint

- **Mechanism.** Internal bias E_b(t, T) added to E_eff (§4.3). Assumed form E_b(t) = E_b0 + k_imp·log₁₀(1 + t/t_imp), signed toward the stored state (**assumption**). Imprint is "the tendency of a ferroelectric to stabilize the state it is stored in", leading to "loss of retention of the opposite state" [Park 2018, reliability section].
- **Candidate magnitudes (sweep bounds).** As-grown imprint below about 400 kV/cm in epitaxial HZO [Lyu 2019 ACS AEM, Fig. 5 text]. A fitted built-in offset of 0.2 MV/cm in a compact model [Fehlings 2025, Table 1].
- **Output.** Asymmetry between + and − trim retention and a change in the pulse needed to re-trim.

### 12.3 Wake-up, fatigue and endurance

- **Mechanism.** (a) *Wake-up*: a pristine population with a split (pinched) threshold distribution, i.e. two sub-populations with opposite E_b, which merges with switch events. Pristine films show two switching-current peaks that merge during cycling, followed by fatigue [Park 2018, Fig. 5]. (b) *Fatigue*: P_s,i scaled by g(N_switch) (assumed monotone, user-specified table). (c) *Endurance*: a hard limit N_bd treated as a failure status, not as a gradual drift.
- **Context values (registry).** About 4×10⁸ cycles to breakdown at 3 MV/cm, 3 µs [Koroleva 2022, Fig. 8]. Epitaxial films: rupture after 10⁵ cycles at 5.0 V and 10⁸ at 4.5 V; at 4.0 V no rupture up to 10⁹ cycles, but 2P_r fell to 2 µC/cm² [Lyu 2019 ACS AMI, Fig. 4]. Best reported doped-HfO2 endurance as of 2018: 4×10¹⁰ [Park 2018]. Wake-up protocols in the papers read: 500 triangular cycles [Alessandri 2018] and 10⁵ cycles at 3 MV/cm [Koroleva 2022].
- **VTrim relevance.** A trim is written a few to a few hundred times, far below these cycle counts, so endurance is unlikely to limit it. **Wake-up is the bigger issue**, because a pristine wall may not behave like the woken-up films the parameters come from. Wake-up is reported to depend on total pulse time rather than cycle count [Park 2018, citing Starschich]. The scenario must state whether the population is pristine or woken up.

### 12.4 Read and logic disturb

- **Mechanism.** Repeated small fields (explicit trim reads and gate-coupled logic toggles, §7.4) accumulate age (§5.2). Parameters: E_read (or a per-toggle field from E01), t_read, N_events, duty cycle, T.
- **Context.** Accumulative polarization reversal in nanoscale FeFETs [Mulaosmanovic 2018, abstract]. Phase-field accumulation under sub-coercive pulses (0.8 E_c) that saturates at an intermediate value [Saha 2019].
- **Output.** P and ΔVth versus N_events. A test asserts that zero read field gives zero drift.

### 12.5 Temperature

- **Kinetics.** τ(E, T) from §5.1. Lower T slows switching and higher T speeds both programming and disturb. FeFET data show a reduced memory window and delayed switching at 80–200 K [Wang 2020, Figs. 4–6].
- **Coercive field.** For 22 nm HZO, |E_c| decreases with temperature while P_max stays nearly unchanged [Nam 2026, Fig. 2a].
- **Phase stability (critical).** Thin HZO undergoes a reversible ferroelectric→antiferroelectric transition at 120 °C (7 nm) and 180 °C (11 nm). The onset is above 300 °C for 22 nm, and a 5 nm film transitions below room temperature [Nam 2026, Fig. 2, Fig. S3 text; W electrodes, 350 °C RTA]. An AFE wall has no remanence, so the trim would vanish. Scenario: P_s,i → 0 (or AFE relay with zero remanence) for T > T_FE→AFE(t_HZO). This is process-specific and parameterized by thickness.

### 12.6 Variability

Population re-sampling per Monte Carlo sample (N, η, P_s spread, E_b spread) using paired seeds (spec §09). FeFET analogy: PFM-guided Monte Carlo of short-channel HZO FeFETs gives V_T variations of up to about 400 mV for high and low states [Hacker/Glasmann 2025, abstract]. Closed-loop trim is meant to absorb static variation. The scenario quantifies what remains: LSB granularity, range limits and post-trim drift.

## 13. Pseudo-API mapped to `FerroelectricBackend`

### 13.0 Contract status (read first)

`src/vtrim/core/interfaces.py` is still the **unfrozen v0.1 draft**: `program(state, pulse, field, temperature_K) -> PolarizationState`, and `PolarizationState` has no population identity and no model-state slot. [ADR 0002](../decisions/0002-interface-v0.1-freeze.md) (status **proposed**, owner unassigned) would, before the freeze:

- add a population hash and an explicitly serialized model-state mapping to `PolarizationState` (ADR item 3);
- wrap the result as `FerroelectricResult(state | None, status: SimStatus, diagnostics)` (item 4);
- pass device polarization as `tuple[PolarizationState, ...]` keyed by `electrode_id` (item 1);
- require `Bias.temperature_K` explicitly (item 7).

The ADR also rejects keeping cumulative FE state in backend memory. The pseudo-API below **targets the ADR 0002 shape**. Field names marked ⟨pending⟩ are placeholders until the workstream E owner fixes them. §13.2 says what works if the ADR is rejected, and §13.3 lists every mismatch.

### 13.1 Pseudo-API (targets ADR 0002)

```python
# src/vtrim/core/interfaces.py  (shape per ADR 0002; names pending approval)
@dataclass(frozen=True)
class PolarizationState:
    electrode_id: str; model_id: str
    domain_state: npt.NDArray[np.int8]; domain_weight: FloatArray
    P_C_per_m2: float; last_update_s: float; pulse_count: int
    population_sha256: str | None             # ⟨pending⟩ ADR 0002 item 3
    model_state: Mapping[str, FloatArray]      # ⟨pending⟩ e.g. {"age": (N,), "switch_events": (1,),
                                               #   "programming_exposure_s": (1,)}

@dataclass(frozen=True)
class FerroelectricResult:                     # ADR 0002 item 4
    state: PolarizationState | None            # None on failure/unavailable, never a plausible fake
    status: SimStatus
    diagnostics: Mapping[str, object]          # e.g. n_substeps, field_feedback, flips, scenario_id

class FerroelectricBackend(Protocol):
    def program(self, state: PolarizationState, pulse: Pulse,
                field: LocalField, temperature_K: float) -> FerroelectricResult: ...

# src/vtrim/ferroelectric/state.py
@dataclass(frozen=True)
class NLSKinetics:            # all SI; values come from Parameter.si(), never literals
    tau_inf_s: float; Ea_V_per_m: float; m: float; n: float; T_ref_K: float

@dataclass(frozen=True)
class DomainPopulation:       # immutable, sampled once
    electrode_id: str; model_id: str; seed: int
    weight: FloatArray; Ps_C_per_m2: FloatArray; eta: FloatArray; E_bias_V_per_m: FloatArray
    kinetics: NLSKinetics | None          # None in static_relay mode
    E_up_V_per_m: FloatArray | None; E_down_V_per_m: FloatArray | None
    parameter_ids: tuple[str, ...]; sha256: str

def sample_population(params: Mapping[str, Parameter], area_m2: float, domain_size_m: float,
                      electrode_id: str, seed: int, eta_dist: str = "gb2",
                      allow_assumed: bool = False) -> DomainPopulation: ...
def initial_state(pop: DomainPopulation, s0: int = -1) -> PolarizationState: ...
def polarization(pop: DomainPopulation, s: npt.NDArray[np.int8]) -> float: ...   # state law

# src/vtrim/ferroelectric/preisach.py
class NLSRelayBackend:                    # satisfies FerroelectricBackend; holds only immutable config
    def __init__(self, population: DomainPopulation, mode: Literal[
                 "static_relay", "nls_deterministic", "nls_stochastic"],
                 switching_seed: int | None = None, dP_tol_C_per_m2: float | None = None,
                 scenario: "ReliabilityScenario | None" = None) -> None: ...
    def program(self, state, pulse, field, temperature_K) -> FerroelectricResult:
        # 0. programmer errors raise: electrode_id mismatch among state/pulse/field,
        #    state.population_sha256 != population.sha256, invalid s_i or weights
        # 1. unresolved kinetics without an allowed assumed scenario -> status UNAVAILABLE, state None
        # 2. E_eff_i = eta_i * field.E_V_per_m + E_bias_i (+ scenario imprint)
        # 3. read ages from state.model_state; update over pulse.duration_s (sub-steps if dE/dP given)
        # 4. flip domains (deterministic median or counter-based RNG draw, §8)
        # 5. scenario breakdown (endurance) -> status FAILED, state None
        # 6. return FerroelectricResult(new state: P from state law, last_update_s += duration,
        #    pulse_count += 1, updated model_state; status OK). The backend keeps no mutable state;
        #    pulse.voltage_V is recorded in diagnostics, never converted to a field.
        ...

# src/vtrim/ferroelectric/pulses.py
def pulse_train(electrode_id: str, voltages_V: Sequence[float], widths_s: Sequence[float]) -> list[Pulse]: ...
def major_loop(backend, state, fields_V_per_m, width_s) -> tuple[FloatArray, FloatArray]: ...   # E02
def minor_loop(backend, state, E_turning_points, width_s) -> tuple[FloatArray, FloatArray]: ...

# src/vtrim/ferroelectric/landau.py  (optional, lazy)
class LKBackend:  # satisfies FerroelectricBackend; single domain; cross-check only
    def __init__(self, alpha_L, beta_L, delta_L, gamma_L, convention: Literal["spec", "F=aP2+bP4+cP6"]): ...

# src/vtrim/reliability/{retention,endurance,variability}.py
@dataclass(frozen=True)
class ReliabilityScenario:
    scenario_id: str; classification: Classification     # "assumed" unless fitted
    imprint: ImprintLaw | None; fatigue: FatigueTable | None; wakeup: WakeupModel | None
    fe_afe: PhaseStabilityModel | None; relax_tau_s: float | None

def retention_trace(backend, state, hold_field: LocalField, temperature_K: float,
                    elapsed_s: Sequence[float]) -> RetentionTrace: ...   # explicit times only
def disturb_trace(backend, state, event_field: LocalField, event_width_s: float,
                  n_events: Sequence[int], temperature_K: float) -> DisturbTrace: ...
def endurance_trace(backend, state, cycle_pulse: Pulse, cycle_field: LocalField,
                    n_cycles: Sequence[int]) -> EnduranceTrace: ...   # status "failed" at N_bd
```

Multi-electrode devices (ADR 0002 item 1): the backend programs **one** state per call. The runner selects the state whose `electrode_id` equals `pulse.electrode_id` from the device's `tuple[PolarizationState, ...]`: two states for V1, one for V2, none for B0/B1. Programming a device with no FE state is a runner error, not an FE result.

### 13.2 If ADR 0002 is rejected (current draft frozen as is)

- `static_relay` and *non-accumulating* `nls_deterministic` (each pulse evaluated from age 0, §5.3 thresholds) work with the draft `PolarizationState` unchanged.
- Accumulating modes (§5.2, and so the retention and disturb scenarios of §12.1 and §12.4) **cannot be represented exactly**. Following ADR 0002's rejection of backend-only caches, they are **not** emulated with hidden backend memory; they report as unavailable (`SimStatus.UNAVAILABLE` in scenario helpers, or a documented exception from `program`).
- Without a result status, `program` must raise for unresolved parameters (`UnresolvedParameterError`) and for scenario breakdown. Reliability helpers still return traces carrying a `SimStatus`.

### 13.3 Mismatches between this doc and the current draft contract

| # | Need in this doc | Current draft (`interfaces.py`) | Covered by ADR 0002? | Proposed change |
|---|---|---|---|---|
| 1 | Population identity on the state (§4.3, §9) | absent | yes (item 3) | `population_sha256: str` ⟨pending⟩ |
| 2 | Per-domain ages and counters (§5.2) | absent | yes (item 3) | `model_state: Mapping[str, FloatArray]` ⟨pending⟩ |
| 3 | Failure/unavailable status from `program` (§13.1 steps 1 and 5) | returns bare `PolarizationState` | yes (item 4) | `FerroelectricResult` |
| 4 | Several FE states per device (V1) | single state per solve/extract | yes (item 1) | tuple keyed by `electrode_id` |
| 5 | Explicit temperature (§5.1, §12.5) | `program` already takes `temperature_K`; `Bias` defaults to 300 K | yes (item 7) | runner passes `Bias.temperature_K` through; FE adds no default |
| 6 | Depolarization feedback ∂E/∂P (§7.1–7.2) | `LocalField` has one scalar | **no** | new optional `LocalField.dE_dP_m_per_F: float \| None` (needs its own issue/ADR, owners A + B) |
| 7 | Per-domain field map (§7.1) | one scalar | **no** | new optional `LocalField.E_domain_V_per_m: FloatArray \| None` (same issue as #6) |
| 8 | On-disk FE state file (§9) | none | ADR defers to "its own reviewed issue" | `vtrim.fe_state` JSON (§9) proposed for that issue |

Changes #6–#8 are proposals of this document only. Each needs workstream E approval and a migration note in docs/INTERFACES.md. Until #6 lands, runs use `field_feedback="none"` (§7.2) and say so in the manifest.

## 14. Literature anchors and FeFET analogies (context, not VTrim evidence)

| Quantity | Candidate values (registry IDs) | Notes |
|---|---|---|
| Switchable / remanent P | 26.4 µC/cm² (P_S, NLS fit, 8 nm W/HZO/W); 2P_r ≈ 28 µC/cm² (10 nm TiN/HZO/TiN, woken up); P_r 18 µC/cm² (9.5 nm epitaxial) | `hzo.saturation_polarization.src1`, `hzo.remanent_polarization.src1/.src2` |
| Coercive field | about 1.5 MV/cm (TiN/HZO/TiN); family range 0.8–2.0 MV/cm | `hzo.coercive_field_magnitude.*` |
| Thickness | most robust around 10 nm [Mulaosmanovic 2021]; E_c ∝ t^(−0.61) in *epitaxial* films only [Lyu 2019 ACS AEM, Fig. 6d] | `hzo.thickness_nominal.review_src1`, `hzo.coercive_field_thickness_exponent.src1` |
| Background permittivity | about 30 | `hzo.relative_permittivity.src1` |
| Kinetics | τ∞ 236 ns, E_a 2.42 MV/cm, m 3.73, n 2.06 | `hzo.switching_time_constant.src1`, `hzo.nls_*` |
| Phase stability | FE→AFE at 120 °C (7 nm), 180 °C (11 nm) | `hzo.fe_afe_transition_temperature.*` |
| Dielectrics | Si 11.9 (range 11.7–11.9), SiO2 3.9, HfO2 25 (range 16–40), all from secondary compilations | `si./sio2./hfo2.relative_permittivity.src1` |

**FeFET memory window is an analogy only.** The FeFET memory window is estimated as MW = 2E_c·t_Fe [Park 2018]. That gives a maximum of about 2 V for E_c = 1 MV/cm and t_F = 10 nm, with measured windows mostly below the bound [Mulaosmanovic 2021, §2.1, §4.1]. A FeFET reads through the ferroelectric gate itself. VTrim reads through a separate logic gate, and the shift is ΔVth ≈ K·ΔP set by electrostatic coupling (spec §06). FeFET windows therefore do **not** bound or predict the VTrim trim range.

## 15. Test plan

Spec FE tests first (spec §05), then supporting tests. All tests use deterministic fixtures labelled `fixture`. Physics benchmarks validate the *implementation* against literature equations, not VTrim physics.

| ID | Spec test | Setup | Pass criterion | File |
|---|---|---|---|---|
| FE-S1 | Zero/read field | any population and mode, scenario `ideal`, LocalField E = 0, durations up to 10⁶ s | `domain_state` identical, P identical, ages unchanged | tests/unit/test_fe_kernel.py |
| FE-S1b | read field | `nls_deterministic`, \|E_read\| such that no age reaches the median within t_read | sᵢ unchanged; in `nls_stochastic` with the same field, the flip count equals the analytic expectation within 3σ | same |
| FE-S2 | Pulse sweep | amplitude × width grid from −saturation | \|P\| ≤ P̄_s always; P non-decreasing in amplitude and width (deterministic); large pulse gives P = +P̄_s exactly | tests/unit/test_fe_pulse_sweep.py |
| FE-S2b | History dependence | same pulse applied from two different prior states | different P (when thresholds lie between the states) | same |
| FE-S3 | Serialization | save → load → apply next pulse vs. apply next pulse without reload, all three modes | bitwise-identical `domain_state`, P, ages; sha256 verified; tampered file rejected | tests/unit/test_fe_serialization.py |
| FE-S4 | Retention scenario | `retention_trace` at given T and times | output keys equal the requested times exactly; manifest stores all parameters and classifications; no `lifetime`/`t_10yr`/extrapolation keys; status `assumed` unless all parameters are literature/fitted | tests/unit/test_reliability_scenarios.py |
| FE-U1 | — | populations of any N | Σwᵢ = 1 (1e-12); state law recomputation matches stored P | test_fe_kernel.py |
| FE-U2 | — | symmetric population, E_b = 0 | mirrored loops: P(−E; −s) = −P(E; s) | test_fe_pulse_sweep.py |
| FE-U3 | minor loops | `static_relay` | return-point memory and wiping-out hold | tests/unit/test_fe_minor_loops.py |
| FE-U4 | — | `nls_*` constant field | k pulses of width t/k give the same age as one pulse of width t (cumulative exposure) | test_fe_kernel.py |
| FE-U5 | — | §5.3 formula | applying t_p at E_c(t_p) leaves the η = 1 domain at exactly the median age (round-trip 1e-9) | test_fe_kernel.py |
| FE-P1 | E02 benchmark | N = 10⁵, GB2 η, Alessandri kinetics | ensemble P(E, t_p) matches numerical quadrature of Alessandri Eq. 3 within 3σ binomial; labelled "implementation benchmark" | tests/physics/test_fe_nls_benchmark.py |
| FE-P2 | — | N → large (10², 10³, 10⁴) | deterministic loop converges (change < 1% of P̄_s between the last two) | same |
| FE-P3 | LK | δ_L = 0 | static loop gives P_r = √(−α_L/β_L) and E_c analytic within 1%; time-step convergence | tests/physics/test_fe_lk.py |
| FE-U6 | provenance | `unresolved` kinetics | `UnresolvedParameterError`; assumed values need `allow_assumed=True` and label the run | test_fe_kernel.py |
| FE-U7 | field coupling | same Pulse, two LocalFields | different results; backend never reads `pulse.voltage_V` to compute a field | test_fe_kernel.py |
| FE-U8 | seeding | `nls_stochastic` | same seed gives identical results; different switching seed gives a different microstate with ensemble mean within CI | test_fe_kernel.py |
| FE-R1..R5 | E09 | each scenario off | identical to `ideal`; on: monotone in its knob (lower T slows switching; FE→AFE gives P_s → 0 above T_tr; zero disturb field gives zero drift; imprint shifts thresholds by E_b) | test_reliability_scenarios.py |

E02 evidence (spec §09): major/minor loops, pulse state traces and the parameter-source table generated from the registry. E09 evidence: drift, temperature, disturb and endurance traces with explicit parameters.

## 16. Proposed extensions (not yet adopted)

These are **proposals**. None is implemented, validated or claimed as novel. Each needs a decision record before adoption.

1. **NLS-indexed program-verify schedule.** Use the §5.3 inverse E_c(t_p) as a controller prior. Start with a coarse pulse (amplitude at the median threshold of the population's high-η tail), then shrink the step by holding amplitude and stepping *width* by decades. One decade moves the threshold by about 0.1–0.4 MV/cm for the Alessandri set (derived, §5.3), a finer knob than amplitude. After any overshoot, verify, then reverse direction with half-size steps. Prior art: FeFET write-verify [Sharifi 2021], and the spec's coarse-to-fine search (spec §08). The possible VTrim-specific angle is using the kinetics model as the controller's step-size map.
2. **Domain-count-aware trim sizing.** Choose trim-face area (or segmentation) so the LSB, K·2P_s/N, sits below the target offset resolution while range ≥ the mismatch tail. This is an E03/E07 design rule that falls out of §6.
3. **Write-once (few-write) trim mode with an imprint lock.** Trim at test time (with an explicit wake-up step), then do not rewrite. This sidesteps endurance (cycle counts in §12.3 are orders above need). Speculative addition: since imprint stabilizes the stored state [Park 2018], a deliberate post-trim bake might stabilize the chosen state against disturb, at the cost of re-trimmability. Must be modelled with the §12.2 imprint law and swept; there is no evidence yet that the net effect is positive.
4. **Phase-mix and thickness as a thermal-robustness knob.** Nam et al. find Hf-rich films keep ferroelectricity at higher temperature. Their Hf0.75Zr0.25O2 film showed 2P_r = 22.5 µC/cm² with no FE→AFE transition in the tested range, while thin Hf0.5Zr0.5O2 transitions at 120–180 °C [Nam 2026]. Zr-rich or AFE-like films endure longer but lose remanence [Park 2018, Fig. 9]. Proposal: sweep (composition, thickness) as a trade-off between P_s (trim range) and T_FE→AFE (trim survival) in E09, rather than fixing Hf0.5Zr0.5O2.
5. **Temperature-compensated programming and read.** Program at a recorded temperature and scale pulse width with τ(E, T) (§5.1) so the same target ΔP is reached at any calibration temperature. At read, apply the scenario's E_c(T) and P_s(T) to report a temperature coefficient of the trimmed offset.
6. **Imprint-aware asymmetric trim allocation.** Combine E_b(t) with E_dep(P) in one aging kernel. If one polarity retains better, the controller can be told to bias the trim range toward the more stable direction (for example by a factory pre-set of the wall).
7. **Gate-coupled disturb budget.** Turn §7.4 into a design metric: the maximum logic-toggle count before the trimmed offset leaves tolerance, as a function of HZO-to-gate spacing. This is a VTrim-specific reliability figure that FeFET literature does not provide.

## 17. Open questions and unresolved decisions

- HZO thickness, electrode metal (TiN, W) and thermal budget for the trim wall. These set P_s, E_c, wake-up behaviour and T_FE→AFE. The literature values above come from different processes.
- Is there an interlayer between HZO and the channel-side dielectric, and what screening model does E01 use? Together these determine E_dep (§7.3).
- The trim-terminal state during read and logic operation (grounded, floating or biased).
- T_ref for the Alessandri kinetics, and whether a single parameter set is acceptable or a sweep is required.
- Domain size for small faces (about 10 nm is a modelling assumption in the cited work, not a measurement).
- Acceptance of ADR 0002 (state self-containment, `FerroelectricResult`). Without it, accumulation-based retention and disturb scenarios are unavailable (§13.2). The `LocalField` extensions (§13.3 #6–#7) are not covered by ADR 0002 and need their own decision.
- Whether to model wake-up explicitly or assume a woken-up wall (and state this as a process assumption).

## Sources

Access notes: **[full text]** read in this session; **[abstract/metadata]** only the abstract or bibliographic record was read; **[cited via X]** known only from a reference list, not fetched. A DOI here is not evidence that VTrim works.

1. [Alessandri 2018] C. Alessandri, P. Pandey, A. Abusleme, A. Seabaugh, "Switching Dynamics of Ferroelectric Zr-Doped HfO2," *IEEE Electron Device Lett.* 39(11), 1780–1783 (2018). DOI 10.1109/LED.2018.2872124. [full text, author copy at strand.nd.edu]
2. [Wang 2020] Z. Wang, M. M. Islam, P. Wang, S. Deng, S. Yu, A. I. Khan, K. Ni, "Depolarization Field Induced Instability of Polarization States in HfO2 Based Ferroelectric FET," *IEDM* 2020. DOI 10.1109/IEDM13553.2020.9372098. [full text, NSF PAR 10243509]
3. [Deng 2020] S. Deng, G. Yin, W. Chakraborty, S. Dutta, S. Datta, X. Li, K. Ni, "A Comprehensive Model for Ferroelectric FET Capturing the Key Behaviors: Scalability, Variation, Stochasticity, and Accumulation," *Symp. VLSI Technology* 2020. DOI 10.1109/VLSITechnology18217.2020.9265014. [metadata via Crossref; model described per Wang 2020 and Sharifi 2021; primary not read. Note: Wang 2020 lists this as "K. Ni et al."; Crossref gives S. Deng as first author.]
4. [Ni 2018] K. Ni, M. Jerry, J. A. Smith, S. Datta, "A Circuit Compatible Accurate Compact Model for Ferroelectric-FETs," *Symp. VLSI Technology* 2018. DOI 10.1109/VLSIT.2018.8510622. [metadata only; model details not verified]
5. [Hacker/Glasmann 2025] C. Hacker, C. McGinn, A. Glasmann, W. Sarney, S. Najmaei, "Analysis of Short-Channel Hafnia-Based FeFET Device Variability Guided by Piezoresponse Force Microscopy," 2025. DOI 10.1109/TED.2025.3611907. [abstract via NIST publication page. The spec cites this as "Glasmann et al."; the NIST record lists Hacker as first author and gives the venue as "IEEE Circuits & Devices" vol. 72 no. 11, while the DOI prefix indicates IEEE Trans. Electron Devices. Confirm before citing in the submission.]
6. [Koroleva 2022] A. A. Koroleva, A. G. Chernikova, S. S. Zarubin, E. Korostylev, R. R. Khakimov, M. Yu. Zhuk, A. M. Markeev, "Retention Improvement of HZO-Based Ferroelectric Capacitors with TiO2 Insets," *ACS Omega* 7(50), 47084–47095 (2022). DOI 10.1021/acsomega.2c06237. CC BY-NC-ND 4.0. [full text via Europe PMC]
7. [Lyu 2019 ACS AMI] J. Lyu, I. Fina, J. Fontcuberta, F. Sánchez, "Epitaxial Integration on Si(001) of Ferroelectric Hf0.5Zr0.5O2 Capacitors with High Retention and Endurance," *ACS Appl. Mater. Interfaces* 11, 6224 (2019). DOI 10.1021/acsami.8b18762. [full text, arXiv:1902.05504]
8. [Lyu 2019 ACS AEM] J. Lyu, I. Fina, R. Solanas, J. Fontcuberta, F. Sánchez, "Growth Window of Ferroelectric Epitaxial Hf0.5Zr0.5O2 Thin Films," *ACS Appl. Electron. Mater.* 1, 220 (2019). DOI 10.1021/acsaelm.8b00065. [full text, arXiv:1902.10335]
9. [Park 2018] M. H. Park, Y. H. Lee, T. Mikolajick, U. Schroeder, C. S. Hwang, "Review and perspective on ferroelectric HfO2-based thin films for memory applications," *MRS Commun.* 8, 795–808 (2018). DOI 10.1557/mrc.2018.175. [full text PDF, Cambridge Core]
10. [Mulaosmanovic 2021] H. Mulaosmanovic, E. T. Breyer, S. Dünkel, S. Beyer, T. Mikolajick, S. Slesazeck, "Ferroelectric field-effect transistors based on HfO2: a review," *Nanotechnology* 32, 502002 (2021). DOI 10.1088/1361-6528/ac189f. [full text HTML, IOP; equations rendered as images were not read]
11. [Nam 2026] K. Nam, Z. Lin, T. R. Kim, C. Niu, S. Lee, S. Huang, J. Lu, C. Liu, S. K. Gupta, H. Wang, P. D. Ye, "In Situ Study of the Ferroelectric−Antiferroelectric Phase Transition in Hf1−xZrxO2 at Elevated Temperatures up to 600 °C," *Nano Lett.* 26, 6386–6393 (2026). DOI 10.1021/acs.nanolett.6c00781. [full text, author page; supporting Fig. S3 not read, only the main-text statement]
12. [Fehlings 2025] L. Fehlings, M. H. Ali, P. Gibertini, E. A. Gallicchio, U. Ganguly, V. Deshpande, E. Covi, "Heracles: A HfO2 Ferroelectric Capacitor Compact Model for Efficient Circuit Simulations," arXiv:2410.07791v2 (2025), preprint. DOI 10.48550/arXiv.2410.07791. [full text HTML]
13. [Saha 2021] A. K. Saha, M. Si, P. D. Ye, S. K. Gupta, "Multi-domain Polarization Switching in Hf0.5Zr0.5O2-Dielectric Stack: The Role of Dielectric Thickness," arXiv:2105.04647 (related DOI 10.1063/5.0056448). [full text; parameter table is an image, not read]
14. [Saha 2019] A. K. Saha, K. Ni, S. Dutta, S. Datta, S. Gupta, "Phase Field Modeling of Domain Dynamics and Polarization Accumulation in Ferroelectric HZO," arXiv:1901.07121. [full text, ar5iv; coefficient values are in a supplement not read]
15. [Mulaosmanovic 2018] H. Mulaosmanovic, T. Mikolajick, S. Slesazeck, "Accumulative Polarization Reversal in Nanoscale Ferroelectric Transistors," *ACS Appl. Mater. Interfaces* 10(28), 23997–24002 (2018). DOI 10.1021/acsami.8b08967. [metadata via Crossref; abstract summary only]
16. [Sharifi 2021] M. M. Sharifi, L. Pentecost, R. Rajaei, A. Kazemi, Q. Lou, G.-Y. Wei, D. Brooks, K. Ni, X. S. Hu, M. Niemier, M. Donato, "Application-driven Design Exploration for Dense Ferroelectric Embedded Non-volatile Memories," arXiv:2106.11757 (2021). [full text]
17. [Chiang 2025] T. Chiang et al., "Material-Limited Switching in Nanoscale Ferroelectrics," arXiv:2507.12353 (2025), preprint. [abstract only]
18. [Liang 2026] Y. Liang et al., "Ferroelectric dynamic-field-driven nucleation and growth model for predictive materials-to-circuit co-design," arXiv:2602.02957 (2026), preprint. [abstract only]
19. [Gaidhane 2022] A. D. Gaidhane, R. Dangi, S. Sahay, A. Verma, Y. S. Chauhan, "A Computationally Efficient Compact Model for Ferroelectric FinFETs Switching with Asymmetric Non-Periodic Input Signals," TechRxiv (2022). DOI 10.36227/techrxiv.18095684. [abstract via Semantic Scholar record: multi-domain Preisach with minor-loop tracking]
20. [Palankovski 2000] V. Palankovski, *Simulation of Heterojunction Bipolar Transistors*, PhD thesis, TU Wien (2000), §3.2.1, Table 3.2. https://iue.tuwien.ac.at/phd/palankovski/node32.html [web, secondary compilation]
21. [Holzer 2007] S. Holzer, *Optimization for Enhanced Thermal Technology CAD Purposes*, PhD thesis, TU Wien (2007), §3.2. https://www.iue.tuwien.ac.at/phd/holzer/node46.html [web, secondary compilation]
22. [Tagantsev 2002] A. K. Tagantsev et al., "Non-Kolmogorov-Avrami switching kinetics in ferroelectric thin films," *Phys. Rev. B* 66, 214109 (2002), DOI 10.1103/PhysRevB.66.214109; [Jo 2007] J. Y. Jo et al., "Domain switching kinetics in disordered ferroelectric thin films," *Phys. Rev. Lett.* 99, 267602 (2007), DOI 10.1103/PhysRevLett.99.267602; [Gong 2018] N. Gong et al., "Nucleation limited switching (NLS) model for HfO2-based MFM capacitors: switching kinetics and retention characteristics," *Appl. Phys. Lett.* 112, 262903 (2018), DOI 10.1063/1.5010207; [Mulaosmanovic 2017] H. Mulaosmanovic et al., "Switching kinetics in nanoscale hafnium oxide based ferroelectric field-effect transistors," *ACS Appl. Mater. Interfaces* 9(4), 3792–3798 (2017), DOI 10.1021/acsami.6b13866. [all cited via the Alessandri 2018 reference list; not fetched]
