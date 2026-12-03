# VTrim setup and workflow

## Start from a checkout

Install Git if you need to clone the repository. On Windows with WinGet, run
`winget install --id=astral-sh.uv -e` and open a fresh PowerShell window. On Linux,
follow the [official uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).
Check installation with `uv --version`. uv uses Python 3.12 from [`.python-version`](../.python-version)
and installs the locked dependencies into a local `.venv`. A first setup generally needs
network access for downloads. See the [uv project guide](https://docs.astral.sh/uv/guides/projects/).

From the repository root on Linux or macOS:

```bash
bash scripts/bootstrap.sh
```

From the repository root in Windows PowerShell:

```powershell
.\scripts\bootstrap.ps1
```

Both scripts run the following commands. You can also run them directly in either shell:

```text
uv sync --locked
uv run --locked vtrim doctor
uv run --locked python scripts/check.py
```

When you move to Linux, check out the branch containing the work in a Linux directory and
run the bootstrap there. Recreate `.venv` on that OS. The lockfile travels with the source
code and the operating system supplies its own native binaries.

## Add circuit tools when you reach E05 and E06

On Debian or Ubuntu, install ngspice with the system package manager. Use your distribution's
package manager on other Linux distributions. The ngspice project provides Windows builds.
See the [ngspice installation notes](https://ngspice.sourceforge.io/download.html).

```bash
sudo apt update
sudo apt install ngspice
ngspice --version
uv run --locked vtrim doctor --require-ngspice
```

The last command checks that the executable is on `PATH`. A circuit smoke run will verify
that it can run the VTrim netlist once that netlist exists. Install GNU Make if you want
the short Makefile commands. The Python checks run directly in either shell.

## Tool map

| Tool | What VTrim uses it for | When to set it up |
|---|---|---|
| Git and GitHub | Branches, reviews and a commit identifier for each result | Repo work |
| uv, Python 3.12, `uv.lock` | Recreate the Python environment and run scripts | Bootstrap |
| NumPy and SciPy | Arrays, sparse electrostatic solves, and numerical analysis | Bootstrap |
| PyYAML, JSON Schema and Pydantic | Read configurations, validate file structure and represent provenanced parameters and manifests | Bootstrap |
| Hatchling | Build and install the local Python package and its `vtrim` command | Installed by uv as needed |
| Ruff, mypy and pytest | Check style, static types, and behavior against unit tests and analytic references | Bootstrap |
| GitHub Actions | Run PR checks and the Ubuntu smoke workflow | GitHub runs it |
| GNU Make | Shortcuts such as `make check` and `make smoke` | Optional |
| ngspice | Simulate inverter and sense-amplifier circuits from SPICE netlists | Circuit phase |
| Matplotlib | Plot fields, waveforms and statistics from saved data | Included in bootstrap |
| Streamlit | Read saved manifests and plots in the demo app | Demo phase |
| Gmsh | Generate meshes for geometry beyond the structured-grid baseline | Optional meshing |
| DEVSIM | Model carrier charge and transport for higher-fidelity device checks | Optional device simulation |
| Commercial TCAD and BSIM-CMG | Import higher-fidelity device data or use a compact transistor model with compatible model cards | Optional, subject to access, compatibility and provenance |

For an optional Python tool, select the corresponding extra for the command, for example
`uv run --locked --extra demo vtrim doctor`. The other extras are `mesh` and `tcad`. See the
[dependency declarations](../pyproject.toml) for the exact grouping.

## Build and verify in this order

1. **E01 geometry and electrostatics.** Solve an analytic parallel-plate case and a two-layer
   dielectric case first. Compare potential, field, and charge per metre with the known
   solutions. The fixture commands below also generate region-tagged B0, B1 and V1 meshes
   and check a fixed-voltage field solve on V1.
2. **E02 ferroelectric state and E03 coupling.** Check pulse history, bounded polarization,
   and save/reload behavior. Measure how retained polarization changes the simulated channel
   potential under explicit screening and boundary assumptions.
3. **E04–E06 device and circuit baselines.** Establish the compact transistor mapping for the
   available fidelity. Simulate an inverter, then a sense amplifier, and verify the offset
   measurement against a known injected offset.
4. **E07 program and verify.** Connect the measured circuit offset to a bounded controller.
   Apply a pulse and then remeasure at read bias. Record each decision and failure.
5. **E08–E10 comparison and reporting.** Reuse the same mismatch samples across variants,
   account for failed runs, and report uncertainty, drift and overhead. Use saved manifests
   to trace figures and demo outputs back to the code and inputs.

```text
uv run --locked pytest -q tests/physics/test_parallel_plates.py
uv run --locked python scripts/e01_fixture.py --variant V1 --subdivisions 2
uv run --locked vtrim list
```

The E01 script prints JSON marked `is_fixture: true` and `classification: assumed`.
It reports mesh areas and electrode node counts for each variant. V1 also reports F1
conductor charges from a fixed-voltage solve with uniform permittivity. Use `--variant B0`
or `--variant B1` for geometry alone, or `--upper-tier p` to swap the tier order.

The preview and pytest checks produce no experiment manifest. The current `vtrim run E01`
entry point reports `unavailable` for a full experiment. The [roadmap](ROADMAP.md) tracks
phase gates and [brief 00](../briefs/00_project_overview.md) records the latest milestone.
