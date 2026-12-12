"""M4 driver: per-snapshot graph features -> features_graph.parquet, Ablation A1, figures.

  python scripts/run_m4.py                       # both datasets, networkx backend, with ablation
  python scripts/run_m4.py --datasets ieee --skip-ablation
  python scripts/run_m4.py --backend gds         # needs NEO4J_URI / NEO4J_PASSWORD (UNTESTED path)

Inputs : data/interim/ieee_cis_merged.parquet, data/processed/ieee_cis/entity_map.parquet,
         data/interim/paysim/paysim.parquet, data/processed/snapshot_registry.json,
         data/splits/*_split.json, [data/processed/*/features_behavior.parquet]
Outputs: see module docstrings of src/graph/*; A1 -> reports/ablations/a1_graph_lift.{json,md}
"""
from __future__ import annotations

import argparse
import json
import warnings
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", message=".*eval_set.*deprecated.*")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_global  # noqa: E402
from src.eval.metrics import block_bootstrap_ci, compute_classification_metrics, metrics_at_threshold  # noqa: E402
from src.graph.algorithms import iter_snapshot_tables, load_m4_params  # noqa: E402
from src.graph.features import GRAPH_FEATURE_COLS, GRAPH_ID_COLS, SnapshotTableStore, batch_graph_features  # noqa: E402
from src.graph.projections import (IeeeProjector, PaySimProjector, prepare_ieee_tx,  # noqa: E402
                                   prepare_paysim_edges)
from src.graph.snapshots import assign_split, load_registry  # noqa: E402

BEHAVIOR_DROP = {"isFraud", "TransactionDT", "entity_id", "snapshot_id", "step", "label", "y", "is_fraud"}


def jdump(obj, path: Path):
    def conv(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return None if np.isnan(o) else float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        return str(o)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=conv), encoding="utf-8")


def make_gds(args):
    from graphdatascience import GraphDataScience
    return GraphDataScience(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                            auth=("neo4j", os.environ["NEO4J_PASSWORD"]))


# ===================================================================== feature build
def build_graph_features(ds: str, cfg, registry, params, backend, gds):
    """Stream snapshots: compute table -> save parquet -> join tx of that snapshot window."""
    key = "ieee" if ds == "ieee" else "paysim"
    dname = "ieee_cis" if ds == "ieee" else "paysim"
    delay = registry[key]["label_delay"]
    out_dir = ROOT / "data" / "processed" / dname
    (out_dir / "graph_snapshots").mkdir(parents=True, exist_ok=True)
    if ds == "ieee":
        merged = pd.read_parquet(ROOT / "data/interim/ieee_cis_merged.parquet")
        emap = pd.read_parquet(ROOT / "data/processed/ieee_cis/entity_map.parquet")
        tx = prepare_ieee_tx(merged, emap, delay)
        proj = IeeeProjector(tx, params.caps)
        q = tx.rename(columns={"tx_id": "TransactionID"})[["TransactionID", "entity_id", "event_time"]]
        id_col, cp_col = "TransactionID", None
    else:
        raw = pd.read_parquet(ROOT / "data/interim/paysim/paysim.parquet")
        edges = prepare_paysim_edges(raw, delay)
        proj = PaySimProjector(edges, params.chain_max_delay_steps, params.chain_min_amount_ratio)
        q = edges.rename(columns={"src": "entity_id", "dst": "counterparty_id", "step": "event_time"})[
            ["tx_id", "entity_id", "counterparty_id", "event_time"]]
        id_col, cp_col = "tx_id", "counterparty_id"
    from src.graph.features import snapshot_index
    kidx = snapshot_index(registry, key, q["event_time"].to_numpy())
    parts, stats = [], []
    for snap, tab, meta in iter_snapshot_tables(proj, registry[key], key, params, backend, gds):
        t0 = time.time()
        tab.to_parquet(out_dir / "graph_snapshots" / f"{snap['snapshot_id']}.parquet")
        sel = q[kidx == registry[key]["snapshots"].index(snap)]
        if len(sel):
            store = SnapshotTableStore(key, root=ROOT, preload={snap["snapshot_id"]: tab})
            f = batch_graph_features(key, sel, registry, store, cp_col=cp_col)
            f.insert(0, id_col, sel[id_col].to_numpy())
            parts.append(f)
        meta["n_tx_in_window"] = int(len(sel))
        stats.append(meta)
        print(f"[{ds}] {snap['snapshot_id']} cutoff={snap['cutoff_time']} nodes={meta['n_nodes']} "
              f"fraud={meta['n_known_fraud']} tx={len(sel)} ({time.time()-t0:.1f}s)", flush=True)
    feats = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    feats.to_parquet(out_dir / "features_graph.parquet", index=False)
    jdump(stats, ROOT / "reports/metrics" / f"m4_snapshot_stats_{dname}.json")
    return feats, proj


