"""M8-Part2 : registre de modèles, promotion champion/challenger, rollback (D-12)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "models" / "registry" / "registry.json"
LOG_PATH = ROOT / "reports" / "metrics" / "m8_retrain_log.json"


def _default(o: Any):
    if isinstance(o, (np.floating, np.integer)):
        return float(o)
    return str(o)


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=_default), encoding="utf-8")


def _read_json(path: Path, default: Any) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default
    return default

    
def _rel(p) -> str:
    """Chemin relatif à la racine du repo (portable Windows -> Colab)."""
    try:
        return Path(p).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)

def metric(m: dict, key: str) -> float:
    """Cherche `key` au premier niveau, puis dans les sous-dictionnaires."""
    v = m.get(key)
    if isinstance(v, (int, float)):
        return float(v)
    for sub in m.values():
        if isinstance(sub, dict):
            try:
                return metric(sub, key)
            except KeyError:
                continue
    raise KeyError(key)


def promote_if_better(champion_metrics: dict, challenger_metrics: dict,
                      max_cost_tolerance: float = 1.02,
                      min_pr_auc_delta: float = -0.005) -> tuple[bool, str]:
    """Promeut le challenger seulement s'il est non inférieur sur pr_auc ET expected_cost."""
    d_pr = metric(challenger_metrics, "pr_auc") - metric(champion_metrics, "pr_auc")
    if d_pr < min_pr_auc_delta:
        return False, f"rejected: delta_pr_auc={d_pr:.4f} < {min_pr_auc_delta}"
    c0, c1 = metric(champion_metrics, "expected_cost"), metric(challenger_metrics, "expected_cost")
    if c1 > c0 * max_cost_tolerance + 1e-12:
        return False, f"rejected: expected_cost {c1:.2f} > {max_cost_tolerance} x {c0:.2f}"
    return True, f"promoted: delta_pr_auc={d_pr:.4f}, cost {c0:.2f} -> {c1:.2f}"


class ModelRegistry:
    """registry.json : {dataset: {active, history[], versions{}}}. Chaque cycle est journalisé."""

    def __init__(self, path: Path = REGISTRY_PATH, log_path: Path = LOG_PATH):
        self.path, self.log_path = Path(path), Path(log_path)

    def _load(self) -> dict:
        return _read_json(self.path, {})

    def _log(self, entry: dict) -> None:
        log = _read_json(self.log_path, [])
        log.append(entry)
        _write_json(self.log_path, log)

    def active(self, dataset: str) -> str | None:
        return self._load().get(dataset, {}).get("active")

    def register_champion(self, dataset: str, version: str, model_path: str, metrics: dict | None = None) -> None:
        data = self._load()
        d = data.setdefault(dataset, {"active": None, "history": [], "versions": {}})
        if d["active"] is not None and d["active"] != version:
            d["history"].append(d["active"])
        d["versions"][version] = {"model_path": _rel(model_path), "metrics": metrics or {}}
        d["active"] = version
        _write_json(self.path, data)

    def consider(self, dataset: str, version: str, model_path: str, champion_metrics: dict,
                 challenger_metrics: dict, t_week: int | float | None = None,
                 max_cost_tolerance: float = 1.02, min_pr_auc_delta: float = -0.005) -> tuple[bool, str]:
        ok, reason = promote_if_better(champion_metrics, challenger_metrics, max_cost_tolerance, min_pr_auc_delta)
        data = self._load()
        d = data.setdefault(dataset, {"active": None, "history": [], "versions": {}})
        d["versions"][version] = {"model_path": _rel(model_path), "metrics": challenger_metrics, "promoted": ok}
        if ok:
            if d["active"] is not None:
                d["history"].append(d["active"])
            d["active"] = version
        _write_json(self.path, data)
        self._log({"event": "cycle", "dataset": dataset, "t_week": t_week, "challenger": version,
                   "promoted": ok, "reason": reason, "champion_metrics": champion_metrics,
                   "challenger_metrics": challenger_metrics, "active_after": d["active"]})
        return ok, reason

    def rollback(self, dataset: str) -> str:
        data = self._load()
        d = data.get(dataset)
        if not d or not d["history"]:
            raise ValueError(f"no previous champion for {dataset}")
        failed = d["active"]
        d["active"] = d["history"].pop()
        _write_json(self.path, data)
        self._log({"event": "rollback", "dataset": dataset, "from": failed, "to": d["active"]})
        return d["active"]
