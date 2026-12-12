from __future__ import annotations
from pathlib import Path
from typing import Literal
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = ("APPROVE", "CHALLENGE", "HOLD", "BLOCK")


def load_cost_config(path: str | Path | None = None) -> dict:
    p = Path(path) if path else ROOT / "configs" / "cost_matrix.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def dataset_cfg(dataset: str, cfg: dict | None = None) -> dict:
    """cfg = paramètres du dataset (pas le fichier entier). None -> lit le YAML."""
    return cfg if cfg is not None else load_cost_config()[dataset]


def costs_array(p, amount, c: dict) -> np.ndarray:
    """Version vectorisée. Retourne un tableau (..., 4) ordonné APPROVE, CHALLENGE, HOLD, BLOCK."""
    p = np.asarray(p, dtype=float)
    a = np.asarray(amount, dtype=float)
    loss = c["fn_amount_multiplier"] * a + c["chargeback_fee"]
    ap = p * loss
    ch = (c["challenge_fixed_cost"] + (1 - c["challenge_catch_rate"]) * p * loss
          + (1 - p) * c["challenge_abandon_rate"] * (c["challenge_abandon_loss_pct"] * a + 1.0))
    hd = c["hold_review_cost"] + (1 - c["hold_catch_rate"]) * p * loss + (1 - p) * c["hold_friction_cost"]
    bk = c["block_review_cost"] + (1 - c["block_catch_rate"]) * p * loss + (1 - p) * c["block_friction_cost"]
    return np.stack(np.broadcast_arrays(ap, ch, hd, bk), axis=-1)


def compute_expected_costs(p_fraud: float, amount: float, dataset: Literal["ieee", "paysim"],
                           cfg: dict | None = None) -> dict[str, float]:
    arr = costs_array(p_fraud, amount, dataset_cfg(dataset, cfg))
    return {a: float(v) for a, v in zip(ACTIONS, arr)}


def decide_cost_optimal(p_fraud: float, amount: float, dataset: Literal["ieee", "paysim"],
                        cfg: dict | None = None) -> tuple[dict[str, float], str, float]:
    costs = compute_expected_costs(p_fraud, amount, dataset, cfg)
    order = sorted(range(4), key=lambda i: (costs[ACTIONS[i]], i))  # égalité -> action la moins restrictive
    best, second = ACTIONS[order[0]], ACTIONS[order[1]]
    return costs, best, max(0.0, costs[second] - costs[best])


def compute_amount_bucket_thresholds(dataset: Literal["ieee", "paysim"], buckets=(10, 50, 200, 1000, 5000),
                                     cfg: dict | None = None, grid: int = 20001) -> list[dict]:
    """t_low : 1er p où APPROVE n'est plus optimal. t_high : 1er p où HOLD/BLOCK devient optimal."""
    c = dataset_cfg(dataset, cfg)
    ps = np.linspace(0.0, 1.0, grid)[1:-1]
    out = []
    for amt in buckets:
        best = costs_array(ps, amt, c).argmin(axis=1)
        lo, hi = best >= 1, best >= 2
        out.append({"amount": amt,
                    "t_low": float(ps[lo.argmax()]) if lo.any() else None,
                    "t_high": float(ps[hi.argmax()]) if hi.any() else None})
    return out