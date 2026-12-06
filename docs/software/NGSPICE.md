# ngspice (source build with OSDI)

| Item | Value |
|---|---|
| Reference | 45.2 (`tests/snapshots/manifest.json`; CI uses the Ubuntu 26.04 apt package) |
| Source build used for the WSL2 development environment | 45.2, official tarball, built on Ubuntu 22.04 with gcc 11.4.0 |
| Tarball | `https://sourceforge.net/projects/ngspice/files/ng-spice-rework/old-releases/45.2/ngspice-45.2.tar.gz` |
| sha256 | `ba8345f4c3774714c10f33d7da850d361cec7d14b3a295d0dc9fd96f7423812d` |
| Licence | BSD-3-Clause (ngspice core); built and used as a separate tool, not redistributed |

Release 45.2 is no longer under `ng-spice-rework/45.2/` (that path gives HTTP 404); it moved to
`ng-spice-rework/old-releases/45.2/` when 47 was released. The current top-level release is 47.

A source build of the same version as the CI apt package is "the same ngspice version", not
"the same binary": Debian and Ubuntu choose their own configure flags, so numerical results can
differ in the last bits. Snapshot comparisons treat a hash-only difference as a warning.

## Build

```bash
sudo apt install -y build-essential bison flex autoconf automake libtool libreadline-dev
mkdir -p ~/dl/ngspice && cd ~/dl/ngspice
curl -fL -o ngspice-45.2.tar.gz \
  https://sourceforge.net/projects/ngspice/files/ng-spice-rework/old-releases/45.2/ngspice-45.2.tar.gz
echo "ba8345f4c3774714c10f33d7da850d361cec7d14b3a295d0dc9fd96f7423812d  ngspice-45.2.tar.gz" | sha256sum -c -
tar xzf ngspice-45.2.tar.gz && mkdir build && cd build
../ngspice-45.2/configure --prefix=$HOME/.local/opt/ngspice-45.2 \
  --with-x=no --enable-osdi --enable-openmp --with-readline=yes --disable-debug
make -j8 && make install
mkdir -p ~/.local/bin && ln -sf ~/.local/opt/ngspice-45.2/bin/ngspice ~/.local/bin/ngspice
```

The tarball ships a pre-generated `configure`, so no `autoreconf` step is needed. The configure
summary line `OSDI features included` confirms OSDI support. `--enable-xspice`, `--enable-cider`
and the shared library were not requested; the apt package enables more of them, which is one
reason the binaries differ.

Why the symlink: `machine.toml` (`ngspice = ...`) is enough for `vtrim run` and `vtrim doctor`,
but the `needs_ngspice` pytest fixtures look ngspice up on `PATH` (and fail under
`VTRIM_REQUIRE_NGSPICE=1`), so keep `~/.local/bin` on `PATH` as well.

## Verify

```bash
ngspice -v                                  # "ngspice-45.2 : Circuit level simulation program"
uv run vtrim doctor --functional --require-ngspice
```

`--functional` runs a one-resistor `.op` through the normal runner and then calls
`pre_osdi` on a file that does not exist. A build with OSDI answers
`Error opening osdi lib ...` (the command exists); a build without it answers
`pre_osdi: no such command available in ngspice`. The probe reports which one it saw. This shows
that OSDI loading is compiled in; it does not test any OSDI model (no compiled `.osdi` model
file, such as BSIM-CMG, is part of this setup).
