from __future__ import annotations
import json
from pathlib import Path
import joblib, numpy as np, pandas as pd
from lightgbm import LGBMClassifier, early_stopping
from sklearn.ensemble import IsolationForest
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from src.eval.metrics import compute_classification_metrics

ROOT = Path(__file__).resolve().parents[2]
BAL_RAW = ["oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"]


def _hi(r):
    if isinstance(r, dict):
        for k in ("max", "end", "to", "hi"):
            if k in r:
                return r[k]
        return list(r.values())[-1]
    return r[-1]


def assign_split(times, split):
    tr, va = _hi(split["train_time_range"]), _hi(split["val_time_range"])
    return np.where(times <= tr, "train", np.where(times <= va, "val", "test"))


def base_columns(df, dataset, with_bal=True):
    if dataset == "ieee":
        drop = {"TransactionID", "isFraud", "entity_id", "TransactionDT", "is_singleton_entity"}
    else:
        drop = {"nameOrig", "nameDest", "isFlaggedFraud", "isFraud", "tx_id"} | (set() if with_bal else set(BAL_RAW))
    return [c for c in df.columns if c not in drop]


def _is_cat(s):
    return not (pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s))


def build_cat_maps(train_df, cols):
    return {c: [str(x) for x in pd.unique(train_df[c].dropna())] for c in cols if _is_cat(train_df[c])}


def make_X(df, cols, cat_maps):
    X = df[cols].copy()
    for c in cols:
        if c in cat_maps:
            X[c] = pd.Categorical(X[c].astype("object").map(lambda v: None if v is None or v != v else str(v)), categories=cat_maps[c])
        elif pd.api.types.is_bool_dtype(X[c]):
            X[c] = X[c].astype("int8")
    return X


class ProbCalibrator:
    """Isotonique ou Platt sur la proba brute du modÃ¨le (ajustÃ© sur val uniquement)."""
    def __init__(self, method):
        self.method, self.m = method, None

    @staticmethod
    def _logit(p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def fit(self, p, y):
        if self.method == "isotonic":
            self.m = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(p, y)
        else:
            self.m = LogisticRegression(C=1e6, max_iter=1000).fit(self._logit(p), y)
        return self

    def predict(self, p):
        return self.m.predict(p) if self.method == "isotonic" else self.m.predict_proba(self._logit(p))[:, 1]


def _find(d, key, prefer=("test",)):
    if isinstance(d, dict):
        for p in prefer:
            if isinstance(d.get(p), dict):
                r = _find(d[p], key, prefer)
                if r is not None:
                    return r
        if isinstance(d.get(key), (int, float)):
            return d[key]
        for v in d.values():
            r = _find(v, key, prefer)
            if r is not None:
                return r
    return None


def _metrics(y, p, a, thr=None):
    m = compute_classification_metrics(y, p, a, thresholds=thr)
    return m, (m.get("thresholds") or {k: v for k, v in m.items() if str(k).startswith("thr_")})


def train_variant(df, cols, y, split, amounts, entity, tag, m1_json: Path | None, seed=42):
    tr, va, te = (split == "train"), (split == "val"), (split == "test")
    cat_maps = build_cat_maps(df[tr], cols)
    X = make_X(df, cols, cat_maps)
    model = LGBMClassifier(n_estimators=1000, learning_rate=0.05, num_leaves=63, class_weight="balanced",
                           random_state=seed, n_jobs=-1, verbose=-1)
    model.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], eval_metric="average_precision",
              callbacks=[early_stopping(50, verbose=False)])
    ev = np.where(va | te)[0]
    raw = np.full(len(df), np.nan); raw[ev] = model.predict_proba(X.iloc[ev])[:, 1]
    best = None
    for meth in ("isotonic", "sigmoid"):
        cal = ProbCalibrator(meth).fit(raw[va], y[va])
        b = brier_score_loss(y[va], cal.predict(raw[va]))
        if best is None or b < best[0]:
            best = (b, meth, cal)
    brier_val, meth, cal = best
    prob = np.full(len(df), np.nan); prob[ev] = cal.predict(raw[ev])
    mv, thr = _metrics(y[va], prob[va], amounts[va])               # seuils choisis sur VAL
    mt, _ = _metrics(y[te], prob[te], amounts[te], thr)            # TEST Ã©valuÃ© une seule fois
    codes = pd.factorize(pd.Series(entity))[0]
    new = te & ~np.isin(codes, codes[tr])
    mnew = _metrics(y[new], prob[new], amounts[new], thr)[0] if new.sum() > 50 and y[new].sum() > 0 else None
    lift = {}
    if m1_json is not None and m1_json.exists():
        base = json.loads(m1_json.read_text())
        for k in ("pr_auc", "recall_at_90_precision", "fpr_legit", "brier"):
            b0, b1 = _find(base, k), _find(mt, k)
            lift["delta_" + k] = None if b0 is None or b1 is None else b1 - b0
    out = ROOT / "models" / f"behavior_{tag}"; out.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(out / "model.txt"))
    joblib.dump(cal, out / "calibrator.joblib")
    (out / "feature_cols.json").write_text(json.dumps({"columns": cols, "categories": cat_maps, "calibration": meth}))
    imp = sorted(zip(cols, model.booster_.feature_importance("gain")), key=lambda x: -x[1])[:20]
    report = {"tag": tag, "calibration": meth, "val_brier": brier_val, "best_iteration": int(model.best_iteration_ or 0),
              "val": mv, "test": mt, "test_new_entities_only": mnew, "lift_vs_m1": lift,
              "top_features_gain": [(a, float(b)) for a, b in imp]}
    return dict(model=model, X=X, prob=prob, report=report)


