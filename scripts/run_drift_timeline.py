"""M8-Part2 : protocole de dérive à trois systèmes (frozen / memory_only / memory_plus_retrain).

Simulation sur les jeux synthétiques de data/synthetic_drift/ (SYNTHÉTIQUES : stress-test, pas de perf réelle).
Hypothèses à vérifier sur tes fichiers :
- le parquet de dérive contient la colonne de temps, de label (isFraud) et de montant du jeu d'origine ;
- les colonnes absentes pour le modèle de fusion (graphe, comportement) sont mises à NaN ;
- la mémoire est simulée : une transaction est "mémorisée" si un fraudeur étiqueté (label_time <= t)
  partage le même compte/entité ; sa proba est alors relevée à 0.9.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.memory.promotion import ModelRegistry, promote_if_better  # noqa: E402
from src.memory.retrain import LABEL_DELAY, PERIOD, evaluate_scores, fit_and_calibrate  # noqa: E402

REP = ROOT / "reports" / "metrics"
DRIFT = ROOT / "data" / "synthetic_drift"
LABEL = "isFraud"
SPEC = {
    "paysim": dict(file="paysim_new_mule.parquet", time="step", amount="amount", fusion="fusion_paysim_no_bal",
                   split="paysim_split.json", entities=["nameDest", "nameOrig"]),
    "ieee": dict(file="ieee_shift.parquet", time="TransactionDT", amount="TransactionAmt", fusion="fusion_ieee",
                 split="ieee_cis_split.json", entities=["entity_id", "card1"]),
}


# ---------------------------------------------------------------- utilitaires
def _find_int(d, hints=("inject", "onset")):
    if isinstance(d, dict):
        for k, v in d.items():
            if any(h in str(k).lower() for h in hints) and isinstance(v, (int, float)) and not isinstance(v, bool):
                return int(v)
        for v in d.values():
            r = _find_int(v, hints)
            if r is not None:
                return r
    return None


def _lo(r):
    if isinstance(r, dict):
        for k in ("min", "start", "from", "lo"):
            if k in r:
                return r[k]
        return list(r.values())[0]
    return r[0]

def _onset(manifest, spec, split):
    """Instant de début de dérive lu dans manifest['files'][<fichier>], jamais un compteur."""
    f = (manifest.get("files") or {}).get(spec["file"], {})
    for k in ("burst_start_dt", "injection_step_min"):
        if k in f:
            return int(f[k])
    return int(_lo(split["test_time_range"]))

def _champion_probs(df: pd.DataFrame, dataset: str) -> tuple[np.ndarray, bool]:
    import joblib
    import lightgbm as lgb
    mdir = ROOT / "models" / SPEC[dataset]["fusion"]
    meta = json.loads((mdir / "feature_cols.json").read_text())
    cols = meta["columns"] if isinstance(meta, dict) else list(meta)
    cats = meta.get("categories", {}) if isinstance(meta, dict) else {}
    booster = lgb.Booster(model_file=str(mdir / "model.txt"))
    cal = joblib.load(mdir / "calibrator.joblib")
    out, calibrated = [], True
    for s in range(0, len(df), 200_000):
        part = df.iloc[s:s + 200_000]
        X = pd.DataFrame(index=part.index)
        for c in cols:
            ser = part[c] if c in part.columns else pd.Series(0.0 if c == "graph_available" else np.nan, index=part.index)
            if c in cats:
                X[c] = pd.Categorical(ser.astype("object").map(lambda v: None if v is None or v != v else str(v)),
                                      categories=cats[c])
            else:
                X[c] = pd.to_numeric(ser, errors="coerce").astype(float)
        raw = booster.predict(X)
        try:
            raw = np.asarray(cal.predict(raw), dtype=float)
        except Exception:  # noqa: BLE001  (calibrateur d'un autre format : proba brute)
            calibrated = False
        out.append(raw)
    return np.concatenate(out), calibrated


def _memory(df, p, spec, delay):
    t, y = df[spec["time"]].to_numpy(), df[LABEL].to_numpy().astype(int)
    lab_t = np.where(y == 1, t + delay, np.inf)
    hit = np.zeros(len(df), bool)
    for c in spec["entities"]:
        if c in df.columns:
            first = pd.Series(lab_t).groupby(df[c].to_numpy()).transform("min").to_numpy()
            hit |= first <= t
    return np.where(hit, np.maximum(p, 0.9), p)


def _threshold(y, p):
    if y.sum() > 0:
        order = np.argsort(-p)
        tp, fp = np.cumsum(y[order]), np.cumsum(1 - y[order])
        ok = np.where(tp / (tp + fp) >= 0.9)[0]
        if len(ok):
            return float(p[order][ok[-1]])
    return float(np.quantile(p, 0.99)) if len(p) else 1.0


def _block_metrics(y, p, a, thr):
    m = evaluate_scores(y, p, a)
    alert = p >= thr
    pos, neg = (y == 1), (y == 0)
    m["recall"] = float(alert[pos].mean()) if pos.any() else None
    m["fpr_legit"] = float(alert[neg].mean()) if neg.any() else None
    if pos.any():
        order = np.argsort(-p)
        tp, fp = np.cumsum(y[order]), np.cumsum(1 - y[order])
        good = (tp / (tp + fp)) >= 0.9
        m["recall_at_90_precision"] = float(tp[good].max() / pos.sum()) if good.any() else 0.0
    else:
        m["recall_at_90_precision"] = None
    return m


def _time_to_detect(t, y, p, thr, newmask, onset, window=20):
    idx = np.where(newmask & (y == 1) & (t >= onset))[0]
    idx = idx[np.argsort(t[idx])]
    hits = (p[idx] >= thr).astype(float)
    for i in range(window, len(idx) + 1):
        if hits[i - window:i].mean() >= 0.5:
            return float(t[idx[i - 1]] - onset)
    return None


# ---------------------------------------------------------------- simulation
def evaluate_drift_systems(dataset: str, registry: ModelRegistry | None = None) -> dict:
    spec, delay, period = SPEC[dataset], LABEL_DELAY[dataset], PERIOD[dataset]
    path = DRIFT / spec["file"]
    if not path.exists():
        return {"status": "skipped", "reason": f"{path} missing"}
    df = pd.read_parquet(path).reset_index(drop=True)
    tc, ac = spec["time"], spec["amount"]
    manifest = json.loads((DRIFT / "manifest.json").read_text()) if (DRIFT / "manifest.json").exists() else {}
    split = json.loads((ROOT / "data" / "splits" / spec["split"]).read_text())
    onset = _onset(manifest, spec, split)
    t, y, a = df[tc].to_numpy(), df[LABEL].to_numpy().astype(int), df[ac].to_numpy(float)
    flag = next((c for c in ("is_injected", "injected", "is_drift") if c in df.columns), None)
    newmask = df[flag].to_numpy().astype(bool) if flag else ((y == 1) & (t >= onset))

    p0, calibrated = _champion_probs(df, dataset)           # système 1 : frozen
    p1 = _memory(df, p0, spec, delay)                         # système 2 : memory_only
    p2, retrain_log = p1.copy(), []                           # système 3 : memory_plus_retrain

    drop = {LABEL, tc, "tx_id", "TransactionID", "label_time", "is_injected", "injected",
            "is_drift", "chain_id", "isFlaggedFraud"}
    if dataset == "paysim":
        drop |= {"oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"}
    feats = [c for c in df.columns if c not in drop and pd.api.types.is_numeric_dtype(df[c])][:200]
    reg = registry or ModelRegistry()
    df["label_time"] = t + delay
    for T in np.arange(onset, t.max() + period, period):
        lab = df[df["label_time"] <= T]
        train, recent = lab[lab["label_time"] <= T - period], lab[lab["label_time"] > T - period]
        if train[LABEL].sum() < 20 or len(recent) < 50 or recent[LABEL].sum() < 1 or len(train) < 200:
            retrain_log.append({"t_week": float(T), "status": "skipped"})
            continue
        cut = int(len(train) * 0.7)
        tr_sorted = train.sort_values(tc)
        try:
            ch = fit_and_calibrate(tr_sorted.iloc[:cut], tr_sorted.iloc[cut:], feats, LABEL)
        except ValueError:
            retrain_log.append({"t_week": float(T), "status": "skipped"})
            continue
        ri = recent.index.to_numpy()
        champ_m = evaluate_scores(y[ri], p2[ri], a[ri])
        chal_m = evaluate_scores(y[ri], ch.predict(df.loc[ri]), a[ri])
        version = f"challenger_{dataset}_{int(T)}"
        cdir = ROOT / "models" / "challengers" / version
        cdir.mkdir(parents=True, exist_ok=True)
        try:
            import joblib
            joblib.dump(ch, cdir / "challenger.joblib")
        except Exception as e:  # noqa: BLE001
            print("challenger non sauvegarde:", type(e).__name__)
        ok, reason = reg.consider(dataset, version, cdir, champ_m, chal_m, t_week=float(T))

        retrain_log.append({"t_week": float(T), "status": "promoted" if ok else "rejected", "reason": reason})
        if ok:
            nxt = np.where((t >= T) & (t < T + period))[0]
            if len(nxt):
                p2[nxt] = np.maximum(p2[nxt], ch.predict(df.loc[nxt]))
    if retrain_log:
        reg.register_champion(dataset, "frozen_v0", str(ROOT / "models" / spec["fusion"]), {})

    span = t.max() - onset
    blocks = {"T0": t < onset, "T1": (t >= onset) & (t < onset + span / 2), "T2": t >= onset + span / 2}
    out = {"status": "ok", "dataset": dataset, "synthetic": True, "onset": int(onset), "calibrated_champion": calibrated,
           "systems": {}, "retrain_cycles": retrain_log}
    for name, p in (("frozen", p0), ("memory_only", p1), ("memory_plus_retrain", p2)):
        thr = _threshold(y[blocks["T0"]], p[blocks["T0"]])
        res = {b: _block_metrics(y[m], p[m], a[m], thr) for b, m in blocks.items() if m.any()}
        out["systems"][name] = {"threshold_from_T0": thr, "blocks": res,
                                "time_to_detect": _time_to_detect(t, y, p, thr, newmask, onset)}
    return out


if __name__ == "__main__":
    REP.mkdir(parents=True, exist_ok=True)
    preview = {}
    for ds in ("paysim", "ieee"):
        try:
            preview[ds] = evaluate_drift_systems(ds)
        except Exception as e:  # noqa: BLE001
            preview[ds] = {"status": "error", "error": f"{type(e).__name__}: {e}"[:300]}
        print(ds, preview[ds].get("status"), preview[ds].get("reason", preview[ds].get("error", "")))
    (REP / "m8_drift_preview.json").write_text(json.dumps(preview, indent=2, default=float), encoding="utf-8")
