"""M8-Part2 : boucle de ré-entraînement et recalibration (D-12).

Hypothèses (à documenter dans le rapport) :
- les coûts d'évaluation utilisent les hypothèses provisoires de M1 : FN = montant + 15, FP = 5 ;
- les features sont numériques (les colonnes non numériques sont converties ou mises à NaN) ;
- l'échantillon d'audit (1 %) est un hachage déterministe du case_id.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score

from src.memory.promotion import ModelRegistry

ROOT = Path(__file__).resolve().parents[2]
PERIOD = {"ieee": 604800, "paysim": 168}          # une "semaine" simulée (secondes / steps)
LABEL_DELAY = {"ieee": 604800, "paysim": 72}      # repris de configs/global.yaml
FN_FEE, FP_COST = 15.0, 5.0                        # hypothèses provisoires (M1)


def _num(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    data = {}
    for c in cols:
        if c in df.columns:
            data[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        else:
            data[c] = pd.Series(np.nan, index=df.index)
    return pd.DataFrame(data, index=df.index)


def evaluate_scores(y, p, amounts) -> dict:
    """pr_auc + expected_cost (coût réalisé de la règle coût-optimale, sans seuil réglé sur ces données)."""
    y, p, a = np.asarray(y).astype(int), np.asarray(p, dtype=float), np.asarray(amounts, dtype=float)
    alert = p * (a + FN_FEE) > (1 - p) * FP_COST
    cost = float(np.where((y == 1) & ~alert, a + FN_FEE, 0.0).sum() + FP_COST * ((y == 0) & alert).sum())
    pr = float(average_precision_score(y, p)) if y.sum() > 0 else 0.0
    return {"pr_auc": pr, "expected_cost": cost, "alert_rate": float(alert.mean()) if len(y) else 0.0, "n": int(len(y))}


class Challenger:
    def __init__(self, model, calibrator, cols: list[str]):
        self.model, self.calibrator, self.cols = model, calibrator, cols

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        raw = self.model.predict_proba(_num(df, self.cols))[:, 1]
        return self.calibrator.predict(raw) if self.calibrator is not None else raw

    def save(self, out_dir: Path) -> None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        self.model.booster_.save_model(str(out / "model.txt"))
        joblib.dump(self.calibrator, out / "calibrator.joblib")
        (out / "feature_cols.json").write_text(json.dumps({"columns": self.cols}), encoding="utf-8")


def fit_and_calibrate(train_df: pd.DataFrame, calib_df: pd.DataFrame, feature_cols: list[str],
                      label_col: str, seed: int = 42, n_estimators: int = 300) -> Challenger:
    """LightGBM sur train_df, calibration isotonique sur calib_df (jamais sur les données d'entraînement)."""
    y = train_df[label_col].astype(int)
    if y.nunique() < 2:
        raise ValueError("train_df needs both classes")
    model = LGBMClassifier(n_estimators=n_estimators, learning_rate=0.05, num_leaves=31,
                           class_weight="balanced", random_state=seed, n_jobs=-1, verbose=-1)
    model.fit(_num(train_df, feature_cols), y)
    cal = None
    yc = calib_df[label_col].astype(int)
    if len(calib_df) and yc.nunique() == 2:
        raw = model.predict_proba(_num(calib_df, feature_cols))[:, 1]
        cal = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw, yc)
    return Challenger(model, cal, list(feature_cols))


def select_training_cases(records, t_week: int, audit_rate: float = 0.01, seed: int = 42) -> list:
    """Cas du CaseStore utilisables à T_week.

    - label_time <= t_week (aucune fuite) ;
    - HOLD/BLOCK : tous gardés (résultat analyste rapide) ;
    - APPROVE/CHALLENGE : tous les positifs (rétrofacturations) + 1 % des négatifs (audit aléatoire),
      pour limiter le biais de sélection des labels.
    """
    kept = []
    for r in records:
        if r.label_time is None or r.label_time > t_week or r.analyst_label is None:
            continue
        action = getattr(getattr(r, "decision", None), "action", None)
        if action in ("HOLD", "BLOCK") or int(r.analyst_label) == 1:
            kept.append(r)
            continue
        h = int(hashlib.sha256(f"{seed}:{r.case_id}".encode()).hexdigest(), 16) % 10000
        if h < audit_rate * 10000:
            kept.append(r)
    return kept