# ===================================================================== ablation A1
def _fit_calibrator(p_val, y_val):
    """isotonic vs sigmoid chosen on the held-out half of VAL (chronological), then refit on all VAL."""
    from sklearn.isotonic import IsotonicRegression
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import brier_score_loss
    lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))[:, None]
    mk = {"isotonic": lambda: IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1),
          "sigmoid": lambda: LogisticRegression(C=1e6, max_iter=1000)}
    fit = lambda m, p, y: m.fit(p, y) if isinstance(m, IsotonicRegression) else m.fit(lg(p), y)
    app = lambda m, p: m.predict(p) if isinstance(m, IsotonicRegression) else m.predict_proba(lg(p))[:, 1]
    h = len(p_val) // 2
    scores = {}
    for name, f in mk.items():
        m = fit(f(), p_val[:h], y_val[:h])
        scores[name] = brier_score_loss(y_val[h:], np.clip(app(m, p_val[h:]), 0, 1)) if y_val[h:].sum() else 1.0
    best = min(scores, key=scores.get)
    m = fit(mk[best](), p_val, y_val)
    return (lambda p: np.clip(app(m, p), 0.0, 1.0)), best


def fit_eval(X, y, amt, sp, blocks, new_mask, seed, n_boot):
    import lightgbm as lgb
    tr, va, te = (sp == "train"), (sp == "val"), (sp == "test")
    m = lgb.LGBMClassifier(n_estimators=1000, learning_rate=0.05, num_leaves=63, class_weight="balanced",
                           random_state=seed, n_jobs=-1, verbose=-1, metric="None")
    m.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], eval_metric="average_precision",
          callbacks=[lgb.early_stopping(50, verbose=False)])
    pv, pt = m.predict_proba(X[va])[:, 1], m.predict_proba(X[te])[:, 1]
    cal, cal_name = _fit_calibrator(pv, y[va])
    pv, pt = cal(pv), cal(pt)
    mv = compute_classification_metrics(y[va], pv, amt[va])                 # thresholds chosen on VAL
    thr = mv["thresholds"]
    mt = compute_classification_metrics(y[te], pt, amt[te], thresholds=thr)  # applied once on TEST
    yt, bt, nm = y[te], blocks[te], new_mask[te]
    res = {"n_features": int(X.shape[1]), "best_iteration": int(m.best_iteration_ or 0), "calibration": cal_name,
           "val": {k: mv[k] for k in ("pr_auc", "brier", "recall_at_90_precision", "thresholds")}, "test": mt}
    for nme, mask in (("new_entities_only", nm), ("known_entities", ~nm)):
        res[nme] = (compute_classification_metrics(yt[mask], pt[mask], amt[te][mask], thresholds=thr)
                    if mask.sum() and 0 < yt[mask].sum() < mask.sum() else None)
    from sklearn.metrics import average_precision_score, brier_score_loss
    rec = lambda t: (lambda yy, pp: float(((pp >= t) & (yy == 1)).sum() / max(yy.sum(), 1)))
    fpr = lambda t: (lambda yy, pp: float(((pp >= t) & (yy == 0)).sum() / max((yy == 0).sum(), 1)))
    fns = {"pr_auc": average_precision_score, "brier": brier_score_loss,
           "recall_at_90_precision": rec(thr["thr_p90"]), "recall_at_1pct_fpr": rec(thr["thr_fpr1"]),
           "fpr_legit": fpr(thr["thr_cost"])}
    res["bootstrap_ci_95"] = {"unit": "time block", "n_boot": n_boot,
                              **{k: block_bootstrap_ci(yt, pt, bt, f, n_boot=n_boot, seed=seed) for k, f in fns.items()}}
    return res


