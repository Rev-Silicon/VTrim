# FerroX feasibility study (phase 1, desk study)

*Status: phase 1, sources only. Nothing was installed, built or run. Retrieved 5 Dec 2026. Fidelity context: this document informs F1/F2 options; it produces no VTrim results.*

**Main path is unchanged.** VTrim continues with DEVSIM and a documented fixed bound-charge model for the HZO wall regardless of the outcome here. FerroX is an optional cross-check, never a dependency.

Marking: facts carry a source. **UNVERIFIED** means not confirmed from a source I could open.

Sources used:
- [S1] FerroX repository, <https://github.com/AMReX-Microelectronics/FerroX> (README, `license.txt`, `Exec/Examples/*`, `Source/Plotfile.cpp`, `dependencies.json`, `.github/workflows/*`, read through the GitHub web page and API).
- [S2] Kumar et al., *FerroX: A GPU-accelerated, 3D phase-field simulation framework for modeling ferroelectric devices*, arXiv:2210.15668, <https://arxiv.org/abs/2210.15668>; published as Comput. Phys. Commun. 108757 (2023), DOI 10.1016/j.cpc.2023.108757 (journal DOI as listed on the arXiv page and the README citation; I did not open the journal page). Equations and numbers below were read from the arXiv HTML rendering (ar5iv).
- [S3] Kumar, Hoffmann, Nonaka, Salahuddin, Yao, *3D ferroelectric phase field simulations of polycrystalline multi-phase hafnia and zirconia based ultra-thin films*, arXiv:2402.05331, <https://arxiv.org/abs/2402.05331> (abstract page only; no journal listed).

## 1. What FerroX is

A 3D phase-field code that jointly solves the time-dependent Ginzburg-Landau (TDGL) equation for polarization, Poisson's equation for the potential, and a charge equation for carriers in semiconductor regions, built on AMReX [S1, S2 abstract]. Yes, the "TDGL + Poisson + semiconductor charge" reading is correct.

Model as published in [S2] (the paper treats P_z only):
- TDGL: `-(1/Gamma) dP/dt = alpha P + beta P^3 + gamma P^5 - g44 (d2P/dx2 + d2P/dy2) - g11 d2P/dz2 + dPhi/dz`, with Gamma = 100.
- Poisson: `div(eps grad Phi) = dP/dz - rho(Phi)`. Depolarization therefore arises self-consistently from the bound-charge term, not as an add-on.
- Carriers: `rho = e[n_p - n_e + N_d+ - N_a-]`, with Fermi-Dirac integrals (order-1/2 approximation in the code) and a Maxwell-Boltzmann limit given. Effective masses m_e* = 1.08, m_p* = 0.81. No quantum confinement is described. A nanosheet a few nm thick would be in a regime where confinement matters (VTrim limitation, my judgement, not from the sources).
- Poisson solve: AMReX MLMG multigrid with fixed-point iteration for Phi in rho (tolerance 1e-5). Time stepping first or second order predictor-corrector [S2].

Current code differs from the paper: the plotfile writer outputs `Px`, `Py`, `Pz`, `Phi`, `PoissonRHS`, `Ex`, `Ez`, `charge`, `mask` [S1 `Source/Plotfile.cpp`], and examples set `g12`, `alpha_12`, `alpha_112`, `alpha_123`, `g44_p`, and rotation angles [S1 Examples]. This points to a vector-P model with anisotropy and polycrystal support (consistent with [S3]). The exact current equations are **UNVERIFIED** (I did not read `Source/Solver`).

## 2. Platforms, build, CPU/GPU