def cases_to_frame(records, time_col: str = "event_time", label_col: str = "isFraud") -> pd.DataFrame:
    """Aplati les preuves (comportement + graphe) des CaseRecord en lignes numériques."""
    rows = []
    for r in records:
        row: dict[str, Any] = {"case_id": r.case_id, time_col: r.event_time, label_col: int(r.analyst_label),
                               "label_time": r.label_time}
        for ev in (r.behavior_evidence, r.graph_evidence):
            if ev is None:
                continue
            d = ev.model_dump() if hasattr(ev, "model_dump") else dict(ev)
            for k, v in d.items():
                if isinstance(v, (bool, int, float)):
                    row[k] = float(v)
        if r.risk_assessment is not None:
            row["p_fraud"] = float(r.risk_assessment.p_fraud)
        rows.append(row)
    return pd.DataFrame(rows)


class RetrainPipeline:
    def __init__(self, dataset: str, registry: ModelRegistry | None = None, store=None,
                 audit_rate: float = 0.01, seed: int = 42, models_dir: Path | None = None,
                 rolling_window_periods: int | None = None):
        self.dataset, self.store = dataset, store
        self.registry = registry or ModelRegistry()
        self.audit_rate, self.seed = audit_rate, seed
        self.models_dir = Path(models_dir) if models_dir else ROOT / "models" / "challengers"
        self.window = rolling_window_periods
        self.period = PERIOD[dataset]

    def run_cycle(self, t_week: int, base_df: pd.DataFrame, feature_cols: list[str], time_col: str,
                  label_col: str, amount_col: str, version: str,
                  champion_predict: Callable[[pd.DataFrame], np.ndarray] | None = None,
                  save: bool = True) -> dict:
        delay = LABEL_DELAY[self.dataset]
        pool = base_df[base_df[time_col] < t_week].copy()
        if "label_time" not in pool.columns:
            pool["label_time"] = pool[time_col] + delay
        if self.store is not None:
            recs = select_training_cases(self.store.get_labeled_cases_as_of(self.dataset, t_week),
                                         t_week, self.audit_rate, self.seed)
            if recs:
                extra = cases_to_frame(recs, time_col, label_col)
                if amount_col not in extra.columns:
                    extra[amount_col] = 0.0
                pool = pd.concat([pool, extra], ignore_index=True)
        pool = pool[pool["label_time"] <= t_week].sort_values(time_col)

        recent_start = t_week - self.period
        train = pool[pool[time_col] < recent_start]
        if self.window:
            train = train[train[time_col] >= t_week - self.window * self.period]
        recent = pool[pool[time_col] >= recent_start]
        half = len(recent) // 2
        calib, held = recent.iloc[:half], recent.iloc[half:]    # calibration puis évaluation, sans recouvrement
        if train[label_col].nunique() < 2 or len(held) == 0 or held[label_col].sum() == 0:
            return {"status": "skipped", "t_week": t_week, "reason": "not enough labeled data"}

        ch = fit_and_calibrate(train, calib, feature_cols, label_col, self.seed)
        ch_metrics = evaluate_scores(held[label_col], ch.predict(held), held[amount_col])
        path = ""
        if save:
            out = self.models_dir / f"{self.dataset}_{version}"
            ch.save(out)
            path = str(out)
        if champion_predict is None or self.registry.active(self.dataset) is None:
            self.registry.register_champion(self.dataset, version, path, ch_metrics)
            return {"status": "initial_champion", "t_week": t_week, "version": version, "metrics": ch_metrics}
        champ_metrics = evaluate_scores(held[label_col], champion_predict(held), held[amount_col])
        promoted, reason = self.registry.consider(self.dataset, version, path, champ_metrics, ch_metrics, t_week)
        return {"status": "promoted" if promoted else "rejected", "t_week": t_week, "version": version,
                "reason": reason, "champion_metrics": champ_metrics, "challenger_metrics": ch_metrics}