def _cat(df):
    for c in df.columns:
        dt = df[c].dtype
        if not (pd.api.types.is_numeric_dtype(dt) or pd.api.types.is_bool_dtype(dt) or isinstance(dt, pd.CategoricalDtype)):
            df[c] = df[c].astype("category")      # object / str / string -> category
    return df


def _check_m1_columns(section, mine: dict):
    """Warn if our baseline feature lists differ from reports/metrics/m1_columns.json (M1 ground truth)."""
    p = ROOT / "reports/metrics/m1_columns.json"
    if not p.exists():
        return
    ref = json.loads(p.read_text())[section]
    ref = {"ieee": ref} if isinstance(ref, list) else {"paysim_with_balances": ref["with_bal"], "paysim_without_balances": ref["no_bal"]}
    for k, cols in mine.items():
        if cols != ref[k]:
            print(f"[A1] WARNING {k}: features differ from M1. only-here={sorted(set(cols)-set(ref[k]))} "
                  f"only-M1={sorted(set(ref[k])-set(cols))}", flush=True)
        else:
            print(f"[A1] {k}: baseline features identical to M1 ({len(cols)})", flush=True)


def run_ablation(ds, cfg, feats, n_boot):
    dname = "ieee_cis" if ds == "ieee" else "paysim"
    split = json.loads((ROOT / "data/splits" / f"{dname}_split.json").read_text())
    beh_p = ROOT / "data/processed" / dname / "features_behavior.parquet"
    beh = pd.read_parquet(beh_p) if beh_p.exists() else None
    out = {}
    if ds == "ieee":
        d = pd.read_parquet(ROOT / "data/interim/ieee_cis_merged.parquet")
        emap = pd.read_parquet(ROOT / "data/processed/ieee_cis/entity_map.parquet")[["TransactionID", "entity_id"]]
        d = d.merge(emap, on="TransactionID", how="left")
        if "has_identity" not in d:
            d["has_identity"] = d["id_01"].notna()
        t = d["TransactionDT"].to_numpy()
        d["hour"], d["day_idx"] = (t // 3600) % 24, t // 86400
        key, ent, blocks, y, amt = "TransactionID", d["entity_id"].astype(str), d["day_idx"].to_numpy(), \
            d["isFraud"].to_numpy().astype(np.int8), d["TransactionAmt"].to_numpy(float)
        sp = assign_split(t, split)
        base = _cat(d.drop(columns=["TransactionID", "isFraud", "TransactionDT", "entity_id"]).copy())
        _check_m1_columns("baseline_ieee_features", {"ieee": list(base.columns)})
        modes = {"ieee": (base, key)}
    else:
        d = pd.read_parquet(ROOT / "data/interim/paysim/paysim.parquet")
        d = d[d["type"].isin(["TRANSFER", "CASH_OUT"])].copy()      # graph covers only these types
        if "tx_id" not in d:
            d["tx_id"] = d.index
        t = d["step"].to_numpy()
        key, ent, blocks, y, amt = "tx_id", d["nameOrig"].astype(str), t // 24, \
            d["isFraud"].to_numpy().astype(np.int8), d["amount"].to_numpy(float)
        sp = assign_split(t, split)
        nb = d[["type", "amount"]].copy()
        nb["hour"], nb["day_idx"] = t % 24, t // 24        # ASSUMPTION: M1 hour/day_idx = step % 24, step // 24
        wb = nb.copy()
        for c in ("oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"):
            wb[c] = d[c].to_numpy()
        wb["err_orig"] = d["oldbalanceOrg"] - d["amount"] - d["newbalanceOrig"]   # formulas from the M1 spec
        wb["err_dest"] = d["oldbalanceDest"] + d["amount"] - d["newbalanceDest"]
        _check_m1_columns("paysim_features", {"paysim_with_balances": list(wb.columns), "paysim_without_balances": list(nb.columns)})
        modes = {"paysim_without_balances": (_cat(nb), key), "paysim_with_balances": (_cat(wb), key)}
    new_mask = ~ent.isin(set(ent[sp == "train"])).to_numpy()
    g = d[[key]].merge(feats[[key, *GRAPH_FEATURE_COLS]], on=key, how="left")
    g = _cat(g.drop(columns=[key]))
    g.index = d.index
    b = None
    if beh is not None:
        bcols = [c for c in beh.columns if c != key and c not in BEHAVIOR_DROP]
        b = d[[key]].merge(beh[[key, *bcols]], on=key, how="left").drop(columns=[key])
        b = _cat(b)
        b = b[[c for c in b.columns if c not in modes[next(iter(modes))][0].columns]]
        b.index = d.index
    for mname, (X0, _) in modes.items():
        X0 = X0.reset_index(drop=True)
        variants = {"a_tabular_baseline": [X0], "c_plus_graph": [X0, g.reset_index(drop=True)]}
        if b is not None:
            bb = b.reset_index(drop=True)
            variants = {"a_tabular_baseline": [X0], "b_plus_behavioral": [X0, bb],
                        "c_plus_graph": [X0, g.reset_index(drop=True)],
                        "d_plus_behavioral_plus_graph": [X0, bb, g.reset_index(drop=True)]}
        out[mname] = {}
        for vname, parts in variants.items():
            X = pd.concat(parts, axis=1)
            print(f"[A1] {mname}/{vname}: {X.shape[1]} features", flush=True)
            out[mname][vname] = fit_eval(X, y, amt, sp, blocks, new_mask, cfg.seed, n_boot)
        if b is None:
            out[mname]["_note"] = "features_behavior.parquet missing: variants (b) and (d) skipped"
    return out


def write_a1(res, path_json, path_md, path_png):
    for p_ in (path_json, path_md, path_png):
        Path(p_).parent.mkdir(parents=True, exist_ok=True)
    jdump(res, path_json)
    ci = lambda r, k: (f"{r['test'][k]:.3f} [{r['bootstrap_ci_95'][k][0]:.3f}, {r['bootstrap_ci_95'][k][1]:.3f}]"
                       if k in r["bootstrap_ci_95"] and r["test"].get(k) is not None else "n/a")
    L = ["# Ablation A1 - graph lift (test set, thresholds fixed on val, 95% block-bootstrap CI)\n"]
    for mname, vs in res.items():
        L += [f"\n## {mname}\n", "| variant | pr_auc | recall@p90 | recall@1%fpr | fpr_legit | expected_cost | brier |",
              "|---|---|---|---|---|---|---|"]
        for v, r in vs.items():
            if v.startswith("_"):
                continue
            T = r["test"]
            L.append(f"| {v} | {ci(r,'pr_auc')} | {ci(r,'recall_at_90_precision')} | {ci(r,'recall_at_1pct_fpr')} | "
                     f"{T['fpr_legit']:.4f} | {T['expected_cost']:.0f} | {ci(r,'brier')} |")
        L += ["\n| variant | slice | n | pr_auc | recall@p90 | recall@1%fpr |", "|---|---|---|---|---|---|"]
        for v, r in vs.items():
            if v.startswith("_"):
                continue
            for s in ("new_entities_only", "known_entities"):
                x = r.get(s)
                if x:
                    L.append(f"| {v} | {s} | {x['n']} | {x['pr_auc']:.3f} | {x['recall_at_90_precision']:.3f} | {x['recall_at_1pct_fpr']:.3f} |")
        if "_note" in vs:
            L.append(f"\n> {vs['_note']}")
    L.append("\nPaySim is synthetic; with_balances is label-leaking and must never be read as real-world performance.")
    Path(path_md).write_text("\n".join(L), encoding="utf-8")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(res), figsize=(5.5 * len(res), 4), squeeze=False)
    for ax, (mname, vs) in zip(axes[0], res.items()):
        names = [v for v in vs if not v.startswith("_")]
        pr = np.array([vs[v]["test"]["pr_auc"] for v in names])
        lo = np.array([vs[v]["bootstrap_ci_95"]["pr_auc"][0] for v in names])
        hi = np.array([vs[v]["bootstrap_ci_95"]["pr_auc"][1] for v in names])
        ax.bar(range(len(names)), pr, yerr=[pr - lo, hi - pr], capsize=4)
        ax.set_xticks(range(len(names)), [n.split("_")[0] for n in names]); ax.set_title(mname); ax.set_ylabel("test PR-AUC")
    fig.tight_layout(); fig.savefig(path_png, dpi=130); plt.close(fig)


