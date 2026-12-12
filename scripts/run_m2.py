from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.features.behavioral import BALANCE_FEATURES, BEH_IEEE, BEH_PAYSIM, compute_behavioral_features
from src.models.behavior import assign_split, base_columns, fit_iforest, shap_png, top_shap, train_variant

REP = ROOT / "reports" / "metrics"; REP.mkdir(parents=True, exist_ok=True)
J = lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o)


def dump(obj, name):
    (REP / name).write_text(json.dumps(obj, indent=2, default=J), encoding="utf-8")


def write_features(feats, idcol, ids, split, prob, anom, nm, vl, path):
    out = feats.copy(); out.insert(0, idcol, ids); out["split"] = split
    out["behavior_prob"], out["anomaly_score"] = prob, anom
    for i in range(3):
        out[f"shap{i+1}_name"], out[f"shap{i+1}_val"] = nm[:, i], vl[:, i]
    path.parent.mkdir(parents=True, exist_ok=True); out.to_parquet(path, index=False)


def explain(res, cols, split, shap_png_path, max_rows=None):
    ev = np.where(split != "train")[0]
    if max_rows and len(ev) > max_rows:
        ev = np.sort(np.random.default_rng(0).choice(ev, max_rows, replace=False))
    nm = np.full((len(split), 3), None, dtype=object); vl = np.full((len(split), 3), np.nan, dtype=np.float32)
    nm[ev], vl[ev] = top_shap(res["model"], res["X"].iloc[ev], cols)
    te = np.where(split == "test")[0]
    shap_png(res["model"], res["X"].iloc[np.random.default_rng(0).choice(te, min(3000, len(te)), replace=False)], shap_png_path)
    return nm, vl


def run_ieee():
    df = pd.read_parquet(ROOT / "data/interim/ieee_cis_merged.parquet")
    em = pd.read_parquet(ROOT / "data/processed/ieee_cis/entity_map.parquet", columns=["TransactionID", "entity_id"])
    df = df.merge(em, on="TransactionID", how="left").reset_index(drop=True)
    df["hour"], df["day_idx"] = (df["TransactionDT"] // 3600) % 24, df["TransactionDT"] // 86400
    split = assign_split(df["TransactionDT"].to_numpy(), json.loads((ROOT / "data/splits/ieee_cis_split.json").read_text()))
    base = base_columns(df, "ieee")
    feats = compute_behavioral_features(df, "ieee")
    df = pd.concat([df, feats], axis=1)
    cols = base + BEH_IEEE
    y, a, ent = df["isFraud"].to_numpy().astype(int), df["TransactionAmt"].to_numpy(float), df["entity_id"].to_numpy()
    res = train_variant(df, cols, y, split, a, ent, "ieee", REP / "m1_baseline_ieee.json")
    dump(res["report"], "m2_behavior_ieee.json")
    anom = fit_iforest(df[["TransactionAmt", "hour"] + BEH_IEEE], split, "ieee")
    nm, vl = explain(res, cols, split, ROOT / "reports/figures/m2_shap_ieee.png")
    write_features(feats, "TransactionID", df["TransactionID"].to_numpy(), split, res["prob"], anom, nm, vl,
                   ROOT / "data/processed/ieee_cis/features_behavior.parquet")
    print("IEEE test:", {k: res["report"]["test"].get(k) for k in ("pr_auc", "brier")}, res["report"]["lift_vs_m1"])


def run_paysim():
    df = pd.read_parquet(ROOT / "data/interim/paysim/paysim.parquet")
    if "tx_id" not in df.columns:
        df["tx_id"] = np.arange(len(df))                     # identique Ã  export_graph_data.py
    df["hour"] = df["step"] % 24
    split = assign_split(df["step"].to_numpy(), json.loads((ROOT / "data/splits/paysim_split.json").read_text()))
    feats = compute_behavioral_features(df, "paysim")
    base_all, base_nb = base_columns(df, "paysim", True), base_columns(df, "paysim", False)
    df = pd.concat([df, feats], axis=1)
    y, a, ent = df["isFraud"].to_numpy().astype(int), df["amount"].to_numpy(float), df["nameOrig"].to_numpy()
    variants = {"paysim_with_bal": (base_all + BEH_PAYSIM + BALANCE_FEATURES, "m1_baseline_paysim_with_balances.json", "m2_behavior_paysim_with_balances.json"),
                "paysim_no_bal": (base_nb + BEH_PAYSIM, "m1_baseline_paysim_without_balances.json", "m2_behavior_paysim_without_balances.json")}
    results = {}
    for tag, (cols, m1, out) in variants.items():
        results[tag] = train_variant(df, cols, y, split, a, ent, tag, REP / m1)
        results[tag]["report"]["note"] = "PaySim est SYNTHÃ‰TIQUE ; with_bal = fuite via les soldes."
        dump(results[tag]["report"], out)
        print(tag, {k: results[tag]["report"]["test"].get(k) for k in ("pr_auc", "brier")}, results[tag]["report"]["lift_vs_m1"])
        if tag == "paysim_no_bal":
            cols_nb = cols
        if tag == "paysim_with_bal":
            del results[tag]["X"]
    anom = fit_iforest(df[["amount", "hour"] + BEH_PAYSIM], split, "paysim")
    nm, vl = explain(results["paysim_no_bal"], cols_nb, split, ROOT / "reports/figures/m2_shap_paysim.png", max_rows=200000)
    # l'outil behavior_analyst utilise le modÃ¨le SANS soldes (pas de fuite en production)
    write_features(feats[BEH_PAYSIM], "tx_id", df["tx_id"].to_numpy(), split, results["paysim_no_bal"]["prob"], anom, nm, vl,
                   ROOT / "data/processed/paysim/features_behavior.parquet")


if __name__ == "__main__":
    run_ieee()
    run_paysim()