| Item | Finding | Source |
|---|---|---|
| Build systems | GNU Make (`make -j 4`, `USE_CUDA=FALSE` for CPU) and CMake (`cmake -S . -B build`) | [S1 README] |
| AMReX | Required; CMake fetches it by default, or use an external install/source. `dependencies.json` pins FerroX 25.01, AMReX 25.07, SUNDIALS 7.4.0 | [S1] |
| MPI | `FerroX_MPI` ON by default; version not stated | [S1 README] |
| Compute backends | `FerroX_COMPUTE`: NOACC, OMP (default), CUDA, SYCL, HIP | [S1 README] |
| Precision | SINGLE or DOUBLE (default) | [S1 README] |
| Optional | EB (embedded boundaries), time-dependent, SUNDIALS, SIMD: all OFF by default | [S1 README] |
| CI-tested platforms | Workflows exist for Linux GCC (ubuntu-22.04, "GNU@9.3 C++17"), CUDA, HIP, macOS, Windows (MSVC, MPI OFF, NOACC, Debug). Workflow files only; I did not confirm pass status or that examples run on Windows | [S1 `.github/workflows/`] |
| Compiler minimums, CUDA version | Not stated in README. UNVERIFIED | |
| CPU-only | Supported (NOACC or OMP, MPI optional) | [S1] |
| GPU | CUDA (paper: A100 on NERSC Perlmutter); HIP and SYCL options exist but have no documentation in README. SYCL workflow is disabled in the repo (`sycl.yml.disabled`) | [S1, S2] |

The Windows CI exists, but the instruction was not to touch the user's Windows machine; Phase 2 therefore uses Linux CI.

## 3. Examples and inputs

`Exec/Examples/` contains: `inputs_mfim_Noeb`, `_Noeb_NoMask`, `_Noeb_TimeDependent`, `_Noeb_coord_transform`, `_Noeb_mask`, `inputs_mfim_eb`, `inputs_mfis_eb`, `inputs_mfis_hoffmann`, `inputs_mfisfet_eb`, `inputs_sundials_convergence` [S1]. The README sample is 5 nm HZO over 4 nm alumina, MFIM, zero bias, run with `mpirun -n 4`, and reading output with yt (`Pz` to NumPy) [S1 README].

Input structure (from `inputs_mfisfet_eb` and `inputs_mfis_hoffmann` [S1]):
- Domain: `domain.prob_lo/hi`, `n_cell`, `dt` (2e-13 s), `nsteps`.
- Layers by boxes: `SC_lo/hi`, `Channel_lo/hi`, `DE_lo/hi`, `FE_lo/hi`, and `device_geom_function` labelling FE=0, DE=1, source/drain=2, channel=3 (comment in file).
- Electrodes: embedded-boundary boxes with `surf_soln` voltages (gate, source, drain) in `inputs_mfisfet_eb`; Dirichlet z-planes in MFIS cases.
- Polarization BC: `P_BC_flag_lo/hi` per axis with `lambda` (3 nm).
- Material: `epsilonX_fe`, `epsilonZ_fe`, `epsilon_de`, `epsilon_si`, `alpha`, `beta`, `gamma`, `BigGamma`, `g11`, `g44`, `g44_p`, `g12`, `alpha_12`, `alpha_112`, `alpha_123`, `acceptor_doping`, `donor_doping`.
- There is no input-parameter reference document in the README. The code is the documentation (UNVERIFIED whether a docs site exists; `docs.yml.disabled` is present).

## 4. Geometry and semiconductor coupling

- Cartesian structured grid, 3D; 2D obtained as 3D with uniform y [S2]. Paper cases: MFIM, MFISM (HZO/SiO2/undoped Si), MFM [S2]. Repo adds a gated MFIS FET with source/drain and EB electrodes (`inputs_mfisfet_eb`) [S1].
- In every example I read, the stack normal is the z axis and the FE sits on top of the DE and Si.
- Carrier model: Fermi-Dirac (order 1/2) / Boltzmann, with doping inputs; no quantum correction [S2].

## 5. Material parameters

