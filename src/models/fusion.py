"""M5-Part2: masked-graph fusion LightGBM (one model per dataset variant), per-mode calibration, SHAP by family.

Design (D-01 + M5 supplement)
  * ONE model per variant (ieee | paysim_with_bal | paysim_no_bal) trained on
        transaction_base (M1 columns) + behavioral (M2 features_behavior) + graph (M4 features_graph, minus
        g_account_lifetime) + `graph_available`.
  * Masked-graph training: on TRAIN only, 30% of the graph-covered rows get ALL graph columns = NaN and
    graph_available = 0 (in place; the 30/70 ratio is the contract). Val/test are scored twice:
    mode="full" (real graph) and mode="behavior_only" (graph columns masked).
  * Calibration on VAL only: method (isotonic vs sigmoid) is chosen on the held-out (later) half of val, then one
    calibrator per mode is refitted on all of val. Thresholds are selected on val, applied once to test.
  * SHAP: LightGBM's exact TreeSHAP (`predict(pred_contrib=True)`), in raw-margin (log-odds) units of the
    uncalibrated model, grouped by family.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, early_stopping
from sklearn.metrics import average_precision_score, brier_score_loss

from src.eval.metrics import block_bootstrap_ci, compute_classification_metrics
from src.graph.features import GRAPH_FEATURE_COLS
from src.models.behavior import ProbCalibrator, assign_split, build_cat_maps, make_X

ROOT = Path(__file__).resolve().parents[2]
MODEL_VERSION = "fusion_v1"
MODES = ("full", "behavior_only")
FAMILIES = ("transaction_base", "behavioral", "graph")
PATTERN_COL = "g_suspicious_pattern"
PATTERN_CATS = ["none", "hub", "shared_device_ring", "mule_chain"]   # FIXED at train and serve
GRAPH_AVAIL = "graph_available"
# g_account_lifetime is not part of GraphEvidence -> would create train/serve skew.
GRAPH_COLS = [c for c in GRAPH_FEATURE_COLS if c != "g_account_lifetime"]
PAYSIM_GRAPH_TYPES = ("TRANSFER", "CASH_OUT")      # M4 graph rows exist only for these types

# tag -> (dataset, with_balances, model dir, report name)
VARIANTS: dict[str, dict[str, Any]] = {
    "ieee": dict(dataset="ieee", with_bal=True, dir="fusion_ieee", report="m5_fusion_ieee", a1="ieee"),
    "paysim_with_bal": dict(dataset="paysim", with_bal=True, dir="fusion_paysim_with_bal",
                            report="m5_fusion_paysim_with_balances", a1="paysim_with_balances"),
    "paysim_no_bal": dict(dataset="paysim", with_bal=False, dir="fusion_paysim_no_bal",
                          report="m5_fusion_paysim_without_balances", a1="paysim_without_balances"),
}
KEY = {"ieee": "TransactionID", "paysim": "tx_id"}
PROC_DIR = {"ieee": "ieee_cis", "paysim": "paysim"}
SPLIT_FILE = {"ieee": "ieee_cis_split.json", "paysim": "paysim_split.json"}
PAYSIM_BAL = ["oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest", "err_orig", "err_dest"]
_PAYSIM_NO_BAL = ["type", "amount", "hour", "day_idx"]
_PAYSIM_WITH_BAL = _PAYSIM_NO_BAL + PAYSIM_BAL
# columns of features_behavior that are never model inputs (labels / time / ids / graph-owned)
BEHAVIOR_DROP = {"isFraud", "TransactionDT", "step", "entity_id", "snapshot_id", "is_singleton_entity",
                 "nameOrig", "nameDest", "isFlaggedFraud", "TransactionID", "tx_id", "label"}
# supervised model outputs stored in a feature table (behavior_prob, shap1_name, shap1_val, ... as written by M2's
# replay table) are IN-SAMPLE on train -> label leakage. Unsupervised scores (anomaly_score) are kept.
_MODEL_OUTPUT_RE = re.compile(r"(^|_)(prob|proba|pred|shap\d*)(_|$)", re.I)


def is_model_output_column(name: str) -> bool:
    return bool(_MODEL_OUTPUT_RE.search(name))


# ----------------------------------------------------------------------------------------------- utils
def _jsonable(o):
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    raise TypeError(type(o))


def dump_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=_jsonable), encoding="utf-8")


def _parquet_names(path: Path) -> list[str]:
    import pyarrow.parquet as pq
    return pq.read_schema(path).names


def _with_key_index(df: pd.DataFrame, key: str) -> pd.DataFrame:
    if key in df.columns:
        df = df.set_index(key)
    elif df.index.name != key:
        raise KeyError(f"feature table has no '{key}' column or index")
    if not df.index.is_unique:
        raise ValueError(f"duplicate {key} values in feature table")
    return df


# ------------------------------------------------------------------------------------- table loading
def load_base_frame(dataset: str, root: Path = ROOT, with_bal: bool = True) -> tuple[pd.DataFrame, list[str]]:
    """M1 baseline features + helper columns (_y,_time,_amount,_entity[,_type]) indexed by the dataset key.

    Returns (frame, base_cols). Column lists follow reports/metrics/m1_columns.json when present."""
    root = Path(root)
    m1_path = root / "reports" / "metrics" / "m1_columns.json"
    m1 = json.loads(m1_path.read_text()) if m1_path.exists() else {}
    if dataset == "ieee":
        df = pd.read_parquet(root / "data" / "interim" / "ieee_cis_merged.parquet")
        dt = df["TransactionDT"]
        df["hour"] = ((dt // 3600) % 24).astype("int16")
        df["day_idx"] = (dt // 86400).astype("int16")
        cols = m1.get("baseline_ieee_features") or [c for c in df.columns if c not in
                                                    {"TransactionID", "isFraud", "TransactionDT", "hour", "day_idx"}] + ["hour", "day_idx"]
        em = root / "data" / "processed" / "ieee_cis" / "entity_map.parquet"
        if em.exists():
            ent = pd.read_parquet(em, columns=["TransactionID", "entity_id"]).set_index("TransactionID")["entity_id"]
            df["_entity"] = df["TransactionID"].map(ent)
        else:
            df["_entity"] = np.nan
        df["_y"], df["_time"], df["_amount"] = df["isFraud"].astype("int8"), dt, df["TransactionAmt"].astype(float)
        df = df.set_index("TransactionID")
    else:
        path = root / "data" / "interim" / "paysim" / "paysim.parquet"
        names = _parquet_names(path)
        use = ["step", "type", "amount", "nameOrig", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest",
               "newbalanceDest", "isFraud"] + (["tx_id"] if "tx_id" in names else [])
        df = pd.read_parquet(path, columns=use)
        if "tx_id" not in df.columns:           # M4/M2 convention: tx_id = original row index
            df["tx_id"] = np.arange(len(df), dtype="int64")
        df["err_orig"] = df["oldbalanceOrg"] - df["amount"] - df["newbalanceOrig"]
        df["err_dest"] = df["oldbalanceDest"] + df["amount"] - df["newbalanceDest"]
        df["hour"] = (df["step"] % 24).astype("int16")
        df["day_idx"] = (df["step"] // 24).astype("int16")
        pf = m1.get("paysim_features", {})
        cols = pf.get("with_bal" if with_bal else "no_bal") or (_PAYSIM_WITH_BAL if with_bal else _PAYSIM_NO_BAL)
        df["_y"], df["_time"], df["_amount"] = df["isFraud"].astype("int8"), df["step"], df["amount"].astype(float)
        df["_entity"], df["_type"] = df["nameOrig"], df["type"]
        df = df.set_index("tx_id")
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise KeyError(f"base columns missing from {dataset} table: {missing[:5]}")
    keep = list(cols) + [c for c in ("_y", "_time", "_amount", "_entity", "_type") if c in df.columns]
    df = df[keep]
    if not df.index.is_unique:
        raise ValueError("duplicate transaction keys in base table")
    return df, list(cols)


def load_behavior_table(dataset: str, root: Path, base_cols: list[str]) -> tuple[pd.DataFrame | None, list[str], list[str]]:
    """features_behavior.parquet -> (table indexed by key, behavior model columns, excluded columns)."""
    path = Path(root) / "data" / "processed" / PROC_DIR[dataset] / "features_behavior.parquet"
    if not path.exists():
        return None, [], []
    tab = _with_key_index(pd.read_parquet(path), KEY[dataset])
    excluded, keep = [], []
    for c in tab.columns:
        if c in BEHAVIOR_DROP or c in base_cols or is_model_output_column(c):
            excluded.append(c)
        else:
            keep.append(c)
    return tab[keep], keep, excluded


def load_graph_table(dataset: str, root: Path) -> pd.DataFrame | None:
    path = Path(root) / "data" / "processed" / PROC_DIR[dataset] / "features_graph.parquet"
    if not path.exists():
        return None
    tab = _with_key_index(pd.read_parquet(path), KEY[dataset])
    return tab.reindex(columns=GRAPH_COLS)


def assemble(dataset: str, root: Path = ROOT, with_bal: bool = True) -> tuple[pd.DataFrame, dict]:
    """Join base + behavior + graph on the transaction key. Rows absent from features_graph get NaN graph columns
    and graph_available = 0 (graph unavailable) -- distinct from M4's neutral new-entity values."""
    base, base_cols = load_base_frame(dataset, root, with_bal)
    beh, beh_cols, beh_excluded = load_behavior_table(dataset, root, base_cols)
    gra = load_graph_table(dataset, root)
    info: dict[str, Any] = {"base_cols": base_cols, "behavior_cols": beh_cols, "behavior_excluded": beh_excluded,
                            "graph_cols": GRAPH_COLS, "n_rows": int(len(base)),
                            "behavior_table_missing": beh is None, "graph_table_missing": gra is None}
    df = base
    if beh is not None:
        cov = float(df.index.isin(beh.index).mean())
        info["behavior_coverage"] = cov
        if cov < 0.5:
            raise ValueError(f"features_behavior covers only {cov:.1%} of base keys -> key mismatch (tx_id convention?)")
        df = df.join(beh, how="left")
    if gra is not None:
        present = df.index.isin(gra.index)
        info["graph_coverage"] = float(present.mean())
        if present.sum() == 0:
            raise ValueError("features_graph shares no keys with the base table -> key mismatch")
        df = df.join(gra, how="left")
        df[GRAPH_AVAIL] = present.astype("int8")
    else:
        for c in GRAPH_COLS:
            df[c] = np.nan
        df[GRAPH_AVAIL] = np.int8(0)
        info["graph_coverage"] = 0.0
    return df, info


