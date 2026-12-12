from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path
from typing import Callable, Literal
import joblib, numpy as np, pandas as pd
from src.contracts.schemas import BehaviorEvidence, Case, ToolError
from src.features.behavioral import compute_behavioral_features

ROOT = Path(__file__).resolve().parents[2]
_ID = {"ieee": "TransactionID", "paysim": "tx_id"}
_T = {"ieee": "TransactionDT", "paysim": "step"}
_FEATS = {"ieee": ROOT / "data/processed/ieee_cis/features_behavior.parquet",
          "paysim": ROOT / "data/processed/paysim/features_behavior.parquet"}
_MODEL = {"ieee": "ieee", "paysim": "paysim_no_bal"}


@lru_cache(maxsize=2)
def _load_features(dataset: str) -> pd.DataFrame:
    return pd.read_parquet(_FEATS[dataset]).set_index(_ID[dataset])


class ModelPredictor:
    """Prédicteur par défaut : LightGBM calibré + IsolationForest + top-3 SHAP. Callable(feat_row, raw_row)->dict."""
    def __init__(self, dataset):
        import lightgbm as lgb
        self.d = _MODEL[dataset]
        mdir = ROOT / "models" / f"behavior_{self.d}"
        meta = json.loads((mdir / "feature_cols.json").read_text())
        self.cols, self.cats = meta["columns"], meta["categories"]
        self.booster, self.cal = lgb.Booster(model_file=str(mdir / "model.txt")), joblib.load(mdir / "calibrator.joblib")
        self.iso = joblib.load(ROOT / "models" / f"isolation_forest_{'ieee' if dataset == 'ieee' else 'paysim'}" / "iforest.joblib")

    def __call__(self, feat: pd.Series, raw: dict | None = None):
        from src.models.behavior import make_X
        row = {**(raw or {}), **feat.to_dict()}
        X = make_X(pd.DataFrame([{c: row.get(c, np.nan) for c in self.cols}]), self.cols, self.cats)
        p = float(self.cal.predict(self.booster.predict(X))[0])
        F = pd.DataFrame([{c: row.get(c, np.nan) for c in self.iso["cols"]}]).astype(float).fillna(-1)
        raw_s = -self.iso["model"].score_samples(F)[0]
        anom = float(np.clip((raw_s - self.iso["lo"]) / (self.iso["hi"] - self.iso["lo"] + 1e-12), 0, 1))
        sv = np.asarray(self.booster.predict(X, pred_contrib=True))[0][:-1]
        ix = np.argsort(-np.abs(sv))[:3]
        return {"behavior_prob": p, "anomaly_score": anom, "top_shap": [(self.cols[i], float(sv[i])) for i in ix]}


