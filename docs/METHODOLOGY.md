# VTrim methodology: circuit simulation, offset measurement and calibration control

**Owners:** workstream C (circuit simulation and measurement) and workstream D (calibration controller).
**Status (3 Dec 2026):** proposed methodology, v0.1. **No VTrim simulation has been run. Nothing in this document is a VTrim result.** Numbers quoted from the literature describe *other* circuits and processes. They are context, not evidence that VTrim works.
**Normative source:** the Stage 2 engineering specification ([docs/spec/](spec/VTrim_Stage2_Engineering_Specification.pdf)), sections 07 (circuit) and 08 (control). If this document and the spec disagree, the spec wins until an ADR in `docs/decisions/` says otherwise.
**Contracts:** `src/vtrim/core/interfaces.py` (`CircuitConfig`, `Stimulus`, `CircuitResult`, `Observation`, `MeasurementHistory`, `PulseBudget`, `ProgrammingAction`, `SimStatus`). On 3 Dec 2026 the file still holds the **draft** v0.1 contracts. [ADR 0002](decisions/0002-interface-v0.1-freeze.md) (status: *proposed*) would correct several of them before the freeze. Section 0 lists every point where this methodology depends on the contract, and every proposed contract change. All proposed changes need integration-owner (E) approval.

Citations are inline as [Authors Year, title, venue, DOI/URL]. The [Sources](#24-sources) section records what was actually read for each one (full text, abstract, metadata or search snippet). Anything we could not verify is marked **unverified**.

---

## Contents

0. Contract alignment (interfaces draft v0.1 and ADR 0002)

**Part A: Circuit simulation and measurement (workstream C)**
1. Conventions
2. Build order and acceptance gates
3. Sense-amplifier topology
4. Device-to-CFET mapping and trim access
5. Timing phases
6. Offset measurement
7. Delay, energy, leakage and area proxies
8. Netlist generation
9. Running ngspice
10. Model cards and licensing
11. Log capture and artifacts

**Part B: Calibration controller (workstream D)**
12. The observation-only rule
13. Runner loop (spec pseudocode)
14. Baseline controller: coarse-to-fine ISPP-style search
15. Segmented electrodes: coordinate search
16. Interaction with K conditioning
17. Budgets, stop reasons and final reporting
18. Read verification
19. Oracle and ideal-actuator upper bounds (non-physical)
20. Controller test plan

**Part C: Context and next steps**
21. Prior art in offset trimming (circuit and control side)
22. Proposed extensions (not yet adopted)
23. Open questions and decisions needed
24. Sources

---

## 0. Contract alignment (interfaces draft v0.1 and ADR 0002)

The pseudocode in this document targets the `Controller` and `CircuitBackend` protocols. Where it uses a helper (e.g. `sim.trial`, `history.append`, `budget.consume`), that helper is a thin wrapper in `vtrim.circuit` or `vtrim.experiments`, **not** a new contract. The table compares three things: the current draft (`interfaces.py`, 3 Dec 2026), ADR 0002 (proposed, not yet accepted), and what this methodology needs. The last column lists contract changes this document **proposes**. These are not adopted. The E owner decides, ideally in the same freeze PR as ADR 0002.

| Contract | Draft (`interfaces.py`) | ADR 0002 (proposed) | This methodology | Proposed contract change (needs E approval) |
|---|---|---|---|---|
| `Controller.choose(history, budget) -> ProgrammingAction` | As shown | Unchanged | Used exactly (sections 13–15) | None |
| `ProgrammingAction` | `pulse: Pulse \| None`; `stop_reason: str \| None` (free text: success, pulse_limit, saturation, no_improvement, sim_failure) | Typed `StopReason` enum; **exactly one** of pulse or stop reason | Every `choose` returns exactly one of the two, so it is compatible with both | Since ADR 0002 creates the enum now, add **`EXPOSURE_LIMIT`**, **`MEASUREMENT_INVALID`** and **`VERIFY_FAILED`** to the five existing values (section 17.2). If they are rejected, the doc folds them into `PULSE_LIMIT` / `SIM_FAILURE` as written in section 14.3. |
| `MeasurementHistory` | Frozen: `observations: tuple[Observation, ...]`, `pulses: tuple[Pulse, ...]` | Unchanged | `history.append(x)` means building a new frozen instance with the tuple extended (helper) | None |
| `Observation` | `pulse_id, time_s, offset_V, uncertainty_V, status`; no reason field | Unchanged | Measurement-level `reason` codes (section 6.2) go to artifacts | Add `reason: str \| None` (or an enum) so a controller and reports can tell, for example, a `no_bracket` caused by range from one caused by a broken circuit |
| `PulseBudget` | Frozen: four limits plus `used_pulses`, `used_exposure_s` | Bounds validated at construction | `budget.consume(p)` means `dataclasses.replace(...)` (helper). The per-electrode pulse cap and the measurement `max_evals` are **controller / measurement config, not** `PulseBudget` fields. | None |
| `CircuitBackend.simulate(circuit, devices, stimulus) -> CircuitResult` | As shown | Unchanged | `sim.trial(dvin_V=x)` builds `Stimulus(dVin_V=x, clock_period_s, sample_time_s, sources)` and calls `simulate` once | (a) **`Stimulus.noise_seed: int \| None`**. The per-trial transient-noise seed (ngspice `setseed`) has no field; it is a control command, not a source spec. (b) **`CircuitConfig.simulator_options: dict[str, str]`**, so the documented retry options (section 9.3) are part of the recorded input. |
| `CompactParams` | Signed total `Vth_V`; free-form `fitted` | Adds `status: SimStatus` | Generated decks must show mismatch and trim **separately** (section 8.1) | Document two keys, `fitted["dVth_mismatch_V"]` and `fitted["dVth_trim_V"]` (or make them explicit fields). The circuit backend may see mismatch; only the controller may not (section 12). |
| `CircuitResult` | `logs: dict[str, str]` documented to include `return_code` | **`return_code: int \| None`** as its own field; `logs` holds text streams and the deck | Section 11 stores the return code in `return_code`, following ADR 0002 | Trial extras (`Vod(t_sample)`, delay, reset-check values) are derived from `node_V` by `vtrim.circuit.measurements`; no field needed |
| `FerroelectricBackend.program` | Returns `PolarizationState` | Returns **`FerroelectricResult(state \| None, status, diagnostics)`** | Section 13: a non-`ok` programming result stops the loop with `sim_failure` and is reported, never replaced by a plausible state | None beyond ADR 0002 |
| Device polarization | One `PolarizationState` per call | **`tuple[PolarizationState, ...]` keyed by `electrode_id`** (B0/B1: empty; V2: one; V1: two) | Section 13: the runner replaces the state whose `electrode_id == pulse.electrode_id`. Electrode IDs are the coordinates of the coordinate search (section 15). | None beyond ADR 0002 |
| `FieldResult.K_V_m2_per_C` | Fixed 2 × 2 | Row IDs `("n", "p")`, electrode-ID columns; V1 2 × 2, V2 2 × 1 | Section 16 uses labeled rows and columns, so it is valid for both V1 and V2 | None beyond ADR 0002 |
| `Bias.temperature_K` | Defaults to 300 K | Must be given explicitly | Read bias and verify always carry an explicit temperature (sections 13, 18; proposal P4) | None beyond ADR 0002 |

If ADR 0002 is **rejected** and the draft is frozen as is, two things change. Programming failures must then raise, because the draft `program` cannot return a status; the runner catches the exception and records `sim_failure`. And V1's two states must be handled by the runner outside the contract. Both workarounds are worse, which is one more reason to support ADR 0002.

---

# Part A: Circuit simulation and measurement

## 1. Conventions

| Quantity | Definition |
|---|---|
| Differential input | `ΔVin = Vin+ − Vin−` (V). Common mode `VCM = (Vin+ + Vin−)/2`. |
| Output differential | `Vod(t) = V(OUT+) − V(OUT−)`. `OUT+` is the output that goes high for large positive `ΔVin`. A polarity unit test at `±ΔVin_large` confirms this for every netlist. |
| Decision | `d = sign(Vod(t_sample))` if `abs(Vod(t_sample)) ≥ V_dec_min`, else `d = None` (ambiguous). Values: `+1`, `−1`, `None`. |
| Input-referred offset `V_os` | The `ΔVin` at the decision boundary. Deterministic: `d = sign(ΔVin − V_os)`. With noise: `P(d = +1 | ΔVin) = 0.5` at `ΔVin = V_os`. A positive `V_os` means the amplifier needs a positive input to output +1, so it is biased toward −1. |
| Calibration goal | Drive `V_os` toward 0 within `tolerance_V`. |
| Threshold voltage | Signed, with `Vth_p < 0` (interfaces convention). `ΔVth` is signed. Netlist adapters convert to each model's own convention, and a unit test covers that conversion (section 8.3). |
| Missing or failed values | `None`, never `0` (interfaces convention). A failed offset search is a status, never `V_os = 0`. |
| Units | SI internally. mV, nm and fF appear only at user-facing boundaries. |

---

## 2. Build order and acceptance gates

The spec requires this order: transistor DC sweep → inverter → cross-coupled latch → clocked differential sense amplifier (SA). Each step gates the next. All gates are engineering checks on our own simulation setup. They are not device-performance claims.

| Step | Netlist dir | What is simulated | Gate (pass before moving on) | Experiment |
|---|---|---|---|---|
| 1. Transistor | `netlists/transistor/` | Id–Vg (low and high Vds) and Id–Vd for n and p, per model card | (a) Vth extracted with a documented constant-current criterion and normalization; Vds and temperature recorded (spec §06). (b) **Shift test:** a commanded `ΔVth` of either sign on n and p moves the extracted Vth by the commanded amount with the expected sign, within a stated tolerance. This proves the netlist adapter's sign handling (section 8.3). | E04 |
| 2. Inverter | `netlists/inverter/` | VTC, switching threshold, transient delay (tpHL, tpLH), energy per transition | VTC monotonic with full swing. Delay converges under time-step refinement (halving `tmax` changes it by less than a stated tolerance). B0 and B1 compact parameters are compared on identical stimuli. | E05 |
| 3. Latch | `netlists/latch/` | Cross-coupled inverter pair started from a small imposed imbalance (`.ic`) | Regenerates to the correct side for both imbalance signs. Stays metastable for zero imbalance and symmetric devices (no invented asymmetry). An exponential growth constant can be fitted (see [Razavi 2015] for the regeneration time-constant expression). | E06 (pre-step) |
| 4. Clocked SA | `netlists/sense_amp/` | Full reset/evaluate timing (section 5) | Reference waveforms saved for `ΔVin = ±large, ±small, 0`. Offset search validated by the known-answer tests in section 6.6. | E06 |

Then E07 (calibration) and E08 (paired Monte Carlo) consume step 4.

---

## 3. Sense-amplifier topology

### 3.1 Candidates (sourced facts)

**StrongARM latch** (Razavi Fig. 1(b): clocked input pair M1–M2, tail M7, cross-coupled NMOS M3–M4, cross-coupled PMOS M5–M6, precharge switches S1–S4; 11 devices in total).
- It "consumes zero static power", "directly produces rail-to-rail outputs", and "its input-referred offset arises from primarily one differential pair" [Razavi 2015, The StrongARM Latch, IEEE Solid-State Circuits Magazine 7(2):12–17, DOI 10.1109/MSSC.2015.2418155].
- Operation has four phases: precharge, amplification (the input pair discharges C_P and C_Q), cross-coupled NMOS turn-on, and cross-coupled PMOS turn-on with full regeneration [Razavi 2015].
- Which devices dominate offset: precharging keeps M3–M6 off at first. "In a typical design, the mismatches between M3 and M4 are divided by about a factor of Av ≈ 4 when referred to the input, and those between M5 and M6 by about a factor of ten ... Thus, M1 and M2 become the dominant contributors" [Razavi 2015].
- Outputs are invalid (both at VDD) for about half the clock cycle, so decisions must be sampled during evaluation [Razavi 2015].
- Kickback and supply transients: the latch "draws high transient currents from the inputs and the supply" [Razavi 2015]. Ideal input and supply sources hide this. Section 8.4 adds optional source and supply impedance.
- A known offset-cancellation method uses programmable capacitors with C_P ≠ C_Q, giving built-in offset `VTHN (C_P/C_Q − C_Q/C_P)/2`. Reaching low offset this way needs many unit capacitors, "degrading the speed and raising the power dissipation" [Razavi 2015]. This is a conventional trim baseline (section 22, P5).
- A useful sanity check, not a result: power is roughly `f_CK (2 C_P,Q + C_X,Y) VDD²` [Razavi 2015].

**Double-tail latch-type SA** [Schinkel, Mensink, Klumperink, van Tuijl, Nauta 2007, A Double-Tail Latch-Type Voltage Sense Amplifier with 18ps Setup+Hold Time, ISSCC Dig. Tech. Papers pp. 314–315, DOI 10.1109/ISSCC.2007.373420].
- It uses one tail for the input stage and another for the latch stage. A small input-stage tail gives low offset and a wide latch tail gives fast latching. It has less transistor stacking, so it works at lower supply.
- An intermediate stage passes the input-stage differential to the latch and "provides additional shielding between the input and output, with less kickback noise as a result."
- Measured in 90 nm CMOS at 1.2 V: offset σ = 8 mV over 20 samples at VCM = 1.1 V and 0.75 V. Input noise of 1.5 mV RMS was extracted "by measuring the average number of positive decisions versus ΔVin" and "fitting ... to a Gaussian cumulative distribution". This is the probit method we adopt in section 6.4.
- Delay grows logarithmically as ΔVin shrinks, because of positive feedback. Delay was defined as "the time between the clock edge and the instant when ΔOut crosses ½VDD." We adopt this definition in section 7.

### 3.2 Recommendation

**Primary topology: the StrongARM latch, Razavi Fig. 1(b), including the X/Y precharge switches S3–S4.** Reasons:
1. Its offset is concentrated in one pair (M1–M2) [Razavi 2015]. That gives a clean, auditable trim target and a sharp known-answer test (section 6.6).
2. It has few devices, which means fewer CFET stacks, fewer mismatch parameters per Monte Carlo sample, and faster transient simulation.
3. It is extensively documented. Razavi's column gives analytical expressions for gain, regeneration, offset cancellation and noise that we can use as sanity checks.
4. Zero static power keeps the leakage metric meaningful: any static current comes from leakage or trim terminals, not from the topology.

**Secondary topology (after E06 passes): the double-tail SA.** It tests whether conclusions survive a topology change. Its separate input stage also isolates the input pair, which may change how much trim leverage the latch devices have. Device numbering for this topology will be fixed from the original figure when the netlist is written. We extracted text from the paper but did not transcribe its device numbering, so we do not repeat it here.

### 3.3 Offset model: from Vth mismatch to input-referred offset

- **Pelgrom mismatch** [Pelgrom, Duinmaijer, Welbers 1989, Matching properties of MOS transistors, IEEE JSSC 24(5):1433–1439, DOI 10.1109/JSSC.1989.572629], in the form reproduced by Kinget [Kinget, Chapter 3: Implications of transistor mismatch on analog circuit design and system performance, PDF https://www.ee.columbia.edu/~kinget/papers_files/chapter3.pdf]:
  `σ²(ΔVT0) = A_VT0² / (W·L) + S_VT0² · D²`. Here W·L is the gate area and D is the device spacing.
- **Differential pair, strong inversion** [Kinget ch. 3]:
  `σ²(ΔVGS) = σ²(ΔVT0) + ((VGS − VT)² / 4) · σ²(Δβ/β)`.
  The input-referred offset of a pair is therefore ΔVT plus a current-factor term that grows with overdrive. In weak inversion the second term becomes `(n·UT)² σ²(Δβ/β)` [Kinget ch. 3].
- **Area tradeoff:** "matching improves with increasing device area", which leads to a bandwidth–accuracy–power tradeoff set by technology constants [Kinget 2005, Device mismatch and tradeoffs in the design of analog circuits, IEEE JSSC 40(6):1212–1224, DOI 10.1109/JSSC.2005.848021]. Trimming is the alternative to spending area. That is the industrial motivation for VTrim.
- **Scale, for units only:** a lecture table lists `A_VT ≈ 5 mV·µm` for "typical 180nm CMOS" [Boser 2016, EE240B lecture "Matching", UC Berkeley, https://www2-bsac.eecs.berkeley.edu/~boser/courses/240B/lectures/M13%20Matching.pdf]. **This is not a CFET value.** CFET mismatch statistics belong to workstream A (brief 01). For the circuit, σ(ΔVth) per device is a swept, declared parameter. We do not assume it.
- **First-order expectation for VTrim.** For the StrongARM, `V_os ≈ Σᵢ gᵢ·ΔVthᵢ` (plus β terms), where `gᵢ = ∂V_os/∂Vthᵢ`. For the input pair, `|g_M1| ≈ |g_M2| ≈ 1` is the textbook expectation. Razavi's attenuation factors suggest `|g| ≈ 1/4` for M3/M4 and `|g| ≈ 1/10` for M5/M6 in a *typical* design. **We will measure g for our netlists by finite differences in E06.** These are expectations to test, not assumed results. The vector `g` is also the bridge to the K matrix (section 16).

---

## 4. Device-to-CFET mapping and trim access

The spec asks us to "document which devices map to a CFET pair and which trim electrodes are accessible." Below, a *CFET stack* means one site holding an nFET tier and a pFET tier. Common-gate stacking (an inverter-like stack) is treated as the default. Independent tier gates ("split gate") are **an assumption that workstream A and the mentor must confirm** (open question Q1).

| Device (Razavi Fig. 1(b)) | Type | Gate | Drain / source | Offset role [Razavi 2015] | Proposed CFET placement | Trim access (V1, segmented) |
|---|---|---|---|---|---|---|
| M1, M2 | n | Vin+ / Vin− | P / Q; tail | **Dominant** | n-tier of input stacks S_IN-L and S_IN-R. The p-tier is either (a) a dummy, gate tied to the same input with S/D unconnected (default; adds input capacitance), or (b) S1/S2 precharge PMOS, which requires split gates | **trim_n on S_IN-L and S_IN-R: primary trim.** One side with a bipolar range is enough in principle; both sides give symmetric range and redundancy. |
| M3, M4 | n | Y / X | X / Y; P / Q | Attenuated (÷≈4, typical) | n-tier of latch stacks S_L (M3 over M5) and S_R (M4 over M6), common gate | trim_n on S_L / S_R: secondary (range extension or fine vernier; see P7) |
| M5, M6 | p | Y / X | X / Y; VDD | Attenuated (÷≈10, typical) | p-tier of S_L / S_R, sharing gate and drain with M3 / M4 (a true inverter, natural for CFET) | trim_p on S_L / S_R: secondary; cross-coupled with trim_n through K |
| M7 | n | CK | tail; GND | Shared by both branches; no first-order differential role. To be checked with g | n-tier of clock stack S_CK | none |
| S1–S4 | p | CK | P, Q, X, Y; VDD | Precharge. Their effect on offset is not quantified in [Razavi 2015], so we measure it with g | p-tier of S_CK or input stacks (gate CK; common gate with M7 is possible) | none |

Consequences to test (hypotheses, not results):
- If the input-stack p-tier is a dummy, then V2 (one shared electrode per stack) puts its unintended cross-term on an inactive device. For SA offset, V2 could then behave like V1 at lower wiring cost. Test this in E10 (proposal P9).
- In the latch stacks, trim_n and trim_p act on devices with *opposite* roles in the offset sum. The effective leverage of each electrode depends on signs in `gᵀK`. An electrode can have near-zero effective leverage even when its diagonal K entry is large (section 16).

---

## 5. Timing phases

These follow spec Figure 5 (reset → settle → evaluate → sample → reset). All times and levels are configuration fields in `configs/circuits/` (values to be frozen with the mentor). None are assumed here.

| Phase | CK | Inputs | What happens (StrongARM) | Parameters / checks |
|---|---|---|---|---|
| Reset | low | may change | S1–S4 precharge P, Q, X, Y to VDD. The previous decision is erased. M7 is off. | `t_reset`. **Reset-completeness check:** at the end of reset, `abs(V(node) − VDD) < ε_reset` for P, Q, X, Y. If this fails, the trial is invalid. |
| Settle | low | frozen at `VCM ± ΔVin/2` | Inputs and the trim-terminal boundary settle. No programming pulse is active. The FE trim terminal sits at its declared **read boundary** (grounded / floating / biased, set by B). | `t_settle` (last part of reset) |
| Evaluate | rising edge, then high | held | Amplification (P and Q discharge), then regeneration (M3–M6) | `t_rise`, `t_eval` |
| Sample | high | held | Read `Vod(t_sample)` and apply the decision rule (section 1) | `t_sample` (relative to the CK 50% crossing), `V_dec_min` |
| Reset | falling | — | Return to precharge for the next trial | — |

---

## 6. Offset measurement

### 6.1 One trial

A *trial* is one reset → settle → evaluate → sample cycle at a fixed `ΔVin`. Each trial returns a `CircuitResult` with `decision ∈ {+1, −1, None}`, a trial-level status, `Vod(t_sample)`, delay (or None), supply waveform and logs.

**Reset between trials** is mandatory. Two implementations:
- **(R1) One transient per trial, from the reset operating point.** This is the reference implementation: no state carries over between trials. It is the most expensive option.
- **(R2) Multi-cycle transient** with a piecewise-linear `ΔVin` that changes only during reset phases. It is cheaper, but it carries memory risk. It may be used only after a regression test shows R2 matches R1 on the same inputs, and only while the reset-completeness check passes on every cycle.

### 6.2 Trial-level and measurement-level statuses

All statuses come from `SimStatus`. A finer `reason` string goes into the measurement artifacts (section 0 proposes adding it to `Observation`).

| Status | Trial-level meaning | Measurement-level meaning |
|---|---|---|
| `ok` | Valid decision (`abs(Vod) ≥ V_dec_min` at `t_sample`), reset complete | Bracket found and search converged to tolerance; every evaluation used was valid |
| `ambiguous` | `abs(Vod(t_sample)) < V_dec_min` (unresolved or metastable) | The boundary could not be localized to tolerance because of undecided trials, or the probit fit is not identifiable or not precise enough |
| `timeout` | `abs(Vod)` never reached `V_delay_th` within the evaluate window (no valid delay). Also used for a simulator wall-clock limit (`reason = "wallclock"`) | Evaluation budget exhausted before convergence (`reason = "search_budget"`) |
| `no_bracket` | — | No pair of opposite decisions was found within `±R_max`. The offset may exceed the search range, or the circuit may not be functioning. |
| `nonconverged` | ngspice reported a convergence failure, returned a nonzero exit code, or required vectors are missing | A required trial was nonconverged after the documented single retry |
| `failed` | Harness error (unexpected exception, unparseable output) | E.g. inverted polarity (`d(−R) = +1` and `d(+R) = −1`): a netlist error, not an offset |
| `unavailable` | ngspice or a required model library is not installed | — |

**Rule (spec §07):** nonconvergence and no-bracket are statuses, never zero offset. Failed samples stay in every denominator. Statistics are reported both conditional on success and unconditional (spec §09).

### 6.3 Deterministic bracket + bisection (noise off)

```python
def measure_offset_deterministic(sim, cfg) -> Observation:
    """cfg: R0_V (initial half-range), R_max_V, tol_V (target half-width), max_evals.
    sim.trial(dvin_V) is a helper: it builds Stimulus(dVin_V=...) and calls
    CircuitBackend.simulate once (ONE reset->settle->evaluate->sample trial) -> CircuitResult.
    fallback_options needs a contract home: proposed CircuitConfig.simulator_options (section 0)."""
    log = []                                              # every trial is recorded in the artifact

    def decide(x):
        r = sim.trial(dvin_V=x)
        if r.status is SimStatus.NONCONVERGED:            # one documented retry, e.g. fallback .options
            r = sim.trial(dvin_V=x, fallback_options=True)
        log.append((x, r.decision, r.status))
        return r

    # 1) Bracket: need d(a) = -1 and d(b) = +1
    R = cfg.R0_V
    while True:
        lo, hi = decide(-R), decide(+R)
        if SimStatus.NONCONVERGED in (lo.status, hi.status):
            return obs(SimStatus.NONCONVERGED, log)
        if lo.decision == -1 and hi.decision == +1:
            break
        if lo.decision == +1 and hi.decision == -1:
            return obs(SimStatus.FAILED, log, reason="polarity_inverted")
        R *= 2
        if R > cfg.R_max_V:
            return obs(SimStatus.NO_BRACKET, log)
    a, b = -R, +R

    # 2) Bisection
    while (b - a) > 2 * cfg.tol_V:
        if len(log) >= cfg.max_evals:
            return obs(SimStatus.TIMEOUT, log, reason="search_budget")
        m = 0.5 * (a + b)
        r = decide(m)
        if r.status is SimStatus.NONCONVERGED:
            return obs(SimStatus.NONCONVERGED, log)
        if r.decision == +1:
            b = m
        elif r.decision == -1:
            a = m
        else:                                            # unresolved at m: |m - V_os| is small
            rl, rh = decide(m - cfg.tol_V), decide(m + cfg.tol_V)
            if rl.decision == -1 and rh.decision == +1:
                return obs(SimStatus.OK, log, offset_V=m, uncertainty_V=cfg.tol_V,
                           reason="metastable_midpoint")
            return obs(SimStatus.AMBIGUOUS, log)
    return obs(SimStatus.OK, log, offset_V=0.5 * (a + b), uncertainty_V=0.5 * (b - a))
```

- Cost: about `2·k_bracket + log2(R/tol_V)` trials. Each trial is one transient.
- `uncertainty_V` here is *numerical resolution* (the bracket half-width), not physical noise.
- Near the boundary, the regeneration time grows and the latch may not resolve by `t_sample`. This is why the unresolved branch exists. `t_sample` and `V_dec_min` set the width of that metastability window, so both are recorded with every observation.
- **Mismatch, noise and trim do not change inside one measurement.** The FE state is frozen at its read state. Read disturb is a workstream-B scenario, applied only when explicitly configured.

### 6.4 Noise-aware variant: probit fit of the 50% point

Use this when transient noise is enabled. It follows Schinkel et al., who fitted the fraction of positive decisions versus ΔVin to a Gaussian CDF, and Razavi's method of clocking a noisy comparator many times and counting ones and zeros [Schinkel 2007; Razavi 2015].

Model: `P(d = +1 | x) = Φ((x − μ) / σ_n)`, with `x = ΔVin`, `μ = V_os` and `σ_n` the input-referred noise.

```python
def measure_offset_probit(sim, cfg, seeds) -> Observation:
    det = measure_offset_deterministic(sim.with_noise(False), cfg)   # anchor, noise off
    if det.status is not SimStatus.OK:
        return det
    grid = det.offset_V + cfg.sigma_guess_V * np.asarray(cfg.grid_in_sigma)  # declared design
    trials = []
    for x in grid:
        for _ in range(cfg.n_per_point):
            r = sim.with_noise(True).trial(dvin_V=x, seed=seeds.next())     # seed registry;
            # needs a contract home: proposed Stimulus.noise_seed (section 0)
            trials.append((x, r.decision, r.status))
    decided = [(x, d) for (x, d, s) in trials if d is not None]
    fit = probit_mle(decided)              # mu, sigma, covariance (observed information)
    if not fit.converged or fit.separated:    # e.g. all +1 or all -1 at every grid point
        return obs(SimStatus.AMBIGUOUS, trials, reason="probit_unidentifiable")
    status = SimStatus.OK if fit.ci_halfwidth("mu") <= cfg.tol_V else SimStatus.AMBIGUOUS
    return obs(status, trials, offset_V=fit.mu, uncertainty_V=fit.se_mu,
               extra={"sigma_n_V": fit.sigma, "n_undecided": len(trials) - len(decided)})
```

- **Planning estimate (derivation, not a result):** the Fisher information about μ from one trial at `x = μ` is `φ(0)² / (Φ(0)(1 − Φ(0)) σ_n²) = 2 / (π σ_n²)`. So, at best, `SE(μ̂) ≈ σ_n · sqrt(π / (2N))` for N trials. Spreading trials over a grid costs more trials but guards against a wrong anchor and also identifies σ_n.
- **Undecided trials** are counted and reported, never silently dropped. The primary fit uses decided trials. A sensitivity analysis also fits with undecided trials counted as 0.5 or treated as censored.
- **Bias check:** compare μ̂ (noise on) with the deterministic anchor. A systematic gap means the noise sources are not zero-mean over the window, or the noise is shifting the operating point. Investigate before using the result.
- **How ngspice makes noise:** transient noise is a property of independent sources, `TRNOISE(NA NT NALPHA NAMP RTSAM RTSCAPT RTSEMT)`, used with `.tran`. NA is the RMS amplitude and NT the time between samples. `setseed nn` gives reproducible sequences, and `set notrnoise` switches all TRNOISE sources off. The manual states "This transient noise feature is still experimental" and suggests choosing NT "a factor of 10 smaller than the frequency limit of your circuit", while noting that "a thorough analysis is still needed" [ngspice User's Manual v47, §4.1.7 and §11.3.11, https://ngspice.sourceforge.io/docs/ngspice-47-manual.pdf]. Device thermal noise does **not** appear in our transient runs automatically. VTrim therefore injects noise through explicit sources (default: one TRNOISE source in series with each input gate, i.e. an input-referred noise model). The amplitude is a **declared, swept assumption**. Its per-trial seed comes from the seed registry.

### 6.5 Measurement cost control

A full measurement can cost tens of transients. For Monte Carlo planning (spec: 20 smoke → 100 exploratory → ≥1000 final samples), log the wall-clock time per trial in the manifest from the first smoke run, and size the sample counts from measured runtime, not guesses.

### 6.6 Validation of the measurement (E06 known-answer tests)

| Test | Pass criterion |
|---|---|
| Polarity | `d(+ΔVin_large) = +1` and `d(−ΔVin_large) = −1` |
| Zero mismatch | `abs(V_os) ≤ tol_V`. Any larger value is a systematic asymmetry in the netlist (e.g. unequal output loads) and must be explained. |
| Input swap | Swapping `Vin+` and `Vin−` maps `V_os` to `−V_os` within tolerance |
| Known shift | Inject `ΔVth = +δ` on M1 only (several δ, both signs). `V_os(δ)` is monotonic, and the fitted slope `g_M1` has the expected sign and magnitude ≈ 1 (a textbook expectation; record the measured value). Repeat for every device to obtain the full vector `g`. |
| Bracket independence | Different `R0_V` give the same `V_os` within `tol_V` |
| Numerical convergence | Halving `tmax` changes `V_os` by less than `tol_V` (the circuit analogue of mesh refinement) |
| R1 vs R2 | Multi-cycle (R2) and per-trial (R1) results agree on a fixed input set |
| Noise limit | As the injected noise amplitude goes to 0, the probit μ̂ tends to the deterministic V_os. The fitted σ_n scales with the injected amplitude. |
| Reference waveforms | Save V(CK), V(P), V(Q), V(X), V(Y), V(OUT±) and I(VDD) for `ΔVin ∈ {±large, ±small, 0}` |

---

## 7. Delay, energy, leakage and area proxies

| Metric | Definition | Notes |
|---|---|---|
| Sensing delay `t_d` | `t[abs(Vod) first reaches V_delay_th] − t[V(CK) crosses VDD/2, rising]`. Default `V_delay_th = VDD/2`, following [Schinkel 2007]. | Delay depends logarithmically on input difference [Schinkel 2007]. Report it at (a) fixed absolute ΔVin and (b) fixed *effective overdrive* `ΔVin − V_os`, so trimmed and untrimmed samples are compared fairly. If the threshold is not reached before the window ends, the status is `timeout` and the delay is `None` (spec: a timeout is not a valid delay). |
| Energy per decision `E_VDD` | `∫ V_VDD(t) · I_VDD(t) dt` over one full reset + evaluate window | Fix the sign convention once with a resistor unit test. Compute it two ways (ngspice `meas ... INTEG` and NumPy trapezoid on saved waveforms) and check they agree. |
| Clock energy `E_CK` | Same integral on the clock source | If CK is an ideal source, its energy is not in `E_VDD`. Report it separately, or drive CK from a VDD-powered buffer. |
| Programming energy | Owned by workstream B: terminal `∫V I dt` only when current is available; otherwise a labeled capacitive estimate (spec §05) | **Never added into `E_VDD`.** It is reported per calibration as a one-time cost. |
| Leakage | Mean `I_VDD` over a late window of (a) a long reset (precharged idle) and (b) the post-decision hold, at read bias with the trim terminal at its read boundary | The StrongARM has ideally zero static current [Razavi 2015], so any static current here is leakage. If the compact model provides trim-terminal current, report it. Otherwise record it as "not modeled". Nonvolatile does not mean zero leakage (spec §08). |
| Area / routing proxy | Device count, CFET stack count, trim electrodes, independent trim lines, programming switches/drivers per electrode, and stored-code bits (for DAC baselines) | A geometry/routing proxy only, never extracted silicon area (spec §07). Each independently programmable electrode needs a path that can deliver program pulses. Count it. |

---

## 8. Netlist generation

### 8.1 Strategy

- Keep one template per circuit and topology in `netlists/<circuit>/` (e.g. `netlists/sense_amp/strongarm_razavi2015_fig1b.cir.tmpl`). Use stdlib `string.Template`, which needs no new dependency. Adding Jinja2 would need a `pyproject.toml` change and owner approval.
- Generated decks are written to the run directory, never committed. Each deck starts with a provenance header: circuit ID, topology, sample ID, seed, config SHA-256, model-card path and SHA-256, and a per-device table of signed `ΔVth_mismatch` and `ΔVth_trim`.
- **Mismatch and trim are separate, explicit parameters** (spec §07), combined only at the device line:

```spice
* VTRIM generated deck: circuit=sense_amp topology=strongarm_razavi2015_fig1b
* sample_id=${sample_id} seed=${seed} config_sha256=${config_sha} model=${model_ref} model_sha256=${model_sha}
* device  dVth_mismatch_V   dVth_trim_V   (signed, Vth_p < 0 convention)
.param dvt_mis_M1=${dvt_mis_M1} dvt_trim_M1=${dvt_trim_M1}
M1 P INP TAIL 0 ${nmodel} W=${w_in} L=${l_in} delvto={dvt_mis_M1+dvt_trim_M1}
```

### 8.2 How the Vth shift enters, by model level

| Model level | Mechanism | Source |
|---|---|---|
| **F0 surrogate, MOS level 1 (MVP default)** | **One model card per transistor**, with `VTO = VTO_nom + ΔVth_mis + ΔVth_trim` written explicitly (`.model nch_M1 nmos level=1 vto=...`) | In ngspice, `delvto` is an *instance* parameter only for BSIM3 (v3.2, v3.3.0), BSIM4 (v4.7, v4.8) and BSIMSOI. MOS3 and MOS9 list `delvto` only as a *model* parameter. MOS1 is not listed [ngspice manual v47, §7.6 and ch. 27 parameter tables]. |
| BSIM3 / BSIM4 cards (e.g. PTM bulk) | Instance parameter `delvto=` per device ("threshold voltage shift", for "local mismatch and NBTI ... modeling") | [ngspice manual v47, §7.6] |
| BSIM-CMG through OSDI (e.g. ASAP7 cards) | Instance parameter `DELVTRAND=<V>` on the device line. **Verified (Q-CIR-01, A-064):** accepted per instance; n: `Vth_new = Vth_old - DELVTRAND`, p: `Vth_new = Vth_old + DELVTRAND` (signed), so `DELVTRAND = -polarity * dVth`. Fallback, labelled DC-equivalent only: a series gate source `Vs = -dVth`. | [ASAP7_TRIM_INJECTION.md](software/ASAP7_TRIM_INJECTION.md); `vtrim.circuit.asap7` |

### 8.3 Sign convention

The meaning of a positive shift parameter for **PMOS** (does Vth become more or less negative?) must be established by the step-1 shift test (section 2) for each model level. VTrim stores signed `ΔVth` with `Vth_p < 0`. The netlist adapter converts to each model's convention, and that conversion has a unit test. Never infer the PMOS sign from documentation alone.

### 8.4 Trim terminal, parasitics and fidelity options

- **Retained trim (V1/V2):** at F0 the trim appears only as `ΔVth_trim`, derived by the compact layer from P and K. The trim electrode is not a circuit node.
- **Trim-electrode parasitics:** `CompactParams.capacitance_F`, plus explicit capacitors from the device S/D nodes to a trim node held at the read boundary. This modeling choice must be agreed with workstream A. A grounded boundary is a 0 V source. A floating boundary needs a DC path, either an explicit large resistor or the ngspice `rshunt` option ("a 'no DC path to ground' or a 'matrix is nearly singular' error" is the symptom) [ngspice manual v47, §11.1]. Record which one was used.
- **B2 (nonpolar trim, applied bias):** volatile `ΔVth = f(V_bias)` from E03 coupling. The bias source is an explicit netlist source, so its energy and leakage are counted.
- **B1/V1 geometry penalty** (three-sided logic gate): enters through the compact parameters from A/C extraction. It is kept separate from the polarization shift (spec §06).
- **Optional realism:** input source resistance (exposes kickback) and supply impedance (exposes peak supply current) [Razavi 2015]. Off by default; when on, the setting is recorded in `CircuitConfig`.

---

## 9. Running ngspice

### 9.1 Version and installation

- Pin **ngspice 47**. Its manual is dated 11 Aug 2026 [ngspice manual v47]. Record `ngspice -v` output in every manifest.
- ngspice was **not found on PATH** on the team lead's Windows machine during this session (3 Dec 2026). Installation is an open setup task.
- **Windows:** binaries come from SourceForge (https://sourceforge.net/projects/ngspice/files/ng-spice-rework/). The console build, `ngspice_con.exe`, is the one that supports I/O redirection from scripts [ngspice manual v47, §14.2].
- **Linux / CI (Ubuntu):** use a distribution package (install commands and the `vtrim doctor --require-ngspice` check are in [docs/SETUP.md](SETUP.md)) or build from source. OSDI (needed for BSIM-CMG) requires `--enable-osdi` when compiling from source [manual §9.2]. Whether distribution packages include OSDI, and which ngspice version they ship, is **unverified**. Check both in `vtrim doctor` and record them in the manifest, because a distribution version may differ from the pinned 47.
- **Licensing:** "The ngspice license is the modified BSD license" [ngspice FAQ, https://ngspice.sourceforge.io/faq.html]. The manual itself is CC-BY-SA 4.0.

### 9.2 Execution modes

| Mode | How | Pros | Cons | Recommendation |
|---|---|---|---|---|
| **A. CLI subprocess (default)** | `ngspice -b -o <log> <deck>`, with a `.control` block: `run`, `meas tran ...`, `wrdata <file> <vectors>`, `quit` | Process isolation (a crash cannot take down the runner); trivial parallelism with a process pool; complete logs | Process start-up cost per trial | **MVP default** |
| B. Shared library | `ngspice.dll` / `libngspice.so` via a thin `ctypes` binding to the documented API: `ngSpice_Init` (the `ControlledExit` callback is *required*), `ngSpice_Circ`, `ngSpice_Command`, `ngGet_Vec_Info`, `ngSpice_Reset` [manual §15.3] | No per-run start-up; can loop `alterparam` + `reset` + `run` in one session [manual §13.5.5] | One simulator per process. For parallel instances the manual says "no ready to use implementation is available" [manual §15.6]. | Optimization only, after mode A is validated |
| C. In-deck loop | ngspice control structures (`while`, `if`, `repeat`) [manual §13.6] run the bisection inside one session | Fewest launches | Search logic is split across two languages and is harder to test | Later, if profiling justifies it |

Manual caveats that matter:
- `.meas` "may not be used in batch mode (-b ...) if an output file (rawfile) is given at the same time (-r rawfile)". Use a `.control` section instead [manual §11.4.2].
- `-o FILE`: "All logs generated during a batch run (-b) will be saved in outfile" [manual §12].
- `set filetype=ascii` writes ASCII rawfiles instead of the default compact binary [manual §12.7].

**Python bindings and licensing.** PySpice is "licensed under GPLv3". Its last production release is v1.5.0 (2021-05-15), with notes saying "Support Ngspice up to version 34" [PySpice-org/PySpice, https://github.com/PySpice-org/PySpice]. spicelib is GPL-3.0, and its `RawRead` reads ngspice raw files [nunobrum/spicelib, https://github.com/nunobrum/spicelib]. The VTrim license is undecided (spec §10), so **do not add GPL dependencies without IP review.** Parse `wrdata` ASCII tables with NumPy (license-free and trivial), and keep `ctypes` for mode B.

### 9.3 Numerics

- Record every `.options` value in the manifest. Relevant defaults per the manual: `RELTOL = 0.001`, `GMIN = 1e-12`, integration `METHOD` trapezoidal by default with `gear` available. Operating-point aids are `GMINSTEPS` and `SRCSTEPS` (Gillespie source stepping by default), plus an optional transient operating point (`optran`) [manual §11.1.2, §11.3.5].
- Set `.tran tstep tstop tstart tmax` with an explicit `tmax` that resolves clock edges [manual §11.3.10]. Pass the time-step refinement gate (section 6.6).
- **One documented retry** on nonconvergence (e.g. `method=gear`), recorded per trial. Paired comparisons must use identical options for every configuration. Options are never tuned per sample.

---

## 10. Model cards and licensing

| Option | Model | ngspice support | License (verified?) | Claim boundary | Recommendation |
|---|---|---|---|---|---|
| **VTrim F0 surrogate cards** | MOS level 1 (optionally level 3), distinct n and p parameters | Built-in | Ours; parameters labeled `assumed` in the registry | F0: sensitivity only (spec §06 "Surrogate") | **MVP default** (matches ARCHITECTURE MVP "surrogate MOS + VTO shift") |
| **ASAP7** 7 nm FinFET predictive PDK [Clark et al. 2016, ASAP7: A 7-nm finFET predictive process design kit, Microelectronics Journal 53:105–115, DOI 10.1016/j.mejo.2016.04.006] | `models/hspice/7nm_{TT,SS,FF}*.pm` in `asap7_pdk_r1p7`: `.model nmos_lvt nmos level = 72`, `version = 107` (BSIM-CMG), HSPICE syntax, flavors lvt / rvt / slvt / sram | Through OSDI + OpenVAF + a BSIM-CMG Verilog-A model. **Version compatibility between card v107, VA-Models BSIM-CMG 111.2.1 and Berkeley 112.1.0 is unverified.** Needs a smoke test. | **BSD-3-Clause** (header in the model file; repository license) — verified | FinFET proxy. **Not** nanosheet, not CFET, no foundry calibration | **Recommended "Enhanced" path** after an OSDI compatibility smoke test |
| PTM bulk (22–180 nm) and PTM-MG FinFET (7–20 nm), hosted by UMN | BSIM4 for bulk; BSIM-CMG level 72 for FinFET (per a third-party doc) | BSIM4 built-in (`delvto` available); BSIM-CMG via OSDI | **No license or terms of use stated** on the hosting page (https://mec.umn.edu/ptm); only "© Regents of the University of Minnesota". ptm.asu.edu did not resolve during this session. **Unverified.** | Predictive | Exploration only. **Do not commit the cards** until the terms are confirmed. |
| FreePDK45 | Built for the 45 nm BSIM4 PTM | BSIM4 built-in | Kit under Apache-2.0 per NCSU (search-based); the card license follows PTM (unverified) | Predictive | Optional |
| FreePDK15 | FinFET | — | Free for education; revenue requires an NCSU license (search-based) | — | Not recommended (not OSI-open) |
| BSIM-CMG Verilog-A | Berkeley latest standard **112.1.0 (dated 04/28/2026)**; VA-Models repository ships **bsim-cmg 111.2.1**, marked working in ngspice | OSDI (ngspice ≥ 39) | Berkeley "Agreement for Use" not read (**unverified**). VA-Models: "Most model codes are licensed under the Educational Community License, Version 2.0" | — | Use the VA-Models build first; check the agreement before redistributing |
| Public CFET-specific BSIM-CMG cards | — | — | **None found in this session** | — | Treat as unavailable. Transport-extracted cards (F2) come from workstreams A and C. |

Supporting facts: OSDI "allows loading compiled Verilog-A compact device models at run-time" and was added in ngspice 39. OpenVAF compiles a model in about 2 seconds and runs on Linux and Windows; macOS is not supported "for now" [ngspice OSDI page, https://ngspice.sourceforge.io/osdi.html]. Compiled models load with `pre_osdi`, and their instance lines start with `N` [manual §9.2]. The manual names BSIM-CMG as covering "FinFETs, Nanowire and Gate-All-Around transistors" [manual §7.6.7.3]. VA-Models lists OpenVAF limitations, including no Laplace filters and no `$abstime()` or `@cross()` [dwarning/VA-Models, https://github.com/dwarning/VA-Models].

---

## 11. Log capture and artifacts

For every simulation (spec §07, §13):

- Exact input deck text, the command line, `ngspice -v` output, and the SHA-256 of the model card and any `.osdi` library
- stdout, stderr (the `-o` log), the process return code (`CircuitResult.return_code` under ADR 0002; inside `logs` under the current draft), wall-clock time, and the active `.options`
- Waveforms (`wrdata` ASCII table or rawfile) and the parsed `meas` results
- The trial record: `ΔVin`, decision, `Vod(t_sample)`, delay, status, `reason`, reset-check values
- A measurement summary (`Observation`, the full trial list, search parameters) and a calibration history (all observations and pulses)

**Volume:** about 10⁴–10⁵ small files per Monte Carlo run is likely. Bundle each measurement's files into one compressed archive with a checksum in the manifest. Keep full uncompressed artifacts for smoke runs and for every non-`ok` status. Large bundles stay out of Git (spec §10). Manifest status is written atomically (spec §13).

---

# Part B: Calibration controller

## 12. The observation-only rule

**The controller sees only what a test engineer could measure on a real chip.**

| Allowed input | Forbidden input |
|---|---|
| `MeasurementHistory`: each `Observation` (`offset_V`, `uncertainty_V`, `status`, `time_s`, `pulse_id`) and its own past `Pulse`s | Latent mismatch samples (`ΔVth_mismatch`), the per-sample true K, the true `PolarizationState` / domain states, and anything else from the hidden Monte Carlo draw |
| `PulseBudget` (limits and amounts used) | The ORACLE modules (section 19) |
| **Declared design-time priors** in `configs/calibration/*.yaml`: identical for every sample, with provenance, e.g. the expected sign of each electrode's effect and a nominal step size from nominal E03/E06 analysis | Per-sample priors of any kind |

Enforcement:
1. **By type:** `Controller.choose(history, budget)` receives no other object. The controller class gets its configuration once, at construction.
2. **By import rule:** `vtrim.calibration` may import only `vtrim.core`. A test fails if it imports `experiments`, `reliability`, `ferroelectric` or the oracle baselines (spec §11 import rules).
3. **Pure replay:** `choose` is a deterministic function of `(history, budget, config)`. Internal ramp state is recomputed from the history on each call, never held in hidden mutable state. Any randomness (e.g. proposal P2) takes its seed from the registry.
4. **Leak test:** two Monte Carlo samples with different hidden mismatch that produce identical observation sequences must produce identical actions.

---

## 13. Runner loop (spec pseudocode)

Spec §08, verbatim:

```python
state = initialize_retained_state(config)
for pulse_idx in range(max_pulses + 1):
    obs = measure_offset(state, read_bias, seed)
    if valid(obs) and abs(obs.offset_V) <= tolerance_V:
        return verify_retained(state, obs)
    if pulse_idx == max_pulses or invalid(obs):
        break
    action = controller.choose(history, remaining_budget)
    state = ferroelectric.program(state, action, local_field)
return report_failure_or_best_verified_state(history)
```

Annotated version. It makes implied steps explicit and does not change the spec. It is written against ADR 0002's proposed contracts (section 0): device polarization is a tuple of states keyed by `electrode_id`, and `program` returns a `FerroelectricResult`.

```python
states = initialize_retained_state(config)           # tuple[PolarizationState, ...]: V1 two, V2 one;
                                                     # documented known start state (e.g. after an
                                                     # erase/saturation pulse), recorded in the artifact
history, budget = MeasurementHistory(), PulseBudget(...)   # PulseBudget validated at construction
for pulse_idx in range(budget.max_pulses + 1):
    # measure_offset: states -> P -> (compact layer, labeled K) -> ΔVth_trim -> netlist -> section 6.
    # read_bias is a Bias with an explicit temperature_K; no programming pulse is active.
    obs = measure_offset(states, read_bias, seed)
    history = with_observation(history, obs)         # helper: new frozen instance (implied in spec)
    if obs.status is SimStatus.OK and abs(obs.offset_V) <= cfg.tolerance_V:
        return verify_retained(states, obs)          # section 18
    if pulse_idx == budget.max_pulses or obs.status is not SimStatus.OK:
        break                                        # reported stop: pulse_limit / sim_failure
    action = controller.choose(history, budget)      # exactly one of pulse / stop_reason
    if action.stop_reason is not None:               # controller-initiated stop
        break
    target = state_for(states, action.pulse.electrode_id)
    fe = ferroelectric.program(target, action.pulse, local_field, read_bias.temperature_K)
    if fe.status is not SimStatus.OK or fe.state is None:
        break                                        # reported stop: sim_failure; never a guessed state
    states = replace_state(states, fe.state)         # keyed by electrode_id
    history = with_pulse(history, action.pulse)
    budget = consume(budget, action.pulse)           # dataclasses.replace: used_pulses += 1,
                                                     # used_exposure_s += duration_s
return report_failure_or_best_verified_state(history)   # section 17.3
```

The runner (workstream E, `experiments/runner.py`) owns this loop and all state transitions. The controller only chooses. The local field for the pulse (`local_field`) comes from workstreams A/B. The controller neither provides it nor sees it.

---

## 14. Baseline controller: coarse-to-fine ISPP-style search (CF-ISPP)

### 14.1 Prior art it borrows from

- **ISPP in NAND flash:** "a sequence of programming pulses ... increasing their amplitude by a constant step Vs", with "the average ΔVT per pulse ... almost equal to Vs". Verify operations between pulses stop programming a cell once it passes the verify level, so "the final displacement of cell VT from VPV [is] strictly related to the ΔVT arising from the last programming pulse" [Paolucci, Monzio Compagnoni, Spinelli, Lacaita, Goda 2015, Fitting Cells Into a Narrow VT Interval, IEEE Trans. Electron Devices 62(5):1491–1497, DOI 10.1109/TED.2015.2414711 (DOI via an aggregator)]. The original ISPP NAND paper is [Suh et al. 1995, A 3.3 V 32 Mb NAND flash memory with incremental step pulse programming scheme, IEEE JSSC 30(11):1149–1156, DOI 10.1109/4.475701].
- **Lesson for VTrim:** the final residual is set by the step size of the *last* pulse. So the step should shrink near the target (coarse-to-fine). Paolucci et al. also show that program noise and random telegraph noise widen the result beyond the step [Paolucci 2015]. The VTrim analogue is FE switching stochasticity plus measurement noise.
- **FeFET multilevel write-verify:** a search summary of [Sharifi et al. 2021, Application-driven Design Exploration for Dense Ferroelectric Embedded Non-volatile Memories, ISLPED 2021, arXiv:2106.11757] describes per-pulse verify against a reference, a "soft reset" to correct overshoot, and a cap on the number of corrections. **These details are unverified;** only the abstract was read.

### 14.2 Why model-free first

The pulse-to-ΔV_os response combines Preisach-style hysteresis (workstream B), the K coupling (A), circuit sensitivity g (C) and measurement noise. A model-free, monotone-ramp controller makes the fewest assumptions and is the honest baseline. Model-based controllers come later as proposals (section 22, P1–P2).

**Hysteresis note for the implementer.** In the relay/Preisach model specified in spec §05, a relay switches only when the local field (and the pulse-duration criterion) passes its threshold. So, from a saturated start and at fixed duration, a monotonically *increasing* amplitude sequence of one polarity should leave the same state as its largest pulse alone. Reversing polarity moves along a descending branch (a minor loop) and may do nothing until the reverse threshold is passed (a "dead zone"). **This is a property of the chosen model, to be confirmed by a workstream-B unit test. It is not a claim about HZO.** CF-ISPP handles a dead zone by ramping amplitude until a significant change is observed, and by remembering the onset amplitude for each polarity.

### 14.3 Algorithm

Configuration (values to be frozen with the mentor; none are assumed here): `electrode_id`, `tolerance_V`, `v_start_V`, `dv_coarse_V`, `shrink`, `dv_min_V`, `v_max_V` (≤ `budget.max_abs_voltage_V`), `duration_s` (≤ `budget.max_duration_s`), `k_sig`, `n_stall`, `n_regress`, `sens_sign_prior ∈ {+1, −1, None}`.

Guard checked at config load: `tolerance_V ≥ k_sig · u_meas`. Otherwise the controller would chase measurement noise.

```python
def choose(history, budget) -> ProgrammingAction:
    last = history.observations[-1]
    if last.status is not SimStatus.OK:
        return ProgrammingAction(None, "sim_failure")                 # defensive; runner stops first
    if budget.used_pulses >= budget.max_pulses:
        return ProgrammingAction(None, "pulse_limit")
    if budget.used_exposure_s + cfg.duration_s > budget.max_total_exposure_s:
        return ProgrammingAction(None, "pulse_limit")                 # proposed: "exposure_limit"
    e = last.offset_V
    if abs(e) <= cfg.tolerance_V:
        return ProgrammingAction(None, "success")                     # normally caught by runner

    st = replay(history, cfg)   # derived ONLY from (pulse, observation) pairs:
    #   st.sens_sign   : sign of dV_os per positive pulse (prior, or learned from a significant change)
    #   st.prev_pol, st.prev_amp, st.step
    #   st.onset[pol]  : smallest amplitude of polarity pol that produced a significant change
    #   st.stall       : consecutive pulses at v_max without significant progress (any polarity)
    #   st.stall_pol[p]: consecutive quiet pulses of polarity p at v_max (sign-unknown probing)
    #   st.regress     : consecutive pulses where |e| grew significantly without a sign flip
    # "significant" means |Δe| > k_sig * sqrt(u_k^2 + u_{k-1}^2)

    pos_stalled = st.stall_pol.get(+1, 0) >= cfg.n_stall
    neg_stalled = st.stall_pol.get(-1, 0) >= cfg.n_stall
    if st.sens_sign is not None and st.stall >= cfg.n_stall:
        return ProgrammingAction(None, "saturation")      # sign known: trim range / actuator limit
    if st.sens_sign is None and pos_stalled and neg_stalled:
        return ProgrammingAction(None, "saturation")      # sign unknown: both polarities stalled
    if st.regress >= cfg.n_regress:
        return ProgrammingAction(None, "no_improvement")
    if st.sens_sign is None:          # direction unknown: ramp +, then ramp - if + stalled at v_max
        probe = -1 if pos_stalled else +1
        same = st.prev_pol == probe and st.prev_amp is not None
        amp = min(st.prev_amp + st.step, cfg.v_max_V) if same else cfg.v_start_V
        return ProgrammingAction(Pulse(cfg.electrode_id, probe * amp, cfg.duration_s))

    pol = -sign(e) * st.sens_sign                         # polarity expected to reduce |e|
    if st.prev_pol is None:                               # first corrective pulse
        step, amp = cfg.dv_coarse_V, st.onset.get(pol, cfg.v_start_V)
    elif pol != st.prev_pol:                              # significant overshoot: reverse and refine
        step = max(st.step / cfg.shrink, cfg.dv_min_V)
        amp = st.onset.get(pol, cfg.v_start_V)
    else:                                                 # same direction: ISPP increment
        step = st.step
        amp = min(st.prev_amp + step, cfg.v_max_V, budget.max_abs_voltage_V)
    return ProgrammingAction(Pulse(cfg.electrode_id, pol * amp, cfg.duration_s))
```

Behaviour summary:
- **Coarse phase:** the amplitude ramps by `dv_coarse_V` in the correcting polarity until the offset changes sign or reaches tolerance.
- **Fine phase:** each significant sign flip (overshoot) reverses polarity, divides the step by `shrink` (down to `dv_min_V`), and restarts the ramp for that polarity (the pseudocode above shows the original restart at the learned onset). This is the "direction reversal" in spec §08. **Deviation (2026-12-07):** the shipped controller restarts one step above the learned dead-zone edge instead; see the dated deviation note below.
- **Deviations recorded 2026-12-07 (E07; F0 fixture plant; 30 samples, seed 42):**
  - *(a) Mesh levels.* The E07 K-mapping mesh study uses subdivisions 4/8/16, not 2/4/8, because 2/4/8 is pre-asymptotic (V-E01-13). The change was made after an E07 run on 2/4/8 failed the convergence gate (a non-monotone sequence, so the run was refused); it was not planned in advance. The GCI pass limit is 2% (V-E01-13); the E07 fine-grid GCI is 0.96%, which passes.
  - *(b) Restart rule.* The original design restarted a reversed polarity at the learned onset. Dithering was observed with that rule, and the controller was then changed to restart one step above the dead-zone edge. The change was adopted after the dithering was seen, not predicted in advance. The original rule was re-run once on the same 30 samples and seed 42. Both results are reported:

    | Rule | Converged | Median abs offset | p95 abs offset | Median pulses | Max pulses |
    |---|---|---|---|---|---|
    | Restart at learned onset (original) | 20/30 | 3.18 mV | 13.6 mV | 5 | 60 (pulse limit hit by 8 samples) |
    | Restart one step above dead-zone edge (shipped) | 29/30 | 1.24 mV | 3.56 mV | 5 | 10 |

    Both runs use the unvalidated F1-informed K to dVth map and a synthetic F0 plant. They compare controller rules only; they are not device evidence.
- **Hysteresis guard:** a sign flip smaller than `k_sig · u` is not treated as overshoot. This prevents dithering on noise.
- **Saturation:** with the sign known, `n_stall` pulses at `v_max_V` with no significant progress mean the trim range or actuator limit is reached; stop and report it. With the sign unknown, a stalled positive probe is followed by a negative ramp from `v_start_V` (a rail-saturated plant, e.g. every relay at +1, does not respond to positive pulses), and SATURATION is declared only when both polarities have stalled (V-E07-11, PR #67). A sign prior, or a first polarity that works, leaves the rule unchanged. The sign-learning guard needs `uncertainty_V` to be supplied; with `None` it is taken as 0.
- **Wrong-sign prior:** if pulses in the "correcting" polarity significantly *increase* `|e|`, `replay` flips `sens_sign` once and records it. If that happens a second time, the regress counter eventually stops the loop with `no_improvement`.

### 14.4 Alternative: reset + single-shot amplitude search

Each candidate amplitude is applied after an erase (saturating) pulse. In a rate-independent relay model, the resulting state then depends on the amplitude alone, so 1-D **bisection or secant on amplitude** applies directly. The cost is two pulses per iterate, plus endurance and exposure. Each erase also throws away progress. Use this when FE history makes the incremental ramp erratic. Compare it with CF-ISPP on the same samples. It is not the default.

---

## 15. Segmented electrodes: coordinate search

The SA offset is a **scalar**. With two electrodes that both move it (V1: `trim_n` and `trim_p` on one stack, or `trim_n` on both input stacks), the problem has one equation and two unknowns. The second electrode buys **range extension, redundancy or vernier resolution**, not a unique solution.

```python
def choose(history, budget):                              # CoordinateCFISPP
    st = replay_multi(history, cfg)                       # per-electrode ramp state; each Δe is
                                                          # attributed to the electrode just pulsed
    for electrode in cfg.electrode_order:                 # declared priority (design-time prior)
        if st[electrode].status in ("saturated", "no_improvement", "cap_reached"):
            continue
        action = CFISPP(cfg.per_electrode[electrode]).choose(history.view(electrode), budget)
        if action.stop_reason in ("saturation", "no_improvement"):
            continue                                      # this electrode exhausted: try the next
        return action                                     # pulse, or success / pulse_limit
    return ProgrammingAction(None, "saturation")          # every electrode exhausted
```

- `history.view(electrode)` exposes all observations but only that electrode's pulses as its ramp history.
- A per-electrode pulse cap (`cap_reached`) stops one electrode from consuming the whole budget.
- **Multi-objective case** (proposal P4: minimize offset at two conditions, e.g. two VCMs or temperatures): use cyclic coordinate descent on a cost such as `max_c |V_os,c|`. Each observation then becomes a vector, costing one measurement per condition. This is where K conditioning decides feasibility (section 16).
- **V2 (shared electrode):** degenerates to 1-D CF-ISPP.

---

## 16. Interaction with K conditioning

Spec §06: `[ΔVth,n, ΔVth,p]ᵀ = K [ΔP]`. Under ADR 0002 (section 0), K carries row IDs `("n", "p")` and one column per electrode ID. V1 has two columns (e.g. `trim_n`, `trim_p`), giving a 2 × 2 matrix. V2 has one (`trim_shared`), giving 2 × 1. We write `K[r, e] = ∂Vth,r / ∂P_e` for tier r and electrode e.

A pulse of amplitude `a` on electrode e changes `P_e`. That changes the Vth of both tiers in the stack, and those devices move the offset through g (section 3.3). For electrode e on a stack whose n-tier device is `i_n` and p-tier device is `i_p`:

`s_e ≈ (g_{i_n} · K[n, e] + g_{i_p} · K[p, e]) · ∂P_e/∂a`

**Worked structure, latch stack S_L (M3 on the n-tier, M5 on the p-tier):**

- V1: `s_trim_n ∝ g_M3 · K[n, trim_n] + g_M5 · K[p, trim_n]` and `s_trim_p ∝ g_M3 · K[n, trim_p] + g_M5 · K[p, trim_p]`
- V2: `s_trim_shared ∝ g_M3 · K[n, trim_shared] + g_M5 · K[p, trim_shared]`
- On an input stack with a **dummy** p-tier (section 4), `g_{i_p} ≈ 0`, so only `K[n, e]` matters. That is the basis of proposal P9.

If `g_M3` and `g_M5` have opposite signs, the cross terms can **cancel** the diagonal term. An electrode can then have near-zero leverage on offset even when its K diagonal is large. Report `s_j` (per unit ΔP) as the **effective trim leverage**, computed from the nominal E03 K and the E06 g.

| Situation | Consequence for the controller | What we report |
|---|---|---|
| Scalar offset, any electrode with `s_j ≠ 0` and enough range | 1-D CF-ISPP suffices. Cross-coupling only changes the effective step size, which the ramp absorbs. | Pulses to success, residual, exposure |
| V2 / rank-1 K | One control. A scalar target is still feasible; multi-objective is not. | Same, plus the infeasible fraction for P4 |
| Multi-objective, effective sensitivity matrix `S = G·K` (objectives × electrodes) | Large `cond(S)` gives a zig-zag coordinate search with slow convergence or apparent saturation. Mitigation (proposal): pulse along the right singular vectors of the *nominal* S, accepting FE nonlinearity. | Singular values and `cond(S)` from nominal design data, alongside controller outcomes |

The controller **never reads K or P**. It sees only the composite pulse-to-ΔV_os response. Nominal K and g may set *declared priors*: electrode order, the expected sign `sens_sign_prior`, and a starting step. These are identical across samples (section 12).

---

## 17. Budgets, stop reasons and final reporting

### 17.1 Budgets

| Budget | Field | Notes |
|---|---|---|
| Pulse count | `PulseBudget.max_pulses` | Per calibration. A per-electrode cap is **controller config**, not a `PulseBudget` field (section 0). |
| Pulse amplitude | `PulseBudget.max_abs_voltage_V` | Hard bound in `choose` |
| Pulse duration | `PulseBudget.max_duration_s` | Hard bound in `choose` |
| Total exposure | `PulseBudget.max_total_exposure_s` (sum of pulse durations) | Hard bound in `choose` |
| Measurement budget | `max_evals` per measurement (section 6.3): **measurement config**, not a `PulseBudget` field | Test-time and compute cost. Reported. |
| Endurance | Cycle count (pulses plus erases) | Reported against workstream-B scenarios; no lifetime claim |
| Programming energy | From B (section 7) | Reported separately |

### 17.2 Stop reasons

These come from `ProgrammingAction.stop_reason`: `success`, `pulse_limit`, `saturation`, `no_improvement`, `sim_failure`. The draft types these as free strings; ADR 0002 proposes a typed `StopReason` enum and requires exactly one of pulse or stop reason. **Proposed additions to that enum** (need E approval, ideally in the ADR 0002 freeze PR):
- `exposure_limit` (currently folded into `pulse_limit`)
- `measurement_invalid` (with the underlying `SimStatus`, e.g. `no_bracket`, as distinct from simulator failure)
- `verify_failed` (section 18)

### 17.3 Final reporting

`report_failure_or_best_verified_state(history)` must report **two different things** and never conflate them:
- **Final state:** the retained state actually left in the device, with its last verified offset. This is what would ship, and it is the primary outcome.
- **Best observed:** the minimum `|V_os|` seen in the history. This is a diagnostic only, because the device cannot return to that state without more pulses.

Report per sample: stop reason, pulses, exposure, measurements, final `V_os` and uncertainty, and status. E08 statistics include failures in every denominator (spec §09).

---

## 18. Read verification

`verify_retained(states, obs)` runs with **no active programming pulse**:

1. Apply the declared **trim-terminal read boundary** (grounded, floating or biased; owned by B) and the read bias.
2. Optionally apply a configured relaxation interval or workstream-B retention scenario. Nonvolatile does not imply zero leakage or infinite retention (spec §08).
3. Run a **fresh, independent** offset measurement: a new bracket from scratch (deterministic), or new seeds (probit).
4. Pass if `status == ok`, `|V_os| ≤ tolerance_V` and `uncertainty_V ≤ u_max`.

**Decision needed (Q6):** on a verify failure, should the runner resume the loop if budget remains, or stop with `verify_failed`? The spec pseudocode returns directly. Our default is to stop and report, pending an ADR.

---

## 19. Oracle and ideal-actuator upper bounds (non-physical)

**ORACLE results are not physically realizable. They must be labeled as such everywhere: code, manifests and figures.** They live outside `vtrim.calibration` (e.g. `vtrim.experiments.baselines`), carry `oracle: true` in manifests, and are never selectable as the controller for V1/V2 configs.

| Bound | Information used | Actuator | Purpose |
|---|---|---|---|
| **UB-A: ideal actuator** | Observations only (measured `V_os`, nominal `g`) | Exact, continuous `ΔVth_trim = −V_os / g` on the trim device, one shot, then remeasure | Floor set by measurement resolution, noise and circuit nonlinearity |
| **UB-B: hidden-mismatch oracle** (the spec's "explicitly labeled oracle upper bound"; device `UB`) | **Hidden** `ΔVth_mismatch` of all devices | Sets `ΔVth_trim,i = −ΔVth_mismatch,i` on every trimmable device, ignoring FE physics and budget | "What perfect device-level trim could achieve" |
| UB-C: oracle controller (optional) | Hidden true FE state and true K | Real FE pulse model, same budget | Separates controller inefficiency from actuator physics |

**Gap decomposition (E10, paired on identical samples):**
- residual(V1 controller) − residual(UB-C) = controller suboptimality
- residual(UB-C) − residual(UB-A) = actuator physics (range, granularity, cross-coupling, hysteresis)
- residual(UB-A) = measurement and nonlinearity floor

Report these as bootstrapped paired differences.

---

## 20. Controller test plan

| Test | Uses | Checks |
|---|---|---|
| Synthetic plant (**fixture-labeled**; never shipped as results) | `e_{k+1} = e_k + s·f(a)` with a dead zone, saturation, hysteresis and Gaussian measurement noise | Convergence, every stop reason triggered, budget invariants |
| Leak test | Two hidden samples with identical observation sequences | Identical actions |
| Replay determinism | Same history | Same action |
| Budget invariants | Property-based test over random histories | Never exceeds amplitude, duration, count or exposure limits |
| Import rule | Static check | `vtrim.calibration` imports only `vtrim.core` |
| Integration (`needs_ngspice`) | F0 StrongARM + Preisach fixture | End-to-end E07 smoke; artifacts complete |

---

# Part C: Context and next steps

## 21. Prior art in offset trimming (circuit and control side)

This is a working list for brief 06 / PRIOR_ART.md. **Do not claim "first" or patentability (spec §17).** Our searches did not find a CFET trim-wall SA offset trim, but absence from our searches is not evidence of novelty.

| Technique | Mechanism | Retention | Source (what it reported) | Relevance to VTrim |
|---|---|---|---|---|
| Capacitive trim at P/Q | Programmable C_P ≠ C_Q creates intentional imbalance; many unit caps cost speed and power | Code must be stored (volatile unless backed by NVM) | [Razavi 2015], citing Lee/Dally/Chiang (JSSC 2000, not fetched) | Conventional "trim-DAC" baseline (P5) |
| Current injection, charge-pump loop | Foreground calibration with inputs switched to VCM; decisions drive a charge pump on hold capacitor C_H, which sets a compensation current source; C_H holds the value in conversion mode | Capacitor-held | [Miyahara, Asada, Paik, Matsuzawa 2008, A Low-Noise Self-Calibrating Dynamic Comparator for High-Speed ADCs, A-SSCC 2008 pp. 269–272]: offset 13.7 mV → 1.69 mV (1σ, measured, 90 nm) | Decision-driven loop: the model for P3 |
| Body-bias trim | Per-SA body bias on the input pair; controller starts the code low and increments until a "done condition", flagging an error if every code fails; codes kept in an offset RAM | Code in RAM | [US 9,384,791 B1, Apparatus and method for sense amplifier offset cancellation, Altera, filed 2014-12-30] | Industrial linear-search controller baseline |
| Hot-carrier-injection trim | Post-fabrication Vth shift by HCI; repeated trimming | Nonvolatile (stress-induced) | [Kawasumi et al. 2010, A Low-Supply-Voltage-Operation SRAM With HCI Trimmed Sense Amplifiers, IEEE JSSC 45(11):2341–2347, DOI 10.1109/JSSC.2010.2065750]: Vos reduction of 76 mV (measurement + simulation, 40 nm) | **Closest non-FE prior art**: post-fab nonvolatile Vth shift of SA devices |
| Floating-gate trim | pFET hot-electron injection with self-limiting negative feedback | Nonvolatile | [Wong, Abshire, Cohen 2004, Floating gate comparator with automatic offset manipulation functionality, ISCAS 2004 pp. I-529–I-532]: initial offset spread reduced by 2–3 orders of magnitude | Nonvolatile analog trim prior art |
| FeFET multilevel state as offset trim | "The programmed state shifts the transfer curve onto the input range" of a FeFET voltage-to-time converter | Nonvolatile (FE) | [Mattar, Eqeiq, Dünkel, Mulaosmanovic, Beernink, Beyer, Wainstein 2026, A FeFET Voltage-to-Time Converter with Offset Trim by Programmed Multilevel State in 28-nm CMOS, arXiv:2610.05016]: offset "calibrated to within 10 mV" across corners **in simulation**; silicon measured at 10 MS/s | **Most relevant FE prior art.** Differences: VTC (not an SA), planar 28 nm, the FeFET is the signal device itself, no separate trim electrode, no CFET. Its program-verify procedure is not stated in the paper. |
| Separate FE write gate / non-FE read gate | Asymmetric double-gate FeFET; reading through a thick non-FE gate amplifies the memory window | Nonvolatile | [Jiang et al. 2022, Asymmetric Double-Gate Ferroelectric FET to Decouple the Tradeoff Between Thickness Scaling and Memory Window, VLSI 2022, DOI 10.1109/VLSITechnologyandCir46769.2022.9830172] | Structural precedent for "FE electrode separate from the logic gate" |
| ISPP / program-verify | Increasing-amplitude pulses with verify | — | [Suh 1995; Paolucci 2015] | Controller prior art (section 14) |
| BTI-stress SA offset cancellation | Stress-induced Vth shift | — | Search lead only (a UVA poster; the URL redirected and it was not read). **Unverified.** | Check before citing |

---

## 22. Proposed extensions (not yet adopted)

**Every item below is a proposal.** None is part of the baseline. Each needs an issue, an owner and an ADR before work starts. Each must be compared against CF-ISPP on the **same paired samples**.

**P1. Model-based controller with an online sensitivity estimate.**
Fit the local response `Δe ≈ ŝ_pol · Δa` per polarity, plus onset amplitudes, from the observed (pulse, Δoffset) pairs. Use a secant or recursive-least-squares update with forgetting to handle hysteresis drift. Choose the next amplitude to cancel the predicted error within a trust region, and fall back to CF-ISPP when the estimate's uncertainty is large. An optional declared prior from nominal `s_j` (section 16) can seed it. Still observation-only. Metrics: pulses-to-success, exposure, residual, failure rate.

**P2. Bayesian pulse selection.**
Under the reset + single-shot scheme (section 14.4), model `V_os(a)` with a Gaussian process. Choose the amplitude that maximizes expected `|V_os|` reduction per unit exposure. For noisy 1-bit observations, use a probabilistic (noisy) bisection on amplitude. Seeds come from the registry. Is the added complexity worth it against P1? This is a measurable question.

**P3. Decision-only (1-bit) in-situ calibration.**
Short the inputs to VCM, as in Miyahara's foreground mode [Miyahara 2008]. Clock N times per step and use the fraction of +1 decisions: its sign gives the direction, and with noise a probit-based magnitude estimate. No ΔVin sweep is needed, so it is far cheaper in simulation and closer to an on-chip built-in self-test. Compare its final residual and pulse count with bisection-based calibration.

**P4. "Calibrate once, verify at drift and corners" protocol.**
Calibrate at nominal VDD, VCM and temperature. Freeze the trim, then re-measure (no reprogramming) at VDD/VCM/temperature corners and after workstream-B retention and read-disturb scenarios. Report residual distributions. Variants: (a) calibrate at the worst corner; (b) V1 only: use both electrodes to minimize `max |V_os|` across two conditions. Variant (b) is a direct test of whether segmentation buys robustness (H3), and it connects to `cond(S)` (section 16).

**P5. Conventional trim baseline with area and energy proxies.**
Implement an N-bit capacitive trim at P/Q [Razavi 2015], or a current-injection trim, in the same StrongARM netlist, on the same samples. Compare residual offset, delay and energy penalty from the added capacitance, area proxy (unit caps, code bits, storage) and volatility (a code must be stored). This addresses the rubric's industry-relevance criterion directly and honestly.

**P6. SA surrogate for Monte Carlo.**
Fit `V_os ≈ gᵀΔVth` (+ β and second-order terms) from finite-difference SPICE runs. Validate on held-out SPICE samples and report the surrogate error. Use it for controller development and large-N exploration only. Final reported numbers come from SPICE, or are explicitly labeled as surrogate results with their validation error. **The surrogate never fills in failed SPICE runs** (spec: no synthetic substitutes).

**P7. Coarse/fine dual-electrode vernier.**
Coarse trim on the input pair (`|g| ≈ 1`), fine trim on a latch device whose input-referred leverage is attenuated. Razavi's typical factors are ÷≈4 and ÷≈10 [Razavi 2015]; ours must be measured. This gives finer effective resolution per unit ΔVth from the same FE granularity.

**P8. Adaptive measurement tolerance.**
Use a coarse bisection tolerance while `|e|` is large (e.g. `tol_k = max(tol_final/2, α|e_{k−1}|)`) and the full tolerance only near the target and at verify. This cuts simulations per calibration. Verify always uses the final tolerance.

**P9. Shared vs segmented on input stacks.**
Test the hypothesis from section 4: if the input-stack p-tier is a dummy, V2's cross-term lands on an inactive device, so V2 may match V1 for SA offset with fewer trim lines. Report it with the area/routing proxy.

---

## 23. Open questions and decisions needed

| # | Question | Owner | Blocks |
|---|---|---|---|
| Q1 | CFET placement: n/p ordering; are split (independent) tier gates and dummy tiers allowed? | A + mentor | Section 4 mapping |
| Q2 | Trim-terminal read boundary (grounded / floating / biased) | B (+ A) | Sections 5, 8.4, 18 |
| Q3 | Which devices get trim electrodes in V1/V2 (input pair only, or latch too)? | C + D + E | Area proxy, E10 |
| Q4 | Numeric thresholds: `tolerance_V`, `V_dec_min`, `t_sample`, budgets, `R_max_V` | Mentor | E06–E08 freeze |
| Q5 | Noise model: amplitude source (declared assumption vs derived) and placement | C | Probit mode |
| Q6 | Verify-failure behaviour (resume or stop) | D + E (ADR) | Section 18 |
| Q7 | Accept ADR 0002? Plus this document's contract proposals (section 0): `Observation.reason`; `StopReason` values `exposure_limit`, `measurement_invalid`, `verify_failed`; `Stimulus.noise_seed`; `CircuitConfig.simulator_options`; documented `CompactParams.fitted` keys for mismatch and trim | E | interfaces.py v0.1 freeze (G1) |
| Q8 | Model-card terms: PTM (none stated), BSIM-CMG Agreement for Use, OpenVAF license (unverified) | C + team IP | Section 10 |
| Q9 | GPL dependencies (PySpice, spicelib): avoid, or accept after IP review? | Team IP | Section 9.2 |
| Q10 | ngspice installation (not on PATH on the lead's machine); OSDI availability in CI packages | E | E04–E06 start |

---

## 24. Sources

All sources were found or fetched in the 3 Dec 2026 research session. The "Accessed" column says what was actually read. Literature numbers describe other circuits and processes, not VTrim.

| Citation | Accessed |
|---|---|
| Razavi B. 2015, "The StrongARM Latch [A Circuit for All Seasons]", IEEE Solid-State Circuits Magazine 7(2):12–17, DOI 10.1109/MSSC.2015.2418155, https://www.seas.ucla.edu/brweb/papers/Journals/BR_Magzine4.pdf | Full text |
| Schinkel D., Mensink E., Klumperink E., van Tuijl E., Nauta B. 2007, "A Double-Tail Latch-Type Voltage Sense Amplifier with 18ps Setup+Hold Time", ISSCC Dig. Tech. Papers pp. 314–315, 605, DOI 10.1109/ISSCC.2007.373420, https://people.engr.tamu.edu/spalermo/ecen689/Schinkel_Nauta_ISSCC07_Double-Tail_SenseAmp.pdf | Full text (OCR quality partial) |
| Pelgrom M.J.M., Duinmaijer A.C.J., Welbers A.P.G. 1989, "Matching properties of MOS transistors", IEEE JSSC 24(5):1433–1439, DOI 10.1109/JSSC.1989.572629 | Metadata/abstract; formula as reproduced by Kinget |
| Kinget P., "Chapter 3: Implications of transistor mismatch on analog circuit design and system performance", https://www.ee.columbia.edu/~kinget/papers_files/chapter3.pdf | Full text. Containing book not identified (**unverified**) |
| Kinget P.R. 2005, "Device mismatch and tradeoffs in the design of analog circuits", IEEE JSSC 40(6):1212–1224, DOI 10.1109/JSSC.2005.848021 | Metadata/abstract |
| Boser B.E. 2016, EE240B lecture "Matching", UC Berkeley, https://www2-bsac.eecs.berkeley.edu/~boser/courses/240B/lectures/M13%20Matching.pdf | Full text (table values read from extracted layout) |
| Miyahara M., Asada Y., Paik D., Matsuzawa A. 2008, "A Low-Noise Self-Calibrating Dynamic Comparator for High-Speed ADCs", A-SSCC 2008 pp. 269–272, https://www.ssc.pe.titech.ac.jp/private/publications/2008/ASSCC/miyahara.pdf (DOI not verified) | Full text |
| Chan A.K., Giridharan V., Bahadur S.R. (Altera), US 9,384,791 B1, "Apparatus and method for sense amplifier offset cancellation", filed 2014-12-30, granted 2016-07-05, https://patents.google.com/patent/US9384791 | Abstract + description summary |
| Kawasumi A. et al. 2010, "A Low-Supply-Voltage-Operation SRAM With HCI Trimmed Sense Amplifiers", IEEE JSSC 45(11):2341–2347, DOI 10.1109/JSSC.2010.2065750 | Abstract/metadata |
| Wong E.L., Abshire P.A., Cohen M.H. 2004, "Floating gate comparator with automatic offset manipulation functionality", Proc. IEEE ISCAS 2004 vol. 1 pp. I-529–I-532, https://researchconnect.stonybrook.edu/en/publications/floating-gate-comparator-with-automatic-offset-manipulation-funct/ (DOI not listed) | Abstract/metadata |
| Mattar J., Eqeiq H., Dünkel S., Mulaosmanovic H., Beernink G., Beyer S., Wainstein N. 2026, "A FeFET Voltage-to-Time Converter with Offset Trim by Programmed Multilevel State in 28-nm CMOS", arXiv:2610.05016 (submitted 4 Oct 2026), https://arxiv.org/abs/2610.05016 | Abstract + HTML full text |
| Jiang Z. et al. 2022, "Asymmetric Double-Gate Ferroelectric FET to Decouple the Tradeoff Between Thickness Scaling and Memory Window", VLSI Technology and Circuits 2022 pp. 395–396, DOI 10.1109/VLSITechnologyandCir46769.2022.9830172 | Abstract/metadata |
| Suh K.-D. et al. 1995, "A 3.3 V 32 Mb NAND flash memory with incremental step pulse programming scheme", IEEE JSSC 30(11):1149–1156, DOI 10.1109/4.475701 | Abstract/metadata |
| Paolucci G.M., Monzio Compagnoni C., Spinelli A.S., Lacaita A.L., Goda A. 2015, "Fitting Cells Into a Narrow VT Interval: Physical Constraints Along the Lifetime of an Extremely Scaled NAND Flash Memory Array", IEEE Trans. Electron Devices 62(5):1491–1497, DOI 10.1109/TED.2015.2414711 (via aggregator record), https://re.public.polimi.it/bitstream/11311/943956/4/ | Full text |
| Sharifi M.M. et al. 2021, "Application-driven Design Exploration for Dense Ferroelectric Embedded Non-volatile Memories", ISLPED 2021, arXiv:2106.11757 | Abstract only; write-verify details from search summary (**unverified**) |
| Vogt H., Atkinson G., Warning D., Nenzi P., "Ngspice User's Manual, Version 47", 11 Aug 2026, CC-BY-SA 4.0, https://ngspice.sourceforge.io/docs/ngspice-47-manual.pdf | Full text (sections cited) |
| ngspice FAQ (license), https://ngspice.sourceforge.io/faq.html; shared-library page, https://ngspice.sourceforge.io/shared.html; OSDI page, https://ngspice.sourceforge.io/osdi.html | Pages |
| PySpice repository, https://github.com/PySpice-org/PySpice | README (license, release notes) |
| spicelib repository, https://github.com/nunobrum/spicelib | README |
| VA-Models repository (D. Warning), https://github.com/dwarning/VA-Models | README |
| BSIM-CMG page, UC Berkeley BSIM Group, https://bsim.berkeley.edu/models/bsimcmg/ | Page (Agreement for Use not read) |
| BSIM-CMG Technical Manual §7.6 (DELVTRAND), https://bsim.gitbooks.io/bsimcmg/content/Ch7.6.html | Search snippet only; page returned HTTP 401 (**unverified**) |
| ASAP7 repositories, https://github.com/The-OpenROAD-Project/asap7 and https://github.com/The-OpenROAD-Project/asap7_pdk_r1p7 (`models/hspice/7nm_TT_160803.pm`) | README + model file header and `.model` lines |
| Clark L.T., Vashishtha V. et al. 2016, "ASAP7: A 7-nm finFET predictive process design kit", Microelectronics Journal 53:105–115, DOI 10.1016/j.mejo.2016.04.006 | Metadata |
| PTM hosting page, University of Minnesota, https://mec.umn.edu/ptm | Page (no license stated) |
| NCSU FreePDK pages (license summaries), https://eda.ncsu.edu/freepdk/ | Search summary only |
