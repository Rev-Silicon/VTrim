# Route P: HZO trim film inside the z-y DEVSIM MOSFET (ADR 0006 option (a))

Status: **PRE-REGISTRATION.** No route-P run existed when this section was committed. Results are appended below the line "Results" in a later commit. Tier 2 (science claim, lead approval needed).

Fidelity: classical 2D z-y drift-diffusion with a fixed-polarization film; labelled F1-informed F0 until ADR 0005 M6 holds. All parameters are fixtures (`is_fixture: true`, `classification: assumed`). Not experimental validation.

## What is tested

The F1-informed map `dVth = -K_psi dP / alpha_g` (ADR 0005 section 7, `src/vtrim/electrostatics/kvth_mapping.py`, sign_applied = +1) against `dVth` measured directly from transport. The film is drawn in the transport geometry as bound charge `P.n_out` on its faces (route P, as verified in `DEVSIM_POLARIZED_STACK.md`, PR 40). Route O (gate offset) is run once as an informational sanity check only; it is circular as a mapping test.

Geometry: the frozen `mosfet_zy` device (read-only, imported) with stack silicon / IL oxide (1.0 nm, eps_r 3.9) / HZO film (3.0 nm, eps_r 30, assumed from `configs/materials/hzo.yaml`) / gate contact on the outer film face, on top, bottom or both gates (gates tied). `P > 0` points along n_tc (film to channel): top film `P_y = -dP`, bottom film `P_y = +dP`. Trim read condition: clamped (film outer face is the logic gate). Gate set for transport, K and alpha_g: top and bottom, same device, same mesh, same bias, with carrier screening (like with like, ADR 0006 mismatch sources 1 to 3).

Read condition: Vd = 50 mV, Vs = 0, floating body, 300 K, constant-current Vth with the frozen I0, W_eff, L_g of `mosfet_zy_config.json`. K and alpha_g are taken at `Vg_read` = the baseline Vth of the same geometry. Operating Vds is not evaluated.

dP levels: gating {-1.0, -0.5, 0, +0.5, +1.0} uC/cm^2 (1e-2 C/m^2 per uC/cm^2); probe {-2.0, +2.0} (not gated). K step 0.05 uC/cm^2, alpha_g step 10 mV (uncertainty from 5 mV).

Extraction: two-stage (locate on a 0.1 V grid, then 27-point 20 mV window centred by `round(Vth/0.02)*0.02`), `extract_vth_constant_current` with ADR 0005 X1a gap rules. A non-OK status gives `dVth = null`; nonconvergence is never zero.

psi metric: flux-weighted `psi_eff = s Ut ln((1/t_si) integral exp(s psi/Ut) dy)` on the mid-gate column (s = +1 n, -1 p); `area_mean` secondary and informational, flagged invalid if the column spread exceeds 2 Ut.

Frozen config: `tcad/devsim/route_p_config.json`, sha256 of canonical JSON (`mosfet_zy_extract.config_hash`) is recorded in the commit message and the report.

## Tolerance justification (written before any run)

1 mV equals the frozen `mesh_vth_V` and `route_O_offset_V` of `mosfet_zy_config.json`, the existing Vth numerical noise floor. 5 % relative is a judgement set a priori from the frozen mosfet_zy record's model-level Vth agreement (about 1 % of Vth against its analytic reference) with a factor of five margin; it is not derived from route-P results. Exact identities (zero-P, no-film control) use solver precision (1e-9 V and 1e-6 V). A tolerance is never changed after results; a change needs a dated deviation entry here and marks the run not preregistered.

## Acceptance-test spec

| ID | Check (criteria in `route_p_config.json` `acceptance`) | ADR 0006 |
|---|---|---|
| A1 | dP = 0 with the polarization term on equals the term off, 1e-9 V | crit. 2 (zero-P) |
| A2 | builder with no film reproduces `MosfetZY` Vth, 1e-6 V | G1 |
| A3 | sign(dVth_n) = -sign(dP) | crit. 2 (sign) |
| A4 | odd symmetry in dP at 0.5 and 1.0 | crit. 2 |
| A5 | linearity: dVth(1.0) vs 2 dVth(0.5), both signs; probe 2.0 informational | crit. 2 |
| A6 | n/p mirror: dVth_p(dP) = -dVth_n(-dP), 1 mV | crit. 2 (sign) |
| A7 | differential Gauss / charge neutrality of contact vs free charge at dP = +1 | crit. 2 |
| A8 | D-continuity on the film face at mid-gate (eps_il E_il = eps_fe E_fe + P_y), top and bottom | crit. 2 |
| A9 | top-only vs bottom-only mirror | crit. 2 |
| A10 | superposition both vs top + bottom | informational but gated |
| A11 | mapping agreement n: both films at all gating levels, top-only and bottom-only at +1.0 | crit. 3, G3 |
| A12 | mapping agreement p at +-1.0 | crit. 3, G3 |
| A13 | GCI on dVth(+1.0), mesh scale 1.5 / 1.0 / 0.667 | crit. 4 |
| A14 | all points converge; a gap in a needed bracket gives NOT_EVALUATED = not passed | G1, I1 |

G-mapping: G1 needs A2 and A14; G2 criterion 2 needs A1, A3 to A8; G3 needs A11 (and A12); G4 is this commit (config committed before runs, SHA recorded); G5 is the lead's effort estimate and is not tested here. Criterion 1 (analytic long-channel) and 5 (width scaling) are not addressed by route P.

Informational, not gated: route-O equivalence, unscreened closed form `dVth = -(t_fe/eps_fe) dP` per film, area_mean comparison, +-2.0 probe.

Scope: validates the mapping method only for a gate-stack film inside the z-y cut at low Vds, clamped read. It does not validate lateral-wall films (B1, V1, V2), separately biased or floating trim electrodes, operating Vds, switching dynamics, quantum effects or any device.

Expected, non-bug mismatches (reported, not tuned): screening, finite-length effects on K and alpha_g, bias point.

## Run

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
uv run --locked --extra tcad --extra mesh python tcad/devsim/route_p_zy.py --json report.json
VTRIM_REQUIRE_TCAD=1 uv run --locked --extra tcad pytest -q tests/unit/test_route_p_zy.py
```

## Results
(appended after the run)
