import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np
import pytest
from sklearn.metrics import average_precision_score
from src.eval import metrics as M


def _data(n=20000, seed=0):
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < 0.05).astype(int)
    p = np.clip(rng.normal(0.25 + 0.5 * y, 0.2), 0, 1)
    a = rng.lognormal(4, 1, n)
    return y, p, a


def test_perfect_classifier():
    y = np.array([0] * 90 + [1] * 10); p = y * 0.9 + 0.05
    r = M.compute_classification_metrics(y, p, np.ones(100))
    assert r["pr_auc"] == pytest.approx(1.0) and r["roc_auc"] == pytest.approx(1.0)
    assert r["recall_at_90_precision"] == 1.0 and r["recall_at_1pct_fpr"] == 1.0 and r["fpr_legit"] == 0.0


def test_threshold_properties_on_val():
    y, p, a = _data()
    t = M.select_thresholds(y, p, a)
    assert t["p90_met_on_val"] and t["achieved_val_precision"] >= 0.90
    assert M.metrics_at_threshold(y, p, a, t["thr_p90"])["precision"] >= 0.90
    assert M.metrics_at_threshold(y, p, a, t["thr_fpr1"])["fpr_legit"] <= 0.01


def test_p90_is_lowest_qualifying_threshold():
    y, p, a = _data()
    t = M.select_thresholds(y, p, a)
    for u in np.unique(p)[np.unique(p) < t["thr_p90"]][-200:]:   # any lower distinct threshold must fail
        pr = M.metrics_at_threshold(y, p, a, u)["precision"]
        assert pr is None or pr < 0.90


def test_cost_threshold_matches_bruteforce():
    y, p, a = _data(3000)
    t = M.select_thresholds(y, p, a)
    cands = np.r_[np.unique(p), np.inf]
    best = min(M.metrics_at_threshold(y, p, a, u)["expected_cost"] for u in cands)
    assert M.metrics_at_threshold(y, p, a, t["thr_cost"])["expected_cost"] == pytest.approx(best)


def test_p90_fallback_when_unreachable():
    # 10 highest-scored rows are negatives, then positives are only 30% of the rest -> precision never >= 0.90
    y = np.r_[np.zeros(10), (np.arange(90) % 10 < 3).astype(int)]
    p = np.linspace(1.0, 0.0, 100)
    t = M.select_thresholds(y, p)
    assert not t["p90_met_on_val"] and t["achieved_val_precision"] < 0.90


def test_p90_support_is_reported():
    y, p, a = _data()
    t = M.select_thresholds(y, p, a)
    at = M.metrics_at_threshold(y, p, a, t["thr_p90"])
    assert t["val_alerts_at_p90"] == at["tp"] + at["fp"] and t["val_tp_at_p90"] == at["tp"]


def test_apply_does_not_reselect():
    y, p, a = _data()
    fixed = {"thr_p90": 0.7, "thr_fpr1": 0.8, "thr_cost": 0.5, "cost_params": M.DEFAULT_COST}
    r = M.compute_classification_metrics(y, p, a, thresholds=fixed)
    assert r["at_p90"]["threshold"] == 0.7 and r["thresholds"] is fixed


def test_expected_cost_formula():
    y = np.array([1, 0, 1, 0]); p = np.array([0.9, 0.8, 0.1, 0.1]); a = np.array([100., 50., 200., 10.])
    r = M.metrics_at_threshold(y, p, a, 0.5)   # alerts: rows 0 (TP), 1 (FP); missed: row 2 (FN)
    assert r["expected_cost"] == pytest.approx(5.0 + (200 + 15)) and (r["tp"], r["fp"], r["fn"], r["tn"]) == (1, 1, 1, 1)


def test_single_class_slice_is_safe():
    y = np.zeros(50, int); p = np.random.default_rng(0).random(50)
    r = M.compute_classification_metrics(y, p, thresholds={"thr_p90": .5, "thr_fpr1": .5, "thr_cost": .5})
    assert r["pr_auc"] is None and r["roc_auc"] is None


def test_block_bootstrap_resamples_blocks_not_rows():
    n_blocks, size = 40, 25
    blocks = np.repeat(np.arange(n_blocks), size)
    y = (np.arange(len(blocks)) % 7 == 0).astype(int)
    p = blocks.astype(float)                      # prob encodes block id so we can inspect resamples
    seen = []
    def fn(yy, pp):
        _, c = np.unique(pp, return_counts=True)
        seen.append(c); return float(len(yy))
    M.block_bootstrap_ci(y, p, blocks, fn, n_boot=50, seed=0)
    assert all((c % size == 0).all() for c in seen)           # whole blocks only
    assert any((c > size).any() for c in seen)                # with replacement


def test_block_bootstrap_ci_brackets_point_estimate():
    y, p, a = _data(30000)
    blocks = np.arange(len(y)) // 500
    lo, hi = M.block_bootstrap_ci(y, p, blocks, average_precision_score, n_boot=200, seed=42)
    assert lo < average_precision_score(y, p) < hi
    assert (lo, hi) == M.block_bootstrap_ci(y, p, blocks, average_precision_score, n_boot=200, seed=42)