def assemble_store_frame(dataset: str, root: Path = ROOT) -> pd.DataFrame:
    """Serving-side frame: base (superset incl. PaySim balances) + behavioral columns, indexed by key.
    Same loaders as training -> train/serve parity. Graph columns are supplied by GraphEvidence at call time."""
    base, base_cols = load_base_frame(dataset, root, with_bal=True)
    beh, _, _ = load_behavior_table(dataset, root, base_cols)
    return base if beh is None else base.join(beh, how="left")


# ---------------------------------------------------------------------------------------- masking
def mask_graph(X: pd.DataFrame) -> pd.DataFrame:
    """Copy of X with ALL graph columns = NaN and graph_available = 0 (the "graph unavailable" state)."""
    X = X.copy()
    n = len(X)
    for c in GRAPH_COLS:
        if c == PATTERN_COL:
            X[c] = pd.Categorical([None] * n, categories=PATTERN_CATS)
        else:
            X[c] = np.full(n, np.nan)
    X[GRAPH_AVAIL] = np.zeros(n, dtype="int8")
    return X


def masked_training_set(Xtr: pd.DataFrame, ytr: np.ndarray, avail_tr: np.ndarray, frac: float, seed: int):
    """Mask `frac` of the graph-covered TRAIN rows (random, seeded). Returns (X_aug, y_aug, n_masked)."""
    rng = np.random.default_rng(seed)
    cand = np.flatnonzero(avail_tr == 1)
    k = int(round(frac * len(cand)))
    sel = rng.choice(cand, size=k, replace=False) if k else np.array([], dtype=int)
    keep = np.ones(len(Xtr), bool)
    keep[sel] = False
    X_aug = pd.concat([Xtr.iloc[np.flatnonzero(keep)], mask_graph(Xtr.iloc[sel])]) if k else Xtr
    y_aug = np.r_[ytr[keep], ytr[sel]]
    return X_aug, y_aug, k