# ===================================================================== showcase figure
def showcase(path, ieee_proj, ieee_reg, paysim_proj):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import networkx as nx
    import scipy.sparse.csgraph as csg
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    if ieee_proj is not None:
        for snap in reversed(ieee_reg["snapshots"]):
            sg = ieee_proj.snapshot(snap["cutoff_time"])
            ncomp, lab = csg.connected_components(sg.und, directed=False)
            ent_lab = lab[:sg.n_entity]
            cs = np.bincount(ent_lab, minlength=ncomp); cf = np.bincount(ent_lab, weights=sg.known_fraud, minlength=ncomp)
            ok = np.flatnonzero((cs >= 3) & (cs <= 12) & (cf / np.maximum(cs, 1) >= 0.25))
            if ok.size:
                nodes = np.flatnonzero(lab == ok[0]); sub = sg.und[nodes][:, nodes].tocoo()
                G = nx.Graph(); G.add_edges_from(zip(sub.row, sub.col))
                gi = lambda n: int(nodes[n])          # subgraph index -> snapshot node index
                col = ["tab:red" if (gi(n) < sg.n_entity and sg.known_fraud[gi(n)]) else
                       "tab:blue" if gi(n) < sg.n_entity else "lightgrey" for n in G.nodes]
                nx.draw(G, nx.spring_layout(G, seed=1), ax=axes[0], node_color=col, node_size=90)
                axes[0].set_title(f"IEEE shared-attribute ring ({snap['snapshot_id']}; red=known fraud, grey=device/email/addr)", fontsize=8)
                break
    if paysim_proj is not None and (paysim_proj.chain_time < 2**61).any():
        acc = int(np.argmin(paysim_proj.chain_time)); G = nx.DiGraph()
        m = (paysim_proj.src_c == acc) | (paysim_proj.dst_c == acc)
        for s, d in zip(paysim_proj.src_c[m][:20], paysim_proj.dst_c[m][:20]):
            G.add_edge(paysim_proj.uniques[s], paysim_proj.uniques[d])
        nx.draw(G, nx.spring_layout(G, seed=1), ax=axes[1], node_size=90, with_labels=False, arrows=True,
                node_color=["tab:red" if n == paysim_proj.uniques[acc] else "tab:blue" for n in G.nodes])
        axes[1].set_title("PaySim mule chain (red = mule account; synthetic data)", fontsize=8)
    fig.tight_layout(); fig.savefig(path, dpi=130); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default="ieee,paysim")
    ap.add_argument("--backend", default="networkx", choices=["networkx", "gds"])
    ap.add_argument("--skip-ablation", action="store_true")
    ap.add_argument("--n-boot", type=int, default=500)
    ap.add_argument("--paysim-n-boot", type=int, default=100)
    args = ap.parse_args()
    cfg = load_global()
    registry = load_registry()
    params = load_m4_params(seed=cfg.seed)
    gds = make_gds(args) if args.backend == "gds" else None
    res_all, projs = {}, {}
    for ds in args.datasets.split(","):
        feats, projs[ds] = build_graph_features(ds, cfg, registry, params, args.backend, gds)
        print(f"[{ds}] features_graph: {feats.shape}; columns = {list(feats.columns)}")
        if not args.skip_ablation:
            res_all.update(run_ablation(ds, cfg, feats, args.n_boot if ds == "ieee" else args.paysim_n_boot))
    if res_all:
        write_a1(res_all, ROOT / "reports/ablations/a1_graph_lift.json", ROOT / "reports/ablations/a1_graph_lift.md",
                 ROOT / "reports/figures/m4_a1_graph_lift.png")
    (ROOT / "reports/figures").mkdir(parents=True, exist_ok=True)
    showcase(ROOT / "reports/figures/m4_showcase_patterns.png", projs.get("ieee"), registry["ieee"], projs.get("paysim"))
    print("M4 done.")


if __name__ == "__main__":
    main()
