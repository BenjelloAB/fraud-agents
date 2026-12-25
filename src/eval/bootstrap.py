"""Paired block bootstrap on IDENTICAL case ids (rule 3). Blocks = time blocks, never single rows."""
from __future__ import annotations

from typing import Callable

import numpy as np


def align(rec_a: list[dict], rec_b: list[dict]) -> tuple[list[dict], list[dict]]:
    ia, ib = {r["case_id"]: r for r in rec_a}, {r["case_id"]: r for r in rec_b}
    if set(ia) != set(ib):
        raise ValueError(f"paired comparison needs identical case ids: only-A={len(set(ia)-set(ib))} only-B={len(set(ib)-set(ia))}")
    ids = sorted(ia)
    return [ia[i] for i in ids], [ib[i] for i in ids]


def paired_block_bootstrap(rec_a, rec_b, stat: Callable[[list[dict]], float], block_key="day", n_boot=500,
                           seed=42, alpha=0.05) -> dict:
    """CI of stat(A) - stat(B) resampling whole blocks with replacement (same blocks for A and B)."""
    a, b = align(rec_a, rec_b)
    blocks = np.array([r.get(block_key, 0) for r in a])
    groups = [np.flatnonzero(blocks == u) for u in np.unique(blocks)]
    rng = np.random.default_rng(seed)
    point = stat(a) - stat(b)
    vals = []
    for _ in range(n_boot):
        idx = np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])
        try:
            v = stat([a[i] for i in idx]) - stat([b[i] for i in idx])
        except (ZeroDivisionError, ValueError):
            continue
        if np.isfinite(v):
            vals.append(v)
    if not vals:
        return {"delta": float(point), "ci95": None, "n_boot_valid": 0}
    lo, hi = np.quantile(vals, [alpha / 2, 1 - alpha / 2])
    return {"delta": float(point), "ci95": [float(lo), float(hi)], "excludes_zero": bool(lo > 0 or hi < 0),
            "n_boot_valid": len(vals), "n_blocks": len(groups)}