# ---------------------------------------------------------------------------------- bundle / explain
def family_map(base_cols, behavior_cols) -> dict[str, str]:
    fam = {c: "transaction_base" for c in base_cols}
    fam.update({c: "behavioral" for c in behavior_cols})
    fam.update({c: "graph" for c in [*GRAPH_COLS, GRAPH_AVAIL]})
    return fam


@dataclass
class FusionBundle:
    booster: lgb.Booster
    cols: list[str]
    cat_maps: dict[str, list[str]]
    calibrators: dict[str, ProbCalibrator]     # keys: "full", "behavior_only"
    meta: dict = field(default_factory=dict)

    @property
    def families(self) -> dict[str, str]:
        return self.meta["families"]

    @property
    def model_version(self) -> str:
        return self.meta.get("model_version", MODEL_VERSION)

    def build_X(self, df: pd.DataFrame) -> pd.DataFrame:
        return make_X(df, self.cols, self.cat_maps)

    def raw(self, X: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.booster.predict(X), dtype=float)

    def calibrated(self, X: pd.DataFrame, mode: str) -> np.ndarray:
        return np.clip(self.calibrators[mode].predict(self.raw(X)), 0.0, 1.0)

    def contribs(self, X: pd.DataFrame) -> np.ndarray:
        """(n, F) exact TreeSHAP contributions in raw log-odds units (bias column dropped)."""
        return np.asarray(self.booster.predict(X, pred_contrib=True))[:, :-1]