def _none(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else v


def _evidence(case: Case, r: dict, dataset: str) -> BehaviorEvidence:
    paysim = dataset == "paysim"
    return BehaviorEvidence(
        entity_id=case.entity_id, has_history=bool(r["has_history"]),
        velocity_1h=int(r["velocity_1h"]), velocity_24h=int(r["velocity_24h"]), velocity_7d=int(r["velocity_7d"]),
        amount_zscore=_none(None if _none(r["amount_zscore"]) is None else float(r["amount_zscore"])),
        amount_ratio_to_max=_none(None if _none(r["amount_ratio_to_max"]) is None else float(r["amount_ratio_to_max"])),
        new_device=False if paysim else bool(r["new_device"]), new_email=False if paysim else bool(r["new_email"]),
        new_address=bool(r["new_counterparty"]) if paysim else bool(r["new_address"]),   # PaySim : nouveau destinataire
        time_since_last_tx=_none(None if _none(r["time_since_last_tx"]) is None else float(r["time_since_last_tx"])),
        unusual_hour=bool(r["unusual_hour"]), top_shap_features=r["top_shap"],
        anomaly_score=float(np.clip(r["anomaly_score"], 0, 1)), behavior_prob=float(np.clip(r["behavior_prob"], 0, 1)),
        data_quality_flags=[] if r["has_history"] else ["no_prior_history"], as_of_time=int(case.event_time))


def behavior_analyst(case: Case, mode: Literal["replay", "live"] = "replay", history_df: pd.DataFrame | None = None,
                     *, features_df: pd.DataFrame | None = None, predictor: Callable | None = None,
                     raw_row: dict | None = None) -> BehaviorEvidence | ToolError:
    """Compute behavioral evidence for ONE transaction, using ONLY the entity's past (strictly earlier time).

    Input : a Case (entity_id, amount, event_time, normalized_categoricals); mode 'replay' reads precomputed features,
            mode 'live' recomputes them from history_df rows with time < case.event_time.
    Output: BehaviorEvidence (velocities 1h/24h/7d, amount z-score, novelty flags, anomaly score, calibrated
            behavior_prob, top-3 SHAP drivers). First transaction of an entity => has_history=False, z-score None.
    Does NOT: look at graph data, choose an action, compute costs, or read any free text. Never raises: returns ToolError.
    """
    ds = case.dataset
    try:
        if mode == "replay":
            f = features_df if features_df is not None else _load_features(ds)
            r = f.loc[int(case.transaction_id)].to_dict()
            r["top_shap"] = [(r[f"shap{i}_name"], float(r[f"shap{i}_val"])) for i in (1, 2, 3)
                             if r.get(f"shap{i}_name") is not None and not pd.isna(r.get(f"shap{i}_name"))]
        else:
            if history_df is None:
                raise ValueError("history_df requis en mode live")
            tc, cat = _T[ds], case.normalized_categoricals
            h = history_df[history_df[tc] < case.event_time]
            if ds == "ieee":
                h = h[h["entity_id"] == case.entity_id]
                cur = {"TransactionID": int(case.transaction_id), "entity_id": case.entity_id, "TransactionDT": case.event_time,
                       "TransactionAmt": case.amount, "DeviceInfo": cat.get("DeviceInfo"),
                       "P_emaildomain": cat.get("P_emaildomain"), "addr1": cat.get("addr1")}
            else:
                h = h[(h["nameOrig"] == case.entity_id) | (h["nameDest"] == case.counterparty_id)]
                cur = {"tx_id": int(case.transaction_id), "nameOrig": case.entity_id, "nameDest": case.counterparty_id,
                       "step": case.event_time, "amount": case.amount}
            d = pd.concat([h, pd.DataFrame([cur])], ignore_index=True)
            feat = compute_behavioral_features(d, ds).iloc[-1]
            pred = (predictor or ModelPredictor(ds))(feat, {**(raw_row or {}), **cur})
            r = {**feat.to_dict(), "behavior_prob": pred["behavior_prob"], "anomaly_score": pred["anomaly_score"],
                 "top_shap": pred["top_shap"]}
        return _evidence(case, r, ds)
    except Exception as e:  # noqa: BLE001  (contrat : jamais d'exception vers l'orchestrateur)
        return ToolError(tool="behavior_analyst", error_type=type(e).__name__, message=str(e)[:200], retryable=False)


def format_behavior_card(ev: BehaviorEvidence) -> dict:
    """Carte structurée déterministe, zéro texte libre."""
    return {"card": "behavior", "entity_id": ev.entity_id, "has_history": ev.has_history,
            "velocity": {"1h": ev.velocity_1h, "24h": ev.velocity_24h, "7d": ev.velocity_7d},
            "amount_zscore": ev.amount_zscore, "amount_ratio_to_max": ev.amount_ratio_to_max,
            "novelty": {"device": ev.new_device, "email": ev.new_email, "address": ev.new_address},
            "time_since_last_tx": ev.time_since_last_tx, "unusual_hour": ev.unusual_hour,
            "anomaly_score": round(ev.anomaly_score, 4), "behavior_prob": round(ev.behavior_prob, 4),
            "top_drivers": [(n, round(v, 4)) for n, v in ev.top_shap_features],
            "data_quality_flags": ev.data_quality_flags, "as_of_time": ev.as_of_time}