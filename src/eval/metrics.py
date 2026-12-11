"""Reusable metrics for M1-M10.

Rules enforced here:
  * thresholds are SELECTED on val (thresholds=None) and merely APPLIED on test (thresholds=dict);
  * mandatory metrics: pr_auc, recall_at_90_precision, recall_at_1pct_fpr, alert_rate, fpr_legit,
    expected_cost, brier  (roc_auc is secondary only);
  * block bootstrap resamples TIME BLOCKS, never rows.

Cost model (DRAFT assumptions, to be replaced by configs/cost_matrix.yaml in M5):
  FN cost = amount + fn_cost_base (15.0); FP cost = fp_cost (5.0); TP/TN cost 0.
"""
from __future__ import annotations
from typing import Callable
import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

DEFAULT_COST = {"fn_cost_base": 15.0, "fp_cost": 5.0}  # ASSUMPTION (draft, M1 only)


def _as_arrays(y_true, y_prob, amounts):
    y = np.asarray(y_true).astype(np.int8)
    p = np.asarray(y_prob, dtype=np.float64)
    a = np.zeros(len(y)) if amounts is None else np.asarray(amounts, dtype=np.float64)
    if not (len(y) == len(p) == len(a)):
        raise ValueError("y_true, y_prob, amounts must have equal length")
    return y, p, a


def _sweep(y, p, a, cost):
    """Cumulative stats when alerting every row with prob >= p[k-1], at each distinct-prob boundary.
    Returns thr (len m), k (alerts), tp, fp, fn_cost_missed; plus the k=0 (no alert) row first."""
    order = np.argsort(-p, kind="stable")
    ps, ys, as_ = p[order], y[order], a[order]
    tp = np.cumsum(ys)
    fp = np.cumsum(1 - ys)
    fn_amt = ys * (as_ + cost["fn_cost_base"])
    missed = fn_amt.sum() - np.cumsum(fn_amt)
    last = np.r_[ps[1:] != ps[:-1], True]  # last row of each tie group = valid cut
    k = np.arange(1, len(ps) + 1)[last]
    thr = ps[last]
    k = np.r_[0, k]; tp = np.r_[0, tp[last]]; fp = np.r_[0, fp[last]]
    missed = np.r_[fn_amt.sum(), missed[last]]
    thr = np.r_[np.inf, thr]
    return thr, k, tp, fp, missed


def select_thresholds(y_true, y_prob, amounts=None, cost_params=None) -> dict:
    """Pick thr_p90 / thr_fpr1 / thr_cost. Call on VAL only."""
    cost = {**DEFAULT_COST, **(cost_params or {})}
    y, p, a = _as_arrays(y_true, y_prob, amounts)
    pos, neg = int(y.sum()), int((1 - y).sum())
    if pos == 0 or neg == 0:
        raise ValueError("threshold selection needs both classes present")
    thr, k, tp, fp, missed = _sweep(y, p, a, cost)

    with np.errstate(divide="ignore", invalid="ignore"):
        prec = np.where(k > 0, tp / k, 0.0)
    ok = np.where((prec >= 0.90) & (k > 0))[0]
    if len(ok):
        i90, p90_met = ok[-1], True              # lowest threshold (largest k) still >= 0.90 precision
    else:
        i90, p90_met = int(np.argmax(prec)), False  # fallback: best achievable precision
        # among ties for the max, prefer the largest k (lowest threshold)
        i90 = int(np.where(prec == prec.max())[0][-1])

    fpr = fp / neg
    ifpr = np.where(fpr <= 0.01)[0][-1]          # k=0 always qualifies, so non-empty
    cost_k = fp * cost["fp_cost"] + missed
    icost = int(np.argmin(cost_k))

    return {"thr_p90": float(thr[i90]), "thr_fpr1": float(thr[ifpr]), "thr_cost": float(thr[icost]),
            "achieved_val_precision": float(prec[i90]), "p90_met_on_val": bool(p90_met),
            # support: "precision >= 0.90" on a handful of alerts is meaningless, so always report it
            "val_alerts_at_p90": int(k[i90]), "val_tp_at_p90": int(tp[i90]),
            "achieved_val_fpr_at_fpr1": float(fpr[ifpr]), "cost_params": cost}


