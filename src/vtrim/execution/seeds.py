"""Per-sample seeds that depend only on (master seed, sample index) (ADR 0004 section 4).

``SeedSequence.spawn()`` is avoided on purpose: its children depend on call order.
"""

from __future__ import annotations

import numpy as np


def sample_seed(master_seed: int, sample_index: int) -> int:
    """Stable 64-bit seed for one sample. Order-independent: same inputs, same value."""
    if isinstance(master_seed, bool) or not isinstance(master_seed, int) or master_seed < 0:
        raise ValueError(f"master_seed must be a non-negative int, got {master_seed!r}")
    if isinstance(sample_index, bool) or not isinstance(sample_index, int) or sample_index < 0:
        raise ValueError(f"sample_index must be a non-negative int, got {sample_index!r}")
    ss = np.random.SeedSequence(master_seed, spawn_key=(sample_index,))
    return int(ss.generate_state(1, dtype=np.uint64)[0])