def fit_iforest(F, split, tag):
    tr, va = split == "train", split == "val"
    Fn = F.astype(float).fillna(-1)
    idx = np.where(tr)[0]
    if len(idx) > 500000:
        idx = np.random.default_rng(42).choice(idx, 500000, replace=False)
    m = IsolationForest(n_estimators=200, contamination=0.035, random_state=42, n_jobs=1).fit(Fn.iloc[idx])
    raw = np.concatenate([-m.score_samples(Fn.iloc[s:s + 500000]) for s in range(0, len(Fn), 500000)])
    lo, hi = raw[va].min(), raw[va].max()
    score = np.clip((raw - lo) / (hi - lo + 1e-12), 0, 1)
    out = ROOT / "models" / f"isolation_forest_{tag}"; out.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": m, "cols": list(F.columns), "lo": float(lo), "hi": float(hi)}, out / "iforest.joblib")
    return score


def top_shap(model, X, names, k=3, chunk=20000):
    import shap
    ex = shap.TreeExplainer(model)
    nm = np.empty((len(X), k), dtype=object); vl = np.zeros((len(X), k), dtype=np.float32)
    names = np.asarray(names, dtype=object)
    for s in range(0, len(X), chunk):
        sv = ex.shap_values(X.iloc[s:s + chunk])
        sv = sv[1] if isinstance(sv, list) else np.asarray(sv)
        if sv.ndim == 3:
            sv = sv[..., 1]
        ix = np.argsort(-np.abs(sv), axis=1)[:, :k]
        nm[s:s + chunk], vl[s:s + chunk] = names[ix], np.take_along_axis(sv, ix, 1)
    return nm, vl


def shap_png(model, X_sample, path):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt, shap
    sv = shap.TreeExplainer(model).shap_values(X_sample)
    sv = sv[1] if isinstance(sv, list) else (sv[..., 1] if np.asarray(sv).ndim == 3 else sv)
    shap.summary_plot(sv, X_sample, show=False, max_display=20)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout(); plt.savefig(path, dpi=120); plt.close()

