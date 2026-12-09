#!/usr/bin/env bash
# Fetch the ASAP7 predictive-PDK BSIM-CMG v107 HSPICE model cards at a pinned commit,
# verify sha256, and stage them (never committed) in $OUT_DIR.
# See docs/software/ASAP7_BSIMCMG.md. Manual use; not run in CI. Needs only git + coreutils.
#
# Source: https://github.com/The-OpenROAD-Project/asap7_pdk_r1p7 (BSD-3-Clause, read from its LICENSE).
# Output: $OUT_DIR/{7nm_TT,7nm_FF,7nm_SS}_160803.pm and LICENSE (default tcad/compact/build/asap7, git-ignored).
set -euo pipefail

REPO=https://github.com/The-OpenROAD-Project/asap7_pdk_r1p7.git
COMMIT=58d72c9d291e186a77468586ab0c43d8a21eda6a
HERE=$(cd "$(dirname "$0")" && pwd)
OUT_DIR=${OUT_DIR:-$HERE/build/asap7}
CACHE=${ASAP7_CACHE:-$HOME/.cache/vtrim-asap7}

# path-in-repo  sha256
SUMS='df0c04b7633a00c037310e9b7ee66d77edeb9c5be23879a3bad449f5bec140f6  LICENSE
684708eec0f7d5960be1df6a045de811c8dd2d6b0e1ed7d0f805a3f697f262fc  models/hspice/7nm_TT_160803.pm
cdb1f67e81cbfb49cd9f570c276dcdbab860cd1f06deb1878d0e1137911c5b56  models/hspice/7nm_FF_160803.pm
ae06193a1a31e72d759a852dabda5b4c02b631068a34a02731e7285fa7e7b302  models/hspice/7nm_SS_160803.pm'

mkdir -p "$CACHE" "$OUT_DIR"
SRC=$CACHE/asap7_pdk_r1p7
if [ ! -d "$SRC/.git" ]; then
  git init -q "$SRC"
  git -C "$SRC" remote add origin "$REPO"
fi
if [ "$(git -C "$SRC" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$COMMIT" ]; then
  git -C "$SRC" fetch -q --depth 1 origin "$COMMIT"
  git -C "$SRC" checkout -q --force "$COMMIT"
fi
head=$(git -C "$SRC" rev-parse HEAD)
[ "$head" = "$COMMIT" ] || { echo "commit mismatch: $head != $COMMIT" >&2; exit 1; }
[ -z "$(git -C "$SRC" status --porcelain --untracked-files=all)" ] \
  || { echo "cache $SRC is not clean; remove it and re-run" >&2; exit 1; }

# Verify every pinned file in the cache, then publish copies (fails loudly on any mismatch).
while read -r sum path; do
  printf '%s  %s\n' "$sum" "$SRC/$path" | sha256sum -c --quiet - \
    || { echo "sha256 MISMATCH: $path (expected $sum)" >&2; exit 1; }
done <<<"$SUMS"
while read -r sum path; do
  cp -f -- "$SRC/$path" "$OUT_DIR/$(basename "$path")"
  printf '%s  %s\n' "$sum" "$OUT_DIR/$(basename "$path")" | sha256sum -c --quiet - \
    || { echo "sha256 MISMATCH after copy: $path" >&2; exit 1; }
done <<<"$SUMS"
echo "ASAP7 cards at $COMMIT verified; staged in $OUT_DIR"