def family_sums(contrib: np.ndarray, cols: list[str], fam: dict[str, str]) -> dict[str, np.ndarray]:
    out = {}
    for f in FAMILIES:
        idx = [i for i, c in enumerate(cols) if fam.get(c) == f]
        out[f] = contrib[:, idx].sum(axis=1) if idx else np.zeros(len(contrib))
    return out


def top_k(contrib_row: np.ndarray, cols: list[str], k: int = 5) -> list[tuple[str, float]]:
    order = np.argsort(-np.abs(contrib_row), kind="stable")[:k]
    return [(cols[i], float(contrib_row[i])) for i in order]


def save_bundle(bundle: FusionBundle, out: Path) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    bundle.booster.save_model(str(out / "model.txt"))
    joblib.dump(bundle.calibrators, out / "calibrator.joblib")
    dump_json({"columns": bundle.cols, "categories": bundle.cat_maps, "families": bundle.meta.get("families", {}),
               "calibration": bundle.meta.get("calibration"), "model_version": bundle.model_version},
              out / "feature_cols.json")
    dump_json(bundle.meta, out / "meta.json")


def load_bundle(path: Path) -> FusionBundle:
    path = Path(path)
    fc = json.loads((path / "feature_cols.json").read_text())
    meta = json.loads((path / "meta.json").read_text())
    meta.setdefault("families", fc["families"])
    return FusionBundle(booster=lgb.Booster(model_file=str(path / "model.txt")), cols=fc["columns"],
                        cat_maps=fc["categories"], calibrators=joblib.load(path / "calibrator.joblib"), meta=meta)


# --------------------------------------------------------------------------------------- calibration
def fit_calibrators(raw_va: dict[str, np.ndarray], y_va: np.ndarray, order: np.ndarray, seed: int = 42):
    """Choose isotonic vs sigmoid on the held-out (later) half of val (pooled over both modes), then refit one
    calibrator per mode on all of val. `order` = indices of val rows sorted by time."""
    half = len(order) // 2
    a, b = order[:half], order[half:]
    held = {}
    if y_va[a].sum() > 0 and y_va[b].sum() > 0:
        for meth in ("isotonic", "sigmoid"):
            held[meth] = float(np.mean([brier_score_loss(y_va[b], ProbCalibrator(meth).fit(raw_va[m][a], y_va[a]).predict(raw_va[m][b]))
                                        for m in MODES]))
        method = min(held, key=held.get)
    else:
        method = "sigmoid"
    cals = {m: ProbCalibrator(method).fit(raw_va[m], y_va) for m in MODES}
    in_sample = {m: float(brier_score_loss(y_va, cals[m].predict(raw_va[m]))) for m in MODES}
    return method, cals, {"heldout_half_brier": held, "val_brier_in_sample": in_sample}


# ---------------------------------------------------------------------------------------- training
@dataclass
class VariantResult:
    tag: str
    dataset: str
    report: dict
    test: dict          # mode -> {"y","p","amount","block"}
    bundle: FusionBundle


