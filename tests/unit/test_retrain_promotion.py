from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src.memory.promotion import ModelRegistry, promote_if_better
from src.memory.retrain import evaluate_scores, fit_and_calibrate, select_training_cases

CHAMP = {"pr_auc": 0.50, "expected_cost": 100.0}


def _reg(tmp_path):
    return ModelRegistry(tmp_path / "registry.json", tmp_path / "log.json")


def test_rule_rejects_degraded_and_accepts_improved():
    assert not promote_if_better(CHAMP, {"pr_auc": 0.40, "expected_cost": 90.0})[0]
    assert not promote_if_better(CHAMP, {"pr_auc": 0.55, "expected_cost": 110.0})[0]
    assert promote_if_better(CHAMP, {"pr_auc": 0.55, "expected_cost": 95.0})[0]
    assert promote_if_better(CHAMP, {"pr_auc": 0.497, "expected_cost": 100.0})[0]   # dans la tolérance


def test_registry_promote_reject_rollback(tmp_path):
    reg = _reg(tmp_path)
    reg.register_champion("ieee", "v1", "models/v1", CHAMP)
    ok, _ = reg.consider("ieee", "v2", "models/v2", CHAMP, {"pr_auc": 0.30, "expected_cost": 200.0})
    assert not ok and reg.active("ieee") == "v1"
    ok, _ = reg.consider("ieee", "v3", "models/v3", CHAMP, {"pr_auc": 0.60, "expected_cost": 90.0})
    assert ok and reg.active("ieee") == "v3"
    assert reg.rollback("ieee") == "v1" and reg.active("ieee") == "v1"
    assert (tmp_path / "log.json").exists()


def test_rollback_without_history_raises(tmp_path):
    reg = _reg(tmp_path)
    reg.register_champion("ieee", "v1", "m", {})
    with pytest.raises(ValueError):
        reg.rollback("ieee")


def _rec(i, label, action, label_time=10):
    return SimpleNamespace(case_id=f"c{i}", label_time=label_time, analyst_label=label,
                           decision=SimpleNamespace(action=action), event_time=1,
                           behavior_evidence=None, graph_evidence=None, risk_assessment=None)


def test_audit_sampling_and_no_future_labels():
    recs = [_rec(i, 0, "APPROVE") for i in range(5000)]
    recs += [_rec(10_000 + i, 0, "HOLD") for i in range(100)]
    recs += [_rec(20_000 + i, 1, "APPROVE") for i in range(30)]
    recs += [_rec(30_000, 1, "BLOCK", label_time=999)]                 # label du futur : exclu
    kept = select_training_cases(recs, t_week=100, audit_rate=0.01)
    ids = {r.case_id for r in kept}
    assert "c30000" not in ids
    assert sum(r.decision.action == "HOLD" for r in kept) == 100
    assert sum(r.analyst_label == 1 for r in kept) == 30
    approve_neg = sum(r.decision.action == "APPROVE" and r.analyst_label == 0 for r in kept)
    assert 20 <= approve_neg <= 90                                     # environ 1 % de 5000


def test_fit_and_calibrate_probabilities_in_range():
    rng = np.random.default_rng(0)
    n = 3000
    x = rng.normal(size=n)
    y = (x + rng.normal(scale=0.7, size=n) > 1.2).astype(int)
    df = pd.DataFrame({"f1": x, "f2": rng.normal(size=n), "isFraud": y, "amount": 50.0})
    ch = fit_and_calibrate(df.iloc[:2000], df.iloc[2000:2500], ["f1", "f2"], "isFraud", n_estimators=50)
    p = ch.predict(df.iloc[2500:])
    assert ((p >= 0) & (p <= 1)).all()
    m = evaluate_scores(df.iloc[2500:]["isFraud"], p, df.iloc[2500:]["amount"])
    assert m["pr_auc"] > 0.3 and m["expected_cost"] >= 0


def test_memory_hook_never_raises_and_validates_mode(monkeypatch):
    import src.agents.memory_hook as mh
    from src.contracts.schemas import Case

    with pytest.raises(ValueError):
        mh.make_memory_step_fn(None, retriever_mode="bogus")

    def boom(*a, **k):
        raise RuntimeError("store down")

    monkeypatch.setattr(mh, "retrieve_similar_cases", boom)
    fn = mh.make_memory_step_fn(store=None)
    case = Case(case_id="c1", dataset="ieee", transaction_id="1", entity_id="e", amount=10.0, event_time=100)
    card = fn(case, None, None)
    assert card.items == [] and card.as_of_time == 100
