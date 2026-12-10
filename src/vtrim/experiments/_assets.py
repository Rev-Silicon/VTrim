"""Locate the ASAP7 cards and the BSIM-CMG OSDI binary (experiment layer; reads the environment).

``VTRIM_BSIMCMG_OSDI`` (file) and ``VTRIM_ASAP7_CARDS`` (directory) override the git-ignored
defaults under ``tcad/compact/build``. None when anything is missing (callers report
unavailable); the circuit layer itself reads no environment (ADR 0004).
"""

from __future__ import annotations

import os
from pathlib import Path

from vtrim.circuit import asap7


def find(corner: str = "TT") -> asap7.Assets | None:
    osdi = os.environ.get("VTRIM_BSIMCMG_OSDI")
    cards = os.environ.get("VTRIM_ASAP7_CARDS")
    return asap7.find_assets(
        corner,
        osdi=Path(osdi) if osdi else None,
        cards_dir=Path(cards) if cards else None,
    )
