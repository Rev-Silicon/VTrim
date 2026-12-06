#!/usr/bin/env bash
# Fetch OpenVAF-Reloaded (pinned commit), build it, fetch BSIM-CMG 111.0.0
# Verilog-A (pinned sha256) and compile it to bsimcmg.osdi.
# Manual use only; never run in CI by default. See docs/software/OPENVAF_BSIMCMG.md.
#
# Prerequisites (open-source, installed by you): rust (rustup), git, curl,
# LLVM 18 dev packages (llvm-18-dev libclang-18-dev clang-18 lld-18 libpolly-18-dev,
# from apt.llvm.org on Ubuntu 22.04), zlib1g-dev, libzstd-dev.
# The prebuilt Reloaded release binary needs glibc >= 2.39 and does not run on 22.04.
#
# Output: $OUT_DIR/bsimcmg.osdi (default tcad/compact/build, git-ignored).
set -euo pipefail

OPENVAF_REPO=https://github.com/OpenVAF/OpenVAF-Reloaded.git
OPENVAF_TAG=v24.0.2mob
OPENVAF_COMMIT=fdf2522b70f42793f64b1c72f0195c96dea0cc19
RAW=https://raw.githubusercontent.com/OpenVAF/OpenVAF-Reloaded/${OPENVAF_COMMIT}/integration_tests/BSIMCMG
LLVM_PREFIX=${LLVM_SYS_181_PREFIX:-/usr/lib/llvm-18}
HERE=$(cd "$(dirname "$0")" && pwd)
OUT_DIR=${OUT_DIR:-$HERE/build}
WORK=${WORK:-$HOME/.cache/vtrim-osdi}
mkdir -p "$OUT_DIR" "$WORK/bsimcmg"

# 1. OpenVAF-Reloaded at the pinned commit.
if [ ! -d "$WORK/OpenVAF-Reloaded" ]; then
  git clone --depth 1 --branch "$OPENVAF_TAG" "$OPENVAF_REPO" "$WORK/OpenVAF-Reloaded"
fi
[ "$(git -C "$WORK/OpenVAF-Reloaded" rev-parse HEAD)" = "$OPENVAF_COMMIT" ] \
  || { echo "OpenVAF commit mismatch" >&2; exit 1; }
if [ ! -x "$WORK/OpenVAF-Reloaded/target/release/openvaf-r" ]; then
  (cd "$WORK/OpenVAF-Reloaded" && git submodule update --init --depth 1 \
    && LLVM_SYS_181_PREFIX=$LLVM_PREFIX PATH=$LLVM_PREFIX/bin:$PATH \
       cargo build --release --locked -p openvaf-driver --features llvm18)
fi
OPENVAF=$WORK/OpenVAF-Reloaded/target/release/openvaf-r

# 2. BSIM-CMG 111.0.0 Verilog-A (ECL-2.0), pinned sha256.
while read -r sha name; do
  [ -f "$WORK/bsimcmg/$name" ] || curl -sfL "$RAW/$name" -o "$WORK/bsimcmg/$name"
  echo "$sha  $WORK/bsimcmg/$name" | sha256sum -c --quiet - \
    || { echo "sha256 mismatch: $name" >&2; exit 1; }
done <<'SUMS'
befbba29779f29f2eef5f222f310d6987c19d1ec0224fd9bcd69e95936c4a96e bsimcmg.va
0f8072f7783560f483fd5c0246dbb7120e809f940d0eac253185f5e66cba93f9 bsimcmg_body.include
82b0e2c103abc3cd4882fcfd833b84b67e8137bbbb123435b64788a529e5e544 bsimcmg_checking.include
cb7720215c4af2bb2ea50690ecae079c46323493cbf7c7df81fcae16b8ff7329 bsimcmg_initialization.include
b11b8f0912bbd30f311886f511027bf57c5b714420e52228d888a840db11c00d bsimcmg_macros.include
5841bfd69250cc4e145056daa2fbb6fae50aaf8d1fde64874026562e834986be bsimcmg_noise.include
6ffaf972b02e943ad420533d49bac61bf07d743cfe3763f322dbd271472fd63c bsimcmg_parameters.include
f2b734b3da20d86bd50d2f1c6d99b30c6af7d7634952cf0fd6d95d05ac449b2d bsimcmg_variables.include
b7c08127d3ae1bb645499d75d557443d3f9320da684862d4eb5c97d01eaf20e8 LICENSE.txt
SUMS

# 3. Compile.
"$OPENVAF" "$WORK/bsimcmg/bsimcmg.va" -o "$OUT_DIR/bsimcmg.osdi"
sha256sum "$OUT_DIR/bsimcmg.osdi"
echo "built $OUT_DIR/bsimcmg.osdi"
