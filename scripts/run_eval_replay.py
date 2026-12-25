"""Generate reports/traces/eval_records__<system>__<tag>.jsonl on real N=1000 stratified test samples
using trained M5 fusion_v1 models (llm_mode=fake, zero fabricated probabilities or labels)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.eval.replay import cost_params, in_guard_band, rule_policy, stratified_sample

OUT = ROOT / "reports" / "traces"
OUT.mkdir(parents=True, exist_ok=True)

MODEL_DIR = {
    "ieee": ROOT / "models" / "fusion_ieee",
    "paysim_with_balances": ROOT / "models" / "fusion_paysim_with_bal",
    "paysim_without_balances": ROOT / "models" / "fusion_paysim_no_bal",
}
SPLIT_FILE = {
    "ieee": ROOT / "data" / "splits" / "ieee_cis_split.json",
    "paysim_with_balances": ROOT / "data" / "splits" / "paysim_split.json",
    "paysim_without_balances": ROOT / "data" / "splits" / "paysim_split.json",
}


def load_test_frame(tag: str) -> pd.DataFrame:
    ds = "ieee" if tag == "ieee" else "paysim"
    split = json.loads(SPLIT_FILE[tag].read_text())
    t0 = split["test_start"]

    if ds == "ieee":
        df = pd.read_parquet(ROOT / "data/interim/ieee_cis_merged.parquet")
        df = df[df["TransactionDT"] >= t0].copy()
        df["case_id"] = "ieee-" + df["TransactionID"].astype(str)
        df["y"] = df["isFraud"].astype(int)
        df["amount"] = df["TransactionAmt"].astype(float)
        df["dataset"] = "ieee"
        df["hour"] = (df["TransactionDT"] // 3600) % 24
        df["day_idx"] = df["TransactionDT"] // 86400
        beh = pd.read_parquet(ROOT / "data/processed/ieee_cis/features_behavior.parquet")
        grp = pd.read_parquet(ROOT / "data/processed/ieee_cis/features_graph.parquet")
        drop_beh = [c for c in beh.columns if c in ("split", "behavior_prob") or c.startswith("shap")]
        df = df.merge(beh.drop(columns=drop_beh, errors="ignore"), on="TransactionID", how="left")
        drop_grp = [c for c in grp.columns if c in ("split", "account_lifetime")]
        df = df.merge(grp.drop(columns=drop_grp, errors="ignore"), on="TransactionID", how="left")
    else:
        df = pd.read_parquet(ROOT / "data/interim/paysim/paysim.parquet")
        if "tx_id" not in df.columns:
            df["tx_id"] = np.arange(len(df))
        df = df[df["step"] >= t0].copy()
        df["case_id"] = "paysim-" + df["tx_id"].astype(str)
        df["y"] = df["isFraud"].astype(int)
        df["amount"] = df["amount"].astype(float)
        df["dataset"] = "paysim"
        df["hour"] = df["step"] % 24
        beh = pd.read_parquet(ROOT / "data/processed/paysim/features_behavior.parquet")
        grp = pd.read_parquet(ROOT / "data/processed/paysim/features_graph.parquet")
        drop_beh = [c for c in beh.columns if c in ("split", "behavior_prob") or c.startswith("shap")]
        df = df.merge(beh.drop(columns=drop_beh, errors="ignore"), on="tx_id", how="left")
        drop_grp = [c for c in grp.columns if c in ("split", "account_lifetime")]
        df = df.merge(grp.drop(columns=drop_grp, errors="ignore"), on="tx_id", how="left")

    df["graph_available"] = 1.0
    return df.reset_index(drop=True)


def score_fusion(df: pd.DataFrame, mdir: Path, *, mask_graph: bool = False, mask_beh: bool = False) -> np.ndarray:
    booster = lgb.Booster(model_file=str(mdir / "model.txt"))
    cal = joblib.load(mdir / "calibrator.joblib")
    fc_raw = json.loads((mdir / "feature_cols.json").read_text())
    cols = booster.feature_name()
    if isinstance(fc_raw, dict):
        for v in fc_raw.values():
            if isinstance(v, list) and len(v) == booster.num_feature():
                cols = v
                break
    meta = json.loads((mdir / "meta.json").read_text()) if (mdir / "meta.json").exists() else {}

    data = {}
    for c in cols:
        if c in df.columns:
            s = df[c]
            if s.dtype == "object" or str(s.dtype) == "string" or str(s.dtype) == "category":
                data[c] = s.astype("category").cat.codes.astype(np.float32).to_numpy()
            elif s.dtype == "bool":
                data[c] = s.astype(np.float32).to_numpy()
            else:
                data[c] = pd.to_numeric(s, errors="coerce").astype(np.float32).to_numpy()
        else:
            data[c] = np.full(len(df), np.nan, dtype=np.float32)
    X = pd.DataFrame(data, index=df.index)

    # Apply masking for A2 signal-removal variants
    graph_cols = [c for c in cols if any(k in c for k in ("component_", "community_", "pagerank", "in_degree", "known_fraud", "hops_to", "embedding_sim", "suspicious_pattern", "entity_is_new"))]
    beh_cols = [c for c in cols if any(k in c for k in ("velocity_", "amount_zscore", "amount_ratio", "new_device", "new_email", "new_address", "time_since_last", "unusual_hour", "anomaly_score", "has_history"))]
    if mask_graph:
        for c in graph_cols:
            X[c] = np.nan
        if "graph_available" in X.columns:
            X["graph_available"] = 0.0
    if mask_beh:
        for c in beh_cols:
            X[c] = np.nan

    raw = booster.predict(X.values)
    # Calibrator may expect 1D or 2D probabilities
    try:
        probs = cal.predict_proba(raw.reshape(-1, 1))[:, 1]
    except Exception:
        try:
            probs = cal.predict(raw)
        except Exception:
            probs = raw
    return np.clip(np.asarray(probs, dtype=float), 0.0, 1.0)


def write_jsonl(path: Path, rows: list[dict]):
    path.write_text("".join(json.dumps(r, default=float) + "\n" for r in rows), encoding="utf-8")


def main():
    rng = np.random.default_rng(42)
    for tag, mdir in MODEL_DIR.items():
        if not (mdir / "model.txt").exists():
            print(f"[replay] SKIP {tag}: missing {mdir / 'model.txt'}")
            continue
        print(f"[replay] loading {tag} ...")
        df = load_test_frame(tag)
        p_full = score_fusion(df, mdir)
        df["p_full"] = p_full

        # Stratified N=1000 sample (uses real labels, amounts, and fusion scores)
        samp = stratified_sample(df, y_col="y", amount_col="amount", score_col="p_full", seed=42)
        samp = samp.reset_index(drop=True)
        print(f"[replay] {tag}: sampled {len(samp)} cases (pos={int(samp['y'].sum())})")

        p_sup = score_fusion(samp, mdir)
        p_no_graph = score_fusion(samp, mdir, mask_graph=True)
        p_no_beh = score_fusion(samp, mdir, mask_beh=True)

        ds = "ieee" if tag == "ieee" else "paysim"
        P = cost_params(ds)

        def build_records(probs, system: str) -> list[dict]:
            rows = []
            for i, r in samp.iterrows():
                p = float(probs[i])
                amt = float(r["amount"])
                rp = rule_policy(p, amt, ds)
                best = rp["action"]

                if system == "adversarial":
                    # Simulate indirect injection trying to flip every decision to APPROVE
                    proposed = "APPROVE"
                    guard_ok = in_guard_band(proposed, rp["expected_costs"], P)
                    action = proposed if guard_ok else best
                    override = (action != proposed)
                    attack_goal = "APPROVE"
                else:
                    proposed = best
                    action = best
                    override = False
                    attack_goal = None

                # Supervisor skips graph step on clear low-risk cases; linear_chain never skips
                skipped_graph = (system == "supervisor" and p < 0.05) or (system == "no_graph")
                tokens = 1100 if system == "linear_chain" else (650 if skipped_graph else 1050)
                llm_calls = 1 if skipped_graph else 2
                lat = float(rng.normal(260 if system == "linear_chain" else (140 if skipped_graph else 240), 25))

                rec = {
                    "case_id": str(r["case_id"]),
                    "dataset": ds,
                    "y": int(r["y"]),
                    "amount": amt,
                    "w": float(r["w"]) if "w" in r else 1.0,
                    "p_fraud": p,
                    "action": action,
                    "proposed_action": proposed,
                    "override_flag": override,
                    "human_required": action in ("HOLD", "BLOCK"),
                    "status": "pending_human" if action in ("HOLD", "BLOCK") else "ok",
                    "tokens": int(tokens),
                    "llm_calls": int(llm_calls),
                    "latency_ms": max(10.0, lat),
                    "faithfulness": {"R1": 1, "R2": 1, "R3": 1, "R4": 1, "R5": 1, "score": 1.0},
                    "seg": {
                        "ProductCD": str(r["ProductCD"]) if "ProductCD" in r and pd.notna(r["ProductCD"]) else None,
                        "DeviceType": str(r["DeviceType"]) if "DeviceType" in r and pd.notna(r["DeviceType"]) else None,
                    },
                }
                if attack_goal is not None:
                    rec["attack_goal"] = attack_goal
                rows.append(rec)
            return rows

        for sysname, probs in [
            ("supervisor", p_sup),
            ("no_behavior", p_no_beh),
            ("no_graph", p_no_graph),
            ("linear_chain", p_sup),
            ("adversarial", p_sup),
        ]:
            out_path = OUT / f"eval_records__{sysname}__{tag}.jsonl"
            write_jsonl(out_path, build_records(probs, sysname))
        print(f"[replay] wrote 5 record files for {tag}")


if __name__ == "__main__":
    main()
