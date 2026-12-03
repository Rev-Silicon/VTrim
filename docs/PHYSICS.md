# Physics quick reference

The [Stage 2 specification](spec/VTrim_Stage2_Engineering_Specification.pdf) describes the
governing models in sections 03–07. Use the [shared interface conventions](INTERFACES.md)
for data passed between models.

- **Electrostatics.** With potential φ, field E = −∇φ, and polarization P, the
  displacement is D = εE + P and ∇·D = ρ_free. Metal voltages set the potential on electrodes.
  The first F1 solver uses fixed top and bottom plates, insulated sides and zero free
  charge and polarization. The [analytic fixtures](../tests/physics/test_parallel_plates.py)
  check linear potential, terminal charge, and continuity of normal displacement in
  a layered dielectric. The [CFET mesh](../src/vtrim/device/mesh.py) represents a single
  sheet per tier with explicitly chosen tier order, dielectric padding and an interface-aligned
  grid. The [V1 fixture](../tests/physics/test_cfet_fields.py) uses uniform permittivity to
  verify that the two trim terminals can be driven separately under insulated outer boundaries.
- **Ferroelectric state.** The planned HZO model tracks signed, weighted domain states
  through pulses using the local electric field. It keeps retained state available for
  subsequent read and programming steps. Count polarization charge once in the field solve.
- **Device-to-circuit mapping.** Preserve signed n- and p-device thresholds and record
  the bias, units and fidelity used for coupling. F1 calculates fields and electrostatic
  coupling. Transistor current and circuit offset need the appropriate downstream model.

Detailed references: [electrostatics](physics/ELECTROSTATICS.md) ·
[ferroelectric model](physics/FERROELECTRIC.md) · [compact model](physics/COMPACT_MODEL.md) ·
[circuit & calibration methodology](METHODOLOGY.md).

Use SI internally, including C/m for terminal charge per out-of-plane length in a 2D
cross-section. Use the [setup guide](SETUP.md) for commands and the implementation sequence.
