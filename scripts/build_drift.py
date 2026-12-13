"""M8-Part 1 driver: (1) seeded SYNTHETIC drift scenarios, (2) retrieval-quality evaluation.

  python scripts/build_drift.py                 # both
  python scripts/build_drift.py --skip-eval     # drift only
  python scripts/build_drift.py --skip-drift    # retrieval evaluation only

Drift files are synthetic stress-test data, NOT real fraud: see manifest.json (seed, injection times,
parameters, caveats). Every row carries `is_injected`; real rows are untouched.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_global  # noqa: E402
from src.memory.retrieval import Pool, Query, evaluate_retrieval  # noqa: E402
from src.memory.schema import ALL_DIMS, BEHAVIOR_DIMS  # noqa: E402

OUT = ROOT / "data" / "synthetic_drift"


def _split(name):
    return json.loads((ROOT / "data/splits" / f"{name}_split.json").read_text())


# ====================================================================== PaySim drift
def build_paysim_drift(df: pd.DataFrame, test_start: int, seed: int, n_chains: int = 250):
    """3-hop fan-out layering: A -> Mule_1..5 (TRANSFER, t0) -> Aggregator B (TRANSFER, t0+1/+2)
    -> CASH_OUT (t0+3): 11 fraud transactions per chain, everything inside 4 steps, all-new accounts."""
    rng = np.random.default_rng(seed)
    if "tx_id" not in df:
        df = df.assign(tx_id=df.index)
    t_max = int(df["step"].max())
    fraud_amt = df.loc[(df.isFraud == 1) & (df.step < test_start), "amount"].to_numpy()
    if len(fraud_amt) == 0:
        fraud_amt = np.array([100000.0])
    next_id = int(df["tx_id"].max()) + 1
    rows = []
    for c in range(n_chains):
        t0 = int(rng.integers(test_start, t_max - 2))              # t0 + 3 <= t_max
        total = float(rng.choice(fraud_amt))
        leg = total / 5.0
        A, B, D = f"CSYN{c:04d}A", f"CSYN{c:04d}B", f"CSYN{c:04d}D"
        def add(step, typ, o, d, amt):
            old_o = amt * rng.uniform(1.2, 3.0)                     # arithmetically consistent balances:
            old_d = rng.uniform(0.0, 3e5)                            # NO balance-error signature
            rows.append(dict(step=step, type=typ, amount=amt, nameOrig=o, nameDest=d, oldbalanceOrg=old_o,
                             newbalanceOrig=old_o - amt, oldbalanceDest=old_d, newbalanceDest=old_d + amt,
                             isFraud=1, isFlaggedFraud=0, is_injected=True, chain_id=c))
        recv = 0.0
        for i in range(5):
            add(t0, "TRANSFER", A, f"CSYN{c:04d}M{i}", leg)
        for i in range(5):
            out = leg * rng.uniform(0.95, 0.99)
            recv += out
            add(t0 + 1 + int(rng.integers(0, 2)), "TRANSFER", f"CSYN{c:04d}M{i}", B, out)
        add(t0 + 3, "CASH_OUT", B, D, recv * rng.uniform(0.97, 1.0))
    inj = pd.DataFrame(rows)
    inj["tx_id"] = np.arange(next_id, next_id + len(inj))
    real = df[df["step"] >= test_start].copy()
    real["is_injected"], real["chain_id"] = False, pd.NA
    for col in ("nameOrig", "nameDest"):
        inj[col] = inj[col].astype(real[col].dtype)
    inj = inj.reindex(columns=real.columns)
    out = pd.concat([real, inj], ignore_index=True)
    out["chain_id"] = out["chain_id"].astype("Int64")
    out = out.sort_values(["step", "tx_id"], kind="stable").reset_index(drop=True)
    meta = {"n_chains": n_chains, "n_injected_tx": int(len(inj)), "n_injected_fraud": int(inj.isFraud.sum()),
            "pattern": "A -> 5 mules (TRANSFER) -> aggregator (TRANSFER) -> CASH_OUT, all within 4 steps",
            "injection_step_min": int(inj.step.min()), "injection_step_max": int(inj.step.max()),
            "test_start_step": test_start, "n_real_rows_kept": int(len(real)),
            "balances": "arithmetically consistent (err_orig = err_dest = 0): injected fraud has NO balance-leak signature",
            "amounts": "total per chain resampled from train-period fraud amounts, split in 5 legs"}
    return out, meta


# ====================================================================== IEEE drift
def proxy_uid(df: pd.DataFrame) -> pd.Series:
    """Documented M1 proxy: card1 _ addr1 _ floor(TransactionDT/86400 - D1)."""
    off = np.floor(df["TransactionDT"] / 86400.0 - df["D1"]).fillna(-999999).astype("int64")
    return df["card1"].astype(str) + "_" + df["addr1"].fillna(-1).astype("int64").astype(str) + "_" + off.astype(str)


def build_ieee_drift(merged: pd.DataFrame, entity_map: pd.DataFrame | None, test_start: int, seed: int,
                     n_tx: int = 300, n_cards: int = 75, burst_seconds: int = 6 * 3600):
    """Burst ring: brand-new card1/uid, a previously BENIGN email domain, 3 shared new devices, 2 addresses,
    cards rotated round-robin so consecutive transactions use different cards. Everything else is copied
    from real LEGIT test rows, so the raw tabular features look legitimate (the signal is relational)."""
    rng = np.random.default_rng(seed)
    train = merged[merged.TransactionDT < test_start]
    test = merged[merged.TransactionDT >= test_start]
    g = train.groupby("P_emaildomain")["isFraud"].agg(["size", "mean"])
    glob = float(train.isFraud.mean())
    cand = g[(g["size"] >= 500) & (g["mean"] <= 0.5 * glob)].sort_values("mean")
    if cand.empty:
        raise RuntimeError("no benign email domain with >= 500 train rows and fraud rate <= half the base rate")
    domain = str(rng.choice(cand.index[:5].to_numpy()))
    span = int(test.TransactionDT.max() - test_start)
    t_b = int(rng.integers(test_start + int(0.2 * span), test_start + int(0.8 * span) - burst_seconds))
    times = np.sort(rng.integers(t_b, t_b + burst_seconds, n_tx))
    legit = test[test.isFraud == 0]
    inj = legit.sample(n=n_tx, replace=len(legit) < n_tx, random_state=int(rng.integers(0, 2**31 - 1))).copy()
    card0 = int(pd.to_numeric(merged.card1, errors="coerce").max()) + 1000
    cards = card0 + rng.permutation(n_cards)
    seq = np.concatenate([rng.permutation(cards) for _ in range(int(np.ceil(n_tx / n_cards)))])[:n_tx]
    addrs = rng.choice(merged.addr1.dropna().unique(), 2, replace=False)
    inj["TransactionID"] = (int(merged.TransactionID.max()) + 1 + np.arange(n_tx)).astype(merged.TransactionID.dtype)
    inj["TransactionDT"] = times.astype(merged.TransactionDT.dtype)
    inj["card1"] = seq.astype(merged.card1.dtype)
    inj["addr1"] = rng.choice(addrs, n_tx).astype(merged.addr1.dtype)
    inj["addr2"] = np.float64(87.0)
    inj["P_emaildomain"] = domain
    inj["R_emaildomain"] = domain
    inj["DeviceInfo"] = [f"SYN_DEVICE_{k}" for k in rng.integers(0, 3, n_tx)]
    inj["D1"] = np.floor(inj["TransactionDT"] / 86400.0).astype(merged.D1.dtype)       # account age 0 days
    inj["has_identity"] = True
    inj["isFraud"] = 1
    inj = inj.sort_values("TransactionDT")
    real = test.copy()
    if entity_map is not None:
        real = real.merge(entity_map[["TransactionID", "entity_id"]], on="TransactionID", how="left")
        agree = float((real["entity_id"] == proxy_uid(real)).mean())
    else:
        real["entity_id"], agree = proxy_uid(real), None
    inj["entity_id"] = proxy_uid(inj)
    real["is_injected"], inj["is_injected"] = False, True
    out = pd.concat([real, inj], ignore_index=True).sort_values(["TransactionDT", "TransactionID"], kind="stable")
    meta = {"n_injected_fraud": int(n_tx), "email_domain": domain,
            "email_domain_train_rows": int(cand.loc[domain, "size"]),
            "email_domain_train_fraud_rate": float(cand.loc[domain, "mean"]), "base_fraud_rate_train": glob,
            "n_new_cards": int(n_cards), "n_new_uids": int(inj.entity_id.nunique()), "n_shared_devices": 3,
            "n_addresses": 2, "burst_start_dt": t_b, "burst_end_dt": int(times.max()), "test_start_dt": test_start,
            "uid_formula_agreement_with_entity_map": agree,
            "templates": "non-injected columns copied from real LEGIT test rows (tabular features look legitimate)"}
    return out.reset_index(drop=True), meta


def run_drift(seed: int):
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"synthetic": True, "seed": seed,
                "caveat": "SYNTHETIC stress-test data generated by scripts/build_drift.py. Injected rows are "
                          "invented fraud patterns for drift/retraining experiments (M8/M10); they say nothing "
                          "about real-world fraud rates or model performance. PaySim is synthetic to begin with.",
                "files": {}}
    ps_split, ie_split = _split("paysim"), _split("ieee_cis")
    p = ROOT / "data/interim/paysim/paysim.parquet"
    if p.exists():
        df = pd.read_parquet(p)
        out, meta = build_paysim_drift(df, int(ps_split["test_start"]), seed)
        out.to_parquet(OUT / "paysim_new_mule.parquet")
        manifest["files"]["paysim_new_mule.parquet"] = {**meta, "rows": int(len(out)), "split_json": "paysim_split.json"}
        print(f"[drift] paysim: {len(out)} rows, {meta['n_injected_fraud']} injected fraud tx")
    else:
        manifest["files"]["paysim_new_mule.parquet"] = {"status": f"skipped: {p} not found"}
    p = ROOT / "data/interim/ieee_cis_merged.parquet"
    if p.exists():
        merged = pd.read_parquet(p)
        em = ROOT / "data/processed/ieee_cis/entity_map.parquet"
        out, meta = build_ieee_drift(merged, pd.read_parquet(em) if em.exists() else None,
                                     int(ie_split["test_start"]), seed)
        out.to_parquet(OUT / "ieee_shift.parquet")
        manifest["files"]["ieee_shift.parquet"] = {**meta, "rows": int(len(out)), "split_json": "ieee_cis_split.json"}
        print(f"[drift] ieee: {len(out)} rows, {meta['n_injected_fraud']} injected fraud tx, domain={meta['email_domain']}")
    else:
        manifest["files"]["ieee_shift.parquet"] = {"status": f"skipped: {p} not found"}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")


# ====================================================================== retrieval evaluation
_BEH_ALIASES = {"has_history": ["has_history"], "log_velocity_1h": ["velocity_1h"], "log_velocity_24h": ["velocity_24h"],
                "log_velocity_7d": ["velocity_7d"], "amount_zscore": ["amount_zscore"],
                "amount_ratio_to_max": ["amount_ratio_to_max"], "new_device": ["new_device"],
                "new_email": ["new_email"], "new_address": ["new_address"],
                "log_time_since_last_tx": ["time_since_last_tx"], "unusual_hour": ["unusual_hour"],
                "anomaly_score": ["anomaly_score"], "behavior_prob": ["behavior_prob", "p_behavior"]}


def _vectors(base: pd.DataFrame, beh: pd.DataFrame | None, graph: pd.DataFrame | None):
    """(n, len(ALL_DIMS)) float32 matrix; dimensions without a source column stay NaN (inactive)."""
    X = pd.DataFrame(np.nan, index=base.index, columns=ALL_DIMS, dtype="float64")
    X["log_amount"] = np.log1p(base["amount"].clip(lower=0).to_numpy())
    found_b = []
    if beh is not None:
        for dim in BEHAVIOR_DIMS:
            for cand in _BEH_ALIASES[dim]:
                if cand in beh.columns:
                    v = pd.to_numeric(beh[cand], errors="coerce").astype(float).to_numpy()
                    X[dim] = np.log1p(np.clip(v, 0, None)) if dim.startswith("log_") else v
                    found_b.append(dim)
                    break
    if graph is not None:
        g = graph
        f = lambda c: pd.to_numeric(g[c], errors="coerce").astype(float).to_numpy()
        X["entity_is_new"] = f("g_entity_is_new")
        X["log_component_size"] = np.log1p(f("g_component_size"))
        X["component_fraud_ratio"], X["community_fraud_rate"] = f("g_component_fraud_ratio"), f("g_community_fraud_rate")
        h = f("g_hops_to_known_fraud")
        X["hop_proximity"] = np.where(np.isnan(h), 0.0, 1.0 / np.where(np.isnan(h), 1, h))
        X["log_known_fraud_neighbors_1hop"] = np.log1p(f("g_known_fraud_neighbors_1hop"))
        X["log_known_fraud_neighbors_2hop"] = np.log1p(f("g_known_fraud_neighbors_2hop"))
        X["log_pagerank"], X["log_in_degree"] = np.log1p(f("g_pagerank")), np.log1p(f("g_in_degree"))
        X["embedding_similarity_to_fraud"] = f("g_embedding_similarity_to_fraud")
        pat = g["g_suspicious_pattern"].astype(str)
        X["pattern_ring"], X["pattern_chain"], X["pattern_hub"] = (
            (pat == "shared_device_ring").astype(float).to_numpy(), (pat == "mule_chain").astype(float).to_numpy(),
            (pat == "hub").astype(float).to_numpy())
    return X.to_numpy(np.float32), found_b


def retrieval_eval_dataset(ds: str, seed: int, label_delay: int, n_fraud_q=400, n_legit_q=1200, legit_ratio=4, k=3):
    rng = np.random.default_rng(seed)
    dname = "ieee_cis" if ds == "ieee" else "paysim"
    sp = _split(dname)
    gp, bp = (ROOT / f"data/processed/{dname}/features_graph.parquet", ROOT / f"data/processed/{dname}/features_behavior.parquet")
    if ds == "ieee":
        key, tcol = "TransactionID", "TransactionDT"
        p = ROOT / "data/interim/ieee_cis_merged.parquet"
        em = ROOT / "data/processed/ieee_cis/entity_map.parquet"
        if not (p.exists() and em.exists()):
            return {"status": "skipped: ieee_cis_merged.parquet / entity_map.parquet missing"}
        d = pd.read_parquet(p, columns=[key, tcol, "isFraud", "TransactionAmt"]).rename(columns={"TransactionAmt": "amount"})
        d = d.merge(pd.read_parquet(em)[[key, "entity_id"]], on=key, how="left")
        d["cp"] = None
    else:
        key, tcol = "tx_id", "step"
        p = ROOT / "data/interim/paysim/paysim.parquet"
        if not p.exists():
            return {"status": "skipped: paysim.parquet missing"}
        d = pd.read_parquet(p, columns=["step", "type", "amount", "nameOrig", "nameDest", "isFraud"])
        d["tx_id"] = d.index
        d = d[d["type"].isin(["TRANSFER", "CASH_OUT"])].rename(columns={"nameOrig": "entity_id", "nameDest": "cp"})
        d["entity_id"], d["cp"] = d["entity_id"].astype(str), d["cp"].astype(str)
    d = d[d[tcol] < sp["test_start"]]                                  # train + val only: TEST is never touched
    fr, lg = d[d.isFraud == 1], d[d.isFraud == 0]
    pool_df = pd.concat([fr, lg.sample(n=min(len(lg), legit_ratio * len(fr)), random_state=seed)]).sort_values([tcol, key])
    beh = pd.read_parquet(bp) if bp.exists() else None
    gr = pd.read_parquet(gp) if gp.exists() else None
    pool_df = pool_df.reset_index(drop=True)
    b_aligned = pool_df[[key]].merge(beh, on=key, how="left") if beh is not None else None
    g_aligned = pool_df[[key]].merge(gr, on=key, how="left") if gr is not None else None
    X, found_b = _vectors(pool_df, b_aligned, g_aligned)
    comp = g_aligned["g_component_id"].to_numpy(dtype=object) if g_aligned is not None else np.full(len(pool_df), None, object)
    comp = np.where(pd.isna(comp), None, comp)
    t = pool_df[tcol].to_numpy(np.int64)
    pool = Pool(ids=pool_df[key].astype(str).to_numpy(object), dataset=ds, decision_time=t, event_time=t,
                label_time=t + label_delay, label=pool_df.isFraud.to_numpy(np.int8),
                action=np.full(len(pool_df), "APPROVE", object), entity=pool_df.entity_id.astype(str).to_numpy(object),
                cp=np.where(pool_df.cp.isna(), None, pool_df.cp).astype(object), comp=comp, X=X)
    val_mask = (t >= sp["val_start"]) & (t < sp["test_start"])
    vi_f = np.flatnonzero(val_mask & (pool.label == 1)); vi_l = np.flatnonzero(val_mask & (pool.label == 0))
    qi = np.r_[rng.choice(vi_f, min(n_fraud_q, len(vi_f)), replace=False), rng.choice(vi_l, min(n_legit_q, len(vi_l)), replace=False)]
    queries = [(Query(str(pool.ids[i]), str(pool.entity[i]), pool.cp[i], pool.comp[i], pool.X[i].copy()), int(t[i]), int(pool.label[i]))
               for i in qi]
    res = evaluate_retrieval(pool, queries, k=k)
    return {"status": "ok", "k": k, "label_delay": label_delay, "n_pool": int(len(pool.ids)),
            "pool_fraud_rate": float(pool.label.mean()), "n_queries": len(queries),
            "behavior_features_file": bp.exists(), "behavior_dims_found": found_b,
            "graph_features_file": gp.exists(), "results": res,
            "protocol": "queries = val cases; pool = train+val cases (all fraud + legit sample, ratio "
                        f"{legit_ratio}:1) visible only if decision_time < t and event_time + label_delay <= t; "
                        "precision@k = share of the k retrieved cases with the same TRUE label as the query "
                        "(missing slots count as misses). Test period never used. Legit under-sampling raises "
                        "pool prevalence: compare against random_baseline, not against 0.5."}


def run_eval(seed: int):
    cfg = load_global()
    out = {"seed": seed, "datasets": {
        "ieee": retrieval_eval_dataset("ieee", seed, cfg.label_delay.ieee_cis_seconds),
        "paysim": retrieval_eval_dataset("paysim", seed, cfg.label_delay.paysim_steps)},
        "caveat": "PaySim is synthetic: do not read these numbers as real-world retrieval quality."}
    for ds, r in out["datasets"].items():
        if r.get("status") == "ok":
            print(ds, {m: round(v["precision_at_3"], 3) for m, v in r["results"].items()})
        else:
            print(ds, r)
    p = ROOT / "reports/metrics/m8_retrieval_quality.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-drift", action="store_true")
    ap.add_argument("--skip-eval", action="store_true")
    a = ap.parse_args()
    seed = load_global().seed
    if not a.skip_drift:
        run_drift(seed)
    if not a.skip_eval:
        run_eval(seed)


if __name__ == "__main__":
    main()
