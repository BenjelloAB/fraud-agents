"""Calibrated LightGBM baselines (M1). No entity-history features here (that is M2).

Protocol (see Golden Rules): train on train; early stopping on val; calibrator + thresholds fitted on
val; test touched ONCE. Time columns enter only as hour / day_idx (raw TransactionDT / step dropped:
monotone in time, so a tree cannot use it out-of-range on a chronological split).
"""
from __future__ import annotations
import json
import subprocess
from pathlib import Path
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import average_precision_score, brier_score_loss

try:  # sklearn >= 1.6
    from sklearn.frozen import FrozenEstimator
except ImportError as e:  # pragma: no cover
    raise ImportError("M1 needs scikit-learn>=1.6 (sklearn.frozen.FrozenEstimator)") from e

from src.data.loaders import PAYSIM_BALANCE_COLS, paysim_balance_errors
from src.data.splits import assign_split
from src.eval.metrics import block_bootstrap_ci, compute_classification_metrics

# ---------------------------------------------------------------- feature construction
IEEE_DROP = {"TransactionID", "isFraud", "TransactionDT", "entity_id"}


def add_time_cols_ieee(df: pd.DataFrame) -> pd.DataFrame:
    df["hour"] = ((df["TransactionDT"] // 3600) % 24).astype("int16")
    df["day_idx"] = (df["TransactionDT"] // 86400).astype("int32")
    return df


def add_time_cols_paysim(df: pd.DataFrame) -> pd.DataFrame:
    df["hour"] = (df["step"] % 24).astype("int16")
    df["day_idx"] = ((df["step"] - 1) // 24).astype("int32")
    return df


def ieee_feature_cols(df: pd.DataFrame, include_day_idx: bool = True) -> list[str]:
    drop = set(IEEE_DROP) | ({"day_idx"} if not include_day_idx else set())
    return [c for c in df.columns if c not in drop]


def paysim_feature_cols(with_balances: bool) -> list[str]:
    cols = ["type", "amount", "hour", "day_idx"]
    if with_balances:
        cols += PAYSIM_BALANCE_COLS + ["err_orig", "err_dest"]
    return cols


def add_paysim_balance_deltas(df: pd.DataFrame) -> pd.DataFrame:
    df["err_orig"], df["err_dest"] = paysim_balance_errors(df)
    return df


def _encode(frames: dict[str, pd.DataFrame], cols: list[str], train_key: str = "train"):
    """bool -> int8; non-numeric -> pandas Categorical with levels from TRAIN only (unseen -> NaN)."""
    cat_cols, levels = [], {}
    tr = frames[train_key]
    for c in cols:
        if pd.api.types.is_bool_dtype(tr[c]):
            for f in frames.values():
                f[c] = f[c].astype("int8")
        elif not pd.api.types.is_numeric_dtype(tr[c]):
            lv = pd.unique(tr[c].astype("string").dropna()).tolist()
            levels[c] = lv
            cat_cols.append(c)
            for f in frames.values():
                vals = f[c].astype("string").astype(object)
                vals = vals.where(vals.isin(lv), np.nan)
                f[c] = pd.Categorical(vals, categories=lv)
    return cat_cols, levels


# ---------------------------------------------------------------- model + calibration
def lgbm_params(seed: int) -> dict:
    return dict(n_estimators=1000, learning_rate=0.05, num_leaves=63, class_weight="balanced",
                random_state=seed, n_jobs=-1, verbose=-1)


def fit_lgbm(Xtr, ytr, Xva, yva, seed: int) -> lgb.LGBMClassifier:
    m = lgb.LGBMClassifier(**lgbm_params(seed))
    m.fit(Xtr, ytr, eval_set=[(Xva, yva)], eval_metric="average_precision",
          callbacks=[lgb.early_stopping(50, verbose=False)])
    return m


def _calibrator(model, method: str, X, y):
    # ensemble=False -> ONE calibrator fitted on all of X (frozen model => no refit, no CV averaging)
    return CalibratedClassifierCV(FrozenEstimator(model), method=method, ensemble=False).fit(X, y)


def select_calibrator(model, Xva, yva) -> tuple[object, dict]:
    """Isotonic vs sigmoid. In-sample val Brier always flatters isotonic, so we pick by Brier on the
    SECOND chronological half of val (calibrator fitted on the first half), then refit the winner
    on all of val. Both in-sample and held-out Briers are recorded."""
    h = len(yva) // 2
    info = {"in_sample_val_brier": {}, "heldout_half_brier": {}}
    for meth in ("isotonic", "sigmoid"):
        full = _calibrator(model, meth, Xva, yva)
        info["in_sample_val_brier"][meth] = float(brier_score_loss(yva, full.predict_proba(Xva)[:, 1]))
        if yva[:h].min() != yva[:h].max():
            half = _calibrator(model, meth, Xva.iloc[:h], yva[:h])
            info["heldout_half_brier"][meth] = float(
                brier_score_loss(yva[h:], half.predict_proba(Xva.iloc[h:])[:, 1]))
    score = info["heldout_half_brier"] or info["in_sample_val_brier"]
    info["selection_basis"] = "heldout_half_brier" if info["heldout_half_brier"] else "in_sample_val_brier"
    info["method"] = min(score, key=score.get)
    return _calibrator(model, info["method"], Xva, yva), info


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"],
                                       stderr=subprocess.DEVNULL, text=True).strip()
    except Exception:
        return None


def _slice(metrics_fn, mask, y, p, a, thr):
    n, pos = int(mask.sum()), int(y[mask].sum())
    if pos == 0 or pos == n:
        return {"n": n, "n_pos": pos, "note": "slice has a single class; metrics undefined"}
    return metrics_fn(y[mask], p[mask], a[mask], thresholds=thr)


# ---------------------------------------------------------------- end-to-end baseline
def run_baseline(*, name: str, df: pd.DataFrame, features: list[str], spec: dict, seed: int,
                 time_col: str, label_col: str, amount_col: str, entity_col: str,
                 out_dir: Path, n_boot: int = 500, extra_meta: dict | None = None) -> dict:
    """`df` must already be sorted chronologically and contain `features`, `day_idx`, `entity_col`.
    Returns {"metrics": dict, "y_test", "p_test"} and writes model/calibrator/thresholds/meta."""
    lab = assign_split(df[time_col].to_numpy(), spec["val_start"], spec["test_start"])
    m = {s: lab == s for s in ("train", "val", "test")}
    frames = {s: df.loc[m[s], features].copy() for s in m}
    y = {s: df.loc[m[s], label_col].to_numpy().astype(np.int8) for s in m}
    amt = {s: df.loc[m[s], amount_col].to_numpy(dtype=np.float64) for s in m}
    cat_cols, levels = _encode(frames, features)

    model = fit_lgbm(frames["train"], y["train"], frames["val"], y["val"], seed)
    cal, cal_info = select_calibrator(model, frames["val"], y["val"])

    p_va = cal.predict_proba(frames["val"])[:, 1]
    val_metrics = compute_classification_metrics(y["val"], p_va, amt["val"])  # selects thresholds
    thr = val_metrics["thresholds"]

    # ---- TEST: touched once ----
    p_te = cal.predict_proba(frames["test"])[:, 1]
    test_metrics = compute_classification_metrics(y["test"], p_te, amt["test"], thresholds=thr)
    seen = set(pd.unique(df.loc[m["train"], entity_col]))
    new_mask = ~df.loc[m["test"], entity_col].isin(seen).to_numpy()
    test_metrics["new_entities_only"] = _slice(compute_classification_metrics, new_mask, y["test"],
                                               p_te, amt["test"], thr)
    test_metrics["new_entities_only"]["share_of_test_rows"] = float(new_mask.mean())
    blocks = df.loc[m["test"], "day_idx"].to_numpy()
    at90 = thr["thr_p90"]
    rec90 = lambda yy, pp: ((pp >= at90) & (yy == 1)).sum() / max(1, (yy == 1).sum())
    test_metrics["bootstrap_ci_95"] = {
        "unit": "time block = day_idx", "n_boot": n_boot,
        "pr_auc": block_bootstrap_ci(y["test"], p_te, blocks, average_precision_score, n_boot, seed),
        "brier": block_bootstrap_ci(y["test"], p_te, blocks, brier_score_loss, n_boot, seed),
        "recall_at_90_precision": block_bootstrap_ci(y["test"], p_te, blocks, rec90, n_boot, seed),
    }

    metrics = {"name": name, "dataset": spec["dataset"], "n_features": len(features),
               "best_iteration": int(model.best_iteration_ or model.n_estimators),
               "calibration": cal_info, "val": val_metrics, "test": test_metrics,
               "split": {k: spec[k] for k in ("val_start", "test_start", "row_counts", "fraud_counts")}}
    metrics.update(extra_meta or {})

    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(out_dir / "model.txt"))
    joblib.dump(cal, out_dir / "calibrator.joblib")
    (out_dir / "thresholds.json").write_text(json.dumps(thr, indent=2))
    (out_dir / "meta.json").write_text(json.dumps({
        "name": name, "features": features, "categorical": cat_cols, "category_levels": levels,
        "lgbm_params": lgbm_params(seed), "best_iteration": metrics["best_iteration"],
        "calibration": cal_info, "split_val_start": spec["val_start"], "split_test_start": spec["test_start"],
        "versions": {"lightgbm": lgb.__version__, "sklearn": sklearn.__version__, "pandas": pd.__version__},
        "git_commit": _git_commit()}, indent=2))
    return {"metrics": metrics, "y_test": y["test"], "p_test": p_te, "y_val": y["val"], "p_val": p_va}