def _a1_reference(root: Path, a1_key: str) -> dict | None:
    p = Path(root) / "reports" / "ablations" / "a1_graph_lift.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text()).get(a1_key)
    return d


def train_variant(tag: str, root: Path = ROOT, seed: int = 42, mask_frac: float = 0.30, n_boot: int = 500,
                  n_estimators: int = 1200, learning_rate: float = 0.04, shap_sample: int = 5000,
                  save: bool = True) -> VariantResult:
    spec = VARIANTS[tag]
    dataset, with_bal = spec["dataset"], spec["with_bal"]
    root = Path(root)
    df, info = assemble(dataset, root, with_bal)
    split_json = json.loads((root / "data" / "splits" / SPLIT_FILE[dataset]).read_text())
    split = assign_split(df["_time"].to_numpy(), split_json)
    tr, va, te = split == "train", split == "val", split == "test"
    y, amt, t = df["_y"].to_numpy(), df["_amount"].to_numpy(), df["_time"].to_numpy()
    blocks = (t // 86400) if dataset == "ieee" else (t // 24)
    cols = [*info["base_cols"], *info["behavior_cols"], *GRAPH_COLS, GRAPH_AVAIL]
    cat_maps = build_cat_maps(df[tr], [*info["base_cols"], *info["behavior_cols"]])
    cat_maps[PATTERN_COL] = list(PATTERN_CATS)
    X = make_X(df, cols, cat_maps)
    avail = df[GRAPH_AVAIL].to_numpy()

    # ---- masked-graph training (TRAIN ONLY)
    Xtr_aug, ytr_aug, n_masked = masked_training_set(X[tr], y[tr], avail[tr], mask_frac, seed)
    Xva = {"full": X[va], "behavior_only": mask_graph(X[va])}
    Xes = pd.concat([Xva["full"], Xva["behavior_only"]])
    yes = np.r_[y[va], y[va]]
    model = LGBMClassifier(n_estimators=n_estimators, learning_rate=learning_rate, num_leaves=63,
                           class_weight="balanced", random_state=seed, n_jobs=-1, verbose=-1, metric="None")
    model.fit(Xtr_aug, ytr_aug, eval_set=[(Xes, yes)], eval_metric="average_precision",
              callbacks=[early_stopping(50, verbose=False)])
    booster = model.booster_

    # ---- calibration + thresholds (VAL ONLY)
    raw_va = {m: np.asarray(booster.predict(Xva[m])) for m in MODES}
    va_order = np.argsort(t[va], kind="stable")
    method, cals, cal_info = fit_calibrators(raw_va, y[va], va_order, seed)
    p_va = {m: np.clip(cals[m].predict(raw_va[m]), 0, 1) for m in MODES}
    val_metrics = {m: compute_classification_metrics(y[va], p_va[m], amt[va]) for m in MODES}   # selects thresholds
    thr = {m: val_metrics[m]["thresholds"] for m in MODES}

    # ---- single evaluation on TEST
    Xte = {"full": X[te], "behavior_only": mask_graph(X[te])}
    p_te = {m: np.clip(cals[m].predict(np.asarray(booster.predict(Xte[m]))), 0, 1) for m in MODES}
    test_metrics, ci, new_metrics = {}, {}, {}
    ent = df["_entity"]
    new_mask = None
    if ent.notna().any():
        codes = pd.factorize(ent)[0]
        new_all = te & ~np.isin(codes, codes[tr])
        new_mask = new_all[te]
    for m in MODES:
        yt, at = y[te], amt[te]
        test_metrics[m] = compute_classification_metrics(yt, p_te[m], at, thr[m])
        ci[m] = list(block_bootstrap_ci(yt, p_te[m], blocks[te], lambda a, b: float(average_precision_score(a, b)),
                                        n_boot=n_boot, seed=seed)) if yt.sum() > 0 else None
        new_metrics[m] = (compute_classification_metrics(yt[new_mask], p_te[m][new_mask], at[new_mask], thr[m])
                          if new_mask is not None and new_mask.sum() > 50 and yt[new_mask].sum() > 0 else None)

    # ---- SHAP by family on a seeded test sample
    shap = _shap_report(FusionBundle(booster, cols, cat_maps, cals,
                                     {"families": family_map(info["base_cols"], info["behavior_cols"])}),
                        Xte, shap_sample, seed)

    # ---- reference lift vs A1 (different feature set / no masking: reference only)
    a1 = _a1_reference(root, spec["a1"])
    lift = None
    if a1:
        pick = lambda r, k: (r or {}).get("test", {}).get(k)
        lift = {}
        for m, ref in (("full", "d_plus_behavioral_plus_graph"), ("behavior_only", "b_plus_behavioral")):
            lift[m] = {"vs": f"a1.{ref}", **{f"delta_{k}": (None if pick(a1.get(ref), k) is None or test_metrics[m].get(k) is None
                                                          else test_metrics[m][k] - pick(a1[ref], k))
                                             for k in ("pr_auc", "recall_at_90_precision", "brier")}}

    fam = family_map(info["base_cols"], info["behavior_cols"])
    meta = {
        "model_version": MODEL_VERSION, "tag": tag, "dataset": dataset, "use_balances": bool(with_bal),
        "families": fam, "calibration": method, **cal_info, "best_iteration": int(model.best_iteration_ or 0),
        "n_features": len(cols), "family_counts": {f: sum(1 for c in cols if fam[c] == f) for f in FAMILIES},
        "mask_frac": mask_frac, "n_train_rows": int(tr.sum()), "n_train_masked": int(n_masked),
        "n_train_aug_rows": int(len(ytr_aug)), "seed": seed, "graph_account_lifetime_excluded": True,
        "behavior_excluded_columns": info["behavior_excluded"], "behavior_table_missing": info["behavior_table_missing"],
        "graph_table_missing": info["graph_table_missing"], "behavior_coverage": info.get("behavior_coverage"),
        "graph_coverage": info["graph_coverage"],
        "lgbm_params": {"n_estimators": n_estimators, "learning_rate": learning_rate, "num_leaves": 63,
                        "class_weight": "balanced", "early_stopping_rounds": 50, "eval": "average_precision on val full+masked"},
        "split": {k: split_json.get(k) for k in ("val_start", "test_start", "row_counts")},
    }
    bundle = FusionBundle(booster, cols, cat_maps, cals, meta)
    if save:
        save_bundle(bundle, root / "models" / spec["dir"])

    report = {
        "tag": tag, "dataset": dataset, "use_balances": bool(with_bal), "model_version": MODEL_VERSION,
        "meta": {k: v for k, v in meta.items() if k not in ("families",)},
        "graph_available_share": {s: float(avail[m].mean()) for s, m in (("train", tr), ("val", va), ("test", te))},
        "val": val_metrics, "test": test_metrics, "test_bootstrap_ci95_pr_auc": ci,
        "test_new_entities_only": new_metrics, "lift_vs_a1_reference": lift, "shap": shap,
        "notes": ["Thresholds and calibrators fitted on val only; test evaluated once per mode.",
                  "A1 deltas are reference only (A1 used g_account_lifetime and no masking)."]
                 + (["PaySim is synthetic; with_balances is label-leaking (balance identities)."] if dataset == "paysim" else [])
                 + (["features_graph.parquet MISSING: graph columns all NaN (graph_available=0 everywhere)."] if info["graph_table_missing"] else [])
                 + (["features_behavior.parquet MISSING: behavioral family empty."] if info["behavior_table_missing"] else []),
    }
    test_arrays = {m: {"y": y[te], "p": p_te[m], "amount": amt[te], "block": blocks[te]} for m in MODES}
    return VariantResult(tag, dataset, report, test_arrays, bundle)


def _shap_report(bundle: FusionBundle, Xte: dict, n: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    size = len(Xte["full"])
    idx = np.sort(rng.choice(size, size=min(n, size), replace=False))
    out = {"sample_rows": int(len(idx)), "units": "raw log-odds (uncalibrated LightGBM margin), exact TreeSHAP"}
    for m in MODES:
        c = bundle.contribs(Xte[m].iloc[idx])
        fs = family_sums(c, bundle.cols, bundle.families)
        mean_abs = np.abs(c).mean(axis=0)
        order = np.argsort(-mean_abs)[:10]
        out[m] = {"mean_signed_by_family": {f: float(fs[f].mean()) for f in FAMILIES},
                  "mean_abs_by_family": {f: float(np.abs(fs[f]).mean()) for f in FAMILIES},
                  "top10_features_mean_abs": [(bundle.cols[i], float(mean_abs[i])) for i in order]}
    return out
