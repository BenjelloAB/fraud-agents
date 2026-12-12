
from __future__ import annotations
import itertools
import numpy as np
from src.policy.cost_matrix import ACTIONS, costs_array, dataset_cfg


def run_cost_sensitivity_grid(y_true, y_prob, amounts, dataset: str, base_cfg: dict | None = None) -> list[dict]:
    base = dataset_cfg(dataset, base_cfg)
    y = np.asarray(y_true).astype(int)
    p = np.clip(np.asarray(y_prob, float), 0, 1)
    a = np.asarray(amounts, float)
    rows, idx = [], np.arange(len(p))
    for bf, cb, cr in itertools.product((0.5, 1.0, 2.0), (0.5, 1.0, 2.0), (0.5, 0.75, 0.95)):
        c = dict(base)
        c["block_friction_cost"] *= bf
        c["chargeback_fee"] *= cb
        c["challenge_catch_rate"] = cr
        exp = costs_array(p, a, c)
        best = exp.argmin(axis=1)
        outcome = np.where((y == 1)[:, None], costs_array(np.ones_like(p), a, c), costs_array(np.zeros_like(p), a, c))
        dist = np.bincount(best, minlength=4) / len(p)
        rows.append({"block_friction_x": bf, "chargeback_x": cb, "challenge_catch_rate": cr,
                     "total_expected_cost": float(exp[idx, best].sum()),
                     "total_realized_cost": float(outcome[idx, best].sum()),
                     "action_distribution": {k: float(v) for k, v in zip(ACTIONS, dist)}})
    return rows