- Required: Landau alpha, beta, gamma; Gamma (kinetic coefficient); gradient g11, g44 (plus g12, g44_p in the vector code); permittivities; doping; Nc/Nv via effective masses.
- Values in the paper's Table 1: alpha = -2.5e9 V m/C, beta = 6.0e10 V m^5/C^3, gamma = 1.5e11 V m^9/C^5, g11 = g44 = 1e-9 V m^3/C, eps_FE = 24, eps_Al2O3 = 10, eps_SiO2 = 3.9, eps_Si = 11.7 [S2]. The table (as rendered) does not name the FE material, although the stacks are described as HZO. Do not treat them as a sourced HZO parameter set. They are not in `research/parameter_registry.csv`.
- Whether published HZO parameter sets exist for this code: the repo has `inputs_mfis_hoffmann` (name suggests parameters from the Hoffmann group; the file sets the same alpha/beta/gamma). Origin of the numbers **UNVERIFIED**. [S3] abstract does not state Landau parameters.
- Gradient coefficients are weakly constrained experimentally and set domain-wall width; they are the main free knob for any wall-scale prediction (my judgement).

## 6. I/O

AMReX plotfiles (`pltNNNNNNNN/`), readable with yt (README example) and ParaView/VisIt through AMReX tooling [S1 README, linked AMReX visualization chapter: <https://amrex-codes.github.io/amrex/docs_html/Visualization_Chapter.html>]. Fields include `Px,Py,Pz,Phi,Ex,Ez,charge,mask` [S1 `Plotfile.cpp`]. Units are SI (inputs use metres, volts, C/m^2 implicitly; confirmed by SI-valued inputs such as `epsilon_0 = 8.85e-12`). A cell-centred plotfile versus node-centred internal fields: UNVERIFIED.

## 7. License

`license.txt` is a three-clause BSD-style license, copyright The Regents of the University of California through LBNL, plus an LBNL "Enhancements" clause granting a licence to enhancements voluntarily shared [S1]. GitHub reports SPDX `NOASSERTION` ("Other"). Use for research is permitted; no copyleft. Legal review of the exact terms by a human is advisable before redistributing (not legal advice).

## 8. Maintenance

From the GitHub API [S1]: default branch `development`; 288 commits; last commit `ac4606e` on 2026-04-23 ("remove c++17 build (prevented compilation)"); previous substantive commit 2025-09-04 (CMake and CI work). No releases and no tags. 41 stars, 19 forks, 13 open issues (README page counts, now possibly stale). Not archived. Reading: alive but low-cadence, no versioned release to pin, so pin by commit hash. That last commit's message implies one build configuration was recently broken (a risk signal, UNVERIFIED beyond the message).

## 9. Reported computational cost

[S2]: Perlmutter GPUs (4x A100/node) about 11x faster than Cori Haswell CPUs at the 1/4-node baseline and about 15x node-by-node for 2 to 128 nodes; weak scaling to 128 nodes (512 GPUs); baseline about 5.5 GB per GPU. Paper numerical settings: dx = 0.5 nm, dt = 4e-13 s. Absolute per-step times are only in the paper's Fig. 2 (not extracted). Shipped examples use 64x64x32 to 128x128x32 cells, 1000 steps at dt = 2e-13 s [S1]. Wall time of an example on a CPU runner: UNVERIFIED (no source). The paper's scale is HPC; a single tiny example should be minutes, which is why Phase 2 measures it.

## 10. Can it represent the VTrim wall?

VTrim wall: a vertical HZO film on one gate-facing side of the nanosheet, with a trim electrode on its far side; the stack normal is horizontal and the polar axis points across the wall toward the channel (docs/physics/FERROELECTRIC.md, sign convention: P > 0 toward the channel).

- **Orientation.** FerroX stacks are along z in all examples. A vertical wall maps to a relabelling: choose FerroX z to be the VTrim horizontal wall normal. The grid is Cartesian and orientation-agnostic, so this should work if the code has no hidden gravity-like z assumptions, which is **UNVERIFIED** (the paper's TDGL is written with z special). The `Coordinate_Transformation` input rotates the crystal axes, not the stack, and is not a substitute.
- **Geometry.** `inputs_mfisfet_eb` shows FE/DE/Si with EB source, drain and gate boxes [S1]. The VTrim cell needs: Si sheet, HZO wall with trim electrode (metal EB box: fine), and the three remaining faces carrying a conventional gate dielectric and gate metal (EB boxes: plausible). Only four material labels exist (FE, DE, SD, channel); a high-k plus interfacial layer stack on other faces would need to be lumped into one DE, or code edits. Staircase approximation of curved or non-box geometry; wrap-around sheet corners need EB. UNVERIFIED that multi-electrode EB combinations like this run.
- **Side boundaries.** Paper uses periodic x,y; the FET example uses Neumann with EB. A finite-width wall needs lateral Neumann or periodic choices that VTrim must justify.

| VTrim use case | Credible with FerroX? | Note |
|---|---|---|
| Domain structure, non-uniform P | Yes, its strength | 3D TDGL with gradient terms; sensitive to g11/g44 and P BC lambda |
| Partial switching | Qualitatively | Quasi-static TDGL at ps to ns time scale; VTrim pulses are longer and thermally activated (NLS-like). TDGL has no thermal noise unless added, so rate and stochastic statistics are not credible |
| Depolarization | Yes | Self-consistent through Poisson; sensitive to the dielectric/semiconductor charge model |
| FE-semiconductor coupling | Partly | Fermi-Dirac/Boltzmann classical; nanosheet confinement not captured. Compare against DEVSIM with the same bound charge |
| Thickness sensitivity | Yes qualitatively | Depends on uncalibrated gradient coefficients and P BC |
| Retention, endurance, imprint, wake-up, FE-to-AFE | No | Not modelled in what I read |
| Variability-aware trim (Monte Carlo of Vth) | No | Cost; use Preisach/F1 |

Evidence type: [S2] and [S3] are simulation papers; any FerroX HZO number is simulation evidence, not VTrim evidence.

## 11. One-way transfer FerroX to F1 / DEVSIM

Goal: use FerroX only as a high-fidelity P(x) provider for the wall; DEVSIM remains the electrostatic and semiconductor solver.

1. **What to export.** Final-state `Pn` (component normal to the wall) from the plotfile, plus the mask/geometry so that FE cells are identified. Equivalent bound charge: `rho_b = -div P` in the FE bulk and sigma_b = P . n at its faces. Compute `div P` from FerroX's own discretization to match its Poisson source (the paper's source is dP/dz; the vector code **UNVERIFIED**).
2. **Conventions.** SI. VTrim P > 0 points toward the channel; set the sign explicitly through a unit-vector mapping (FerroX z axis to VTrim wall normal, handedness checked on a test case). Record the mapping in a manifest.
3. **Interpolation.** Plotfile data are cell-centred, uniform per level; resample onto the DEVSIM mesh by conservative averaging of sigma_b on each FE-channel face rather than point interpolation. Check Gauss: the integral of rho_b over the film plus surface terms equals net dipole moment (zero net charge unless the film is not neutral overall).
4. **Charge conservation.** Total bound charge of a polarized slab is zero; the transfer must preserve both surface sheets (near and far from the channel), otherwise the far-face charge disappears and the field in the channel is wrong. The trim electrode screening on the far face is solver-side, and the DEVSIM model must include the electrode.
5. **Double counting.** FerroX's P is already the equilibrium response to its own depolarization field and screening. Injecting that P as fixed bound charge into DEVSIM, which then solves its own Poisson with the true screening, makes DEVSIM compute the depolarization consistently from the given P (fine, as this is the fixed-P assumption). Double counting would arise only if a depolarization feedback term (`dE_dP`, FERROELECTRIC.md section 7) is added on top of a P that already had it relaxed in; so for a transferred state use a frozen P and `field_feedback = "none"`. Compare the channel potential from FerroX Phi and from DEVSIM with the same P as a consistency test; discrepancy measures model-form difference (carrier statistics, mesh).
6. **Limits.** One-way means no back-action: if the channel charge changes P in the real device (partial depolarization at different gate bias), the transfer misses it. Quantify by running FerroX at two gate biases.

## 12. Phase 2 plan (for approval, not for now)

Goal: build and run one official example on a GitHub-hosted Ubuntu runner, no local install.

Steps:
1. Branch `ferrox/phase2` in a scratch workflow (`workflow_dispatch` only; not part of required CI).
2. Job on `ubuntu-24.04` (or the repo's pinned runner): checkout VTrim; `git clone` FerroX and pin to a recorded commit hash (candidate `ac4606e`, to be reviewed); `sudo apt-get install` a compiler and OpenMPI; use CMake with `-DFerroX_COMPUTE=NOACC` (or OMP), `-DFerroX_MPI=ON` or OFF, Release; AMReX is fetched by CMake (network at build).
3. Run `inputs_mfim_Noeb` (README sample, with `mpirun -n 2` and `nsteps` reduced if needed); then `inputs_mfisfet_eb` only if the EB build option is on.
4. Read the plotfile with yt in a Python step; compute max/min `Pz`, E_dep check against the paper's formula `E_dep = -P / [eps0 (eps_fe + eps_DE t_fe/t_DE)]` at zero bias.
5. Upload logs, plotfile summary and a small JSON manifest (commit hash, compiler, flags, wall time) as an artifact. Do not commit plotfiles.
6. Report build time, run time and pass/fail in an issue.

Expected cost: CPU build of AMReX + FerroX about 10 to 30 minutes on a 2- or 4-core runner without ccache (my estimate; no source; **UNVERIFIED**); example run seconds to minutes. 1 to 1.5 person-days including debugging, up to the time box below.

Risks: AMReX/FerroX version mismatch or the recent "prevented compilation" fix; compiler minimum unstated; EB build adds dependencies; example runtime unknown; runner time limits (6 h job, far above need); the runner's CPU is not representative of cost for the VTrim geometry; no pass/fail reference outputs in the repo (I did not find any), so validation is against the paper's analytic checks only.

## 13. Go / no-go

**Recommendation: conditional GO for phase 2 only, time-boxed at 3 person-days; NO-GO for any dependency or schedule commitment.** The main path (DEVSIM plus a documented bound-charge model) continues regardless, and no VTrim deliverable may wait on FerroX.

Phase 2 go criteria (all must hold within the time box):
1. The CPU build succeeds on ubuntu from a pinned commit with no source patches.
2. `inputs_mfim_Noeb` completes and `Pz` is readable with yt.
3. The zero-bias result is consistent with the paper's depolarization formula to within a stated tolerance (set in advance).
4. A relabelled-axis test (wall normal not along z) gives the same physics as the z-normal run.

Stop (no-go) if: the build needs patches beyond a day; the axis-relabel test is not symmetric; the EB electrode combination needed for the wall cannot be set up with box geometry; or the licence review raises a problem.

## 14. Main blockers

1. No HZO-attributed Landau/gradient parameter set confirmed in the sources I read; Table 1 values are not named as HZO. Wall predictions would rest on uncalibrated numbers.
2. Physics mismatch: classical carrier statistics (no confinement) and TDGL without thermal activation; cannot address partial-switching statistics, retention or variability, which are the VTrim-critical cases.
3. Geometry and maturity: z-oriented stack in all examples, four material labels only, no releases or tags, docs limited to the README, no reference outputs found.

## 15. Open questions and unverified items

- Exact vector-P equations and bound-charge source in current `development` (read `Source/Solver`).
- Whether `windows.yml` examples run, and compiler/CUDA minimums.
- Origin of the `inputs_mfis_hoffmann` parameters.
- Plotfile centring and the existence of a docs site.
- CPU runtime for any example.
- Journal page of the CPC paper (DOI taken from arXiv page and README).
- Legal reading of the licence.