def metrics_at_threshold(y_true, y_prob, amounts, thr: float, cost_params=None) -> dict:
    cost = {**DEFAULT_COST, **(cost_params or {})}
    y, p, a = _as_arrays(y_true, y_prob, amounts)
    alert = p >= thr
    tp = int((alert & (y == 1)).sum()); fp = int((alert & (y == 0)).sum())
    fn = int((~alert & (y == 1)).sum()); tn = int((~alert & (y == 0)).sum())
    exp_cost = fp * cost["fp_cost"] + float((a[(~alert) & (y == 1)] + cost["fn_cost_base"]).sum())
    no_model = float((a[y == 1] + cost["fn_cost_base"]).sum())
    return {"threshold": float(thr), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "recall": tp / (tp + fn) if tp + fn else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "fpr_legit": fp / (fp + tn) if fp + tn else None,
            "alert_rate": float(alert.mean()),
            "expected_cost": float(exp_cost),
            "expected_cost_per_txn": float(exp_cost / len(y)),
            "cost_if_no_model": no_model}


def compute_classification_metrics(y_true, y_prob, amounts=None, thresholds: dict | None = None,
                                   cost_params: dict | None = None) -> dict:
    """thresholds=None -> select on THIS data (use val only). thresholds=dict -> apply (test)."""
    y, p, a = _as_arrays(y_true, y_prob, amounts)
    n_pos = int(y.sum())
    out = {"n": int(len(y)), "n_pos": n_pos, "prevalence": float(y.mean()) if len(y) else None}
    two_class = 0 < n_pos < len(y)
    out["pr_auc"] = float(average_precision_score(y, p)) if n_pos else None
    out["roc_auc"] = float(roc_auc_score(y, p)) if two_class else None  # secondary
    out["brier"] = float(brier_score_loss(y, p)) if len(y) else None
    if thresholds is None:
        thresholds = select_thresholds(y, p, a, cost_params)
    out["thresholds"] = thresholds
    cp = thresholds.get("cost_params", cost_params)
    out["at_p90"] = metrics_at_threshold(y, p, a, thresholds["thr_p90"], cp)
    out["at_fpr1"] = metrics_at_threshold(y, p, a, thresholds["thr_fpr1"], cp)
    out["at_cost"] = metrics_at_threshold(y, p, a, thresholds["thr_cost"], cp)
    # flat headline keys required across M1-M10
    out["recall_at_90_precision"] = out["at_p90"]["recall"]
    out["recall_at_1pct_fpr"] = out["at_fpr1"]["recall"]
    out["alert_rate"] = out["at_cost"]["alert_rate"]
    out["fpr_legit"] = out["at_cost"]["fpr_legit"]
    out["expected_cost"] = out["at_cost"]["expected_cost"]
    return out


def block_bootstrap_ci(y_true, y_prob, time_blocks, metric_fn: Callable, n_boot: int = 500,
                       seed: int = 42, alpha: float = 0.05) -> tuple[float, float]:
    """(1-alpha) percentile CI by resampling whole time blocks (e.g. day index) with replacement.
    Rows are NEVER resampled individually. Resamples lacking both classes are skipped."""
    y = np.asarray(y_true); p = np.asarray(y_prob); b = np.asarray(time_blocks)
    order = np.argsort(b, kind="stable")
    _, start = np.unique(b[order], return_index=True)
    groups = np.split(order, start[1:])
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(groups), len(groups))
        idx = np.concatenate([groups[i] for i in pick])
        yy = y[idx]
        if yy.min() == yy.max():
            continue
        v = metric_fn(yy, p[idx])
        if v is not None and np.isfinite(v):
            vals.append(v)
    if not vals:
        raise ValueError("no valid bootstrap resamples (single-class everywhere?)")
    lo, hi = np.quantile(vals, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)
