"""Chronological 70/15/15 splits. Never random.

Cut points are *timestamps*, not row positions: every row with time < val_start is train,
val_start <= time < test_start is val, time >= test_start is test. Rows sharing a timestamp
therefore can never straddle a split boundary (ties go to the later split).
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd

SPLITS = ("train", "val", "test")


def chronological_order(time: np.ndarray, tie: np.ndarray | None = None) -> np.ndarray:
    """Indices that sort by time ascending; ties broken by `tie` (e.g. TransactionID) else row index."""
    time = np.asarray(time)
    tie = np.arange(len(time)) if tie is None else np.asarray(tie)
    return np.lexsort((tie, time))


def compute_cutoffs(time: np.ndarray, train: float = 0.70, val: float = 0.15) -> tuple[float, float]:
    """Return (val_start, test_start): the timestamps at the 70% and 85% row quantiles."""
    t = np.sort(np.asarray(time))
    n = len(t)
    i1, i2 = int(round(train * n)), int(round((train + val) * n))
    c1, c2 = t[min(i1, n - 1)], t[min(i2, n - 1)]
    if not c1 < c2:
        raise ValueError("degenerate split: val window collapsed onto a single timestamp")
    return c1.item() if hasattr(c1, "item") else c1, c2.item() if hasattr(c2, "item") else c2


def assign_split(time: np.ndarray, val_start, test_start) -> np.ndarray:
    time = np.asarray(time)
    out = np.full(len(time), "train", dtype=object)
    out[time >= val_start] = "val"
    out[time >= test_start] = "test"
    return out


def make_split_spec(dataset: str, df: pd.DataFrame, time_col: str, label_col: str,
                    split_cfg, label_delay: int, time_unit: str) -> dict:
    """Build the JSON-serialisable split description for one dataset."""
    t = df[time_col].to_numpy()
    val_start, test_start = compute_cutoffs(t, split_cfg.train, split_cfg.val)
    lab = assign_split(t, val_start, test_start)
    y = df[label_col].to_numpy()
    spec = {
        "dataset": dataset, "time_col": time_col, "time_unit": time_unit,
        "ratios": {"train": split_cfg.train, "val": split_cfg.val, "test": split_cfg.test},
        "val_start": val_start, "test_start": test_start,
        "row_counts": {}, "fraud_counts": {}, "fraud_rates": {},
        "train_time_range": None, "val_time_range": None, "test_time_range": None,
        "label_delay": label_delay,
    }
    for s in SPLITS:
        m = lab == s
        spec["row_counts"][s] = int(m.sum())
        spec["fraud_counts"][s] = int(y[m].sum())
        spec["fraud_rates"][s] = float(y[m].mean()) if m.any() else None
        spec[f"{s}_time_range"] = [t[m].min().item(), t[m].max().item()]
    # D-03 bookkeeping: train labels that would NOT yet be known when the val window opens.
    spec["train_rows_label_unknown_at_val_start"] = int(((lab == "train") & (t + label_delay > val_start)).sum())
    return spec


def write_split(spec: dict, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(spec, indent=2), encoding="utf-8")


def load_split(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
