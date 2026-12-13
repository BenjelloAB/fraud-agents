"""Unit tests for src/tools/risk_evaluator.py and the masked-graph helpers (tiny synthetic bundle, no real data)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from lightgbm import LGBMClassifier

from src.contracts.schemas import ACTIONS, BehaviorEvidence, Case, GraphEvidence, RiskAssessment, ToolError
from src.models import fusion as fu
from src.models.behavior import build_cat_maps, make_X
from src.policy.cost_matrix import decide_cost_optimal
from src.tools import risk_evaluator as re_

BASE, BEH = ["amt", "cat"], ["vel", "flag"]
N = 1500


def _frame(rng) -> pd.DataFrame:
    df = pd.DataFrame({"amt": rng.gamma(2, 50, N), "cat": rng.choice(["a", "b", "c"], N),
                       "vel": rng.poisson(2, N).astype(float), "flag": rng.random(N) < 0.2})
    df["g_entity_is_new"] = rng.integers(0, 2, N)
    df["g_component_size"] = rng.integers(1, 30, N)
    df["g_component_fraud_ratio"] = rng.random(N) ** 3
    df["g_community_fraud_rate"] = rng.random(N) ** 3
    df["g_known_fraud_neighbors_1hop"] = rng.integers(0, 3, N)
    df["g_known_fraud_neighbors_2hop"] = rng.integers(0, 5, N)
    df["g_hops_to_known_fraud"] = np.where(rng.random(N) < 0.7, np.nan, rng.integers(1, 4, N)).astype(float)
    df["g_pagerank"] = rng.random(N) * 0.01
    df["g_in_degree"] = rng.integers(0, 10, N)
    df["g_embedding_similarity_to_fraud"] = rng.random(N) * 2 - 1
    df["g_suspicious_pattern"] = rng.choice(fu.PATTERN_CATS, N, p=[0.8, 0.1, 0.05, 0.05])
    df[fu.GRAPH_AVAIL] = np.int8(1)
    logit = -3 + 0.01 * df["amt"] + 0.3 * df["vel"] + 4.0 * df["g_component_fraud_ratio"]
    df["_y"] = (rng.random(N) < 1 / (1 + np.exp(-logit))).astype(int)
    df.index = pd.RangeIndex(1000, 1000 + N, name="TransactionID")
    return df


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(0)
    df = _frame(rng)
    cols = [*BASE, *BEH, *fu.GRAPH_COLS, fu.GRAPH_AVAIL]
    cats = build_cat_maps(df, [*BASE, *BEH])
    cats[fu.PATTERN_COL] = list(fu.PATTERN_CATS)
    X, y = make_X(df, cols, cats), df["_y"].to_numpy()
    Xa, ya, _ = fu.masked_training_set(X.iloc[:1000], y[:1000], np.ones(1000), 0.30, 42)
    model = LGBMClassifier(n_estimators=60, learning_rate=0.1, num_leaves=15, class_weight="balanced",
                           random_state=42, n_jobs=1, verbose=-1).fit(Xa, ya)
    Xv = X.iloc[1000:]
    yv = y[1000:]
    rawv = {"full": model.predict_proba(Xv)[:, 1], "behavior_only": model.predict_proba(fu.mask_graph(Xv))[:, 1]}
    method, cals, _ = fu.fit_calibrators(rawv, yv, np.arange(len(yv)))
    meta = {"model_version": fu.MODEL_VERSION, "calibration": method, "families": fu.family_map(BASE, BEH)}
    bundle = fu.FusionBundle(model.booster_, cols, cats, cals, meta)
    store = re_.FeatureStore("ieee", frame=df[[*BASE, *BEH]])
    rt = re_.Runtime(bundles={"ieee": bundle}, stores={"ieee": store})
    return {"df": df, "bundle": bundle, "rt": rt, "X": X}


def case(tid="1005", entity="e1", amount=120.0, t=500_000) -> Case:
    return Case(case_id="c1", dataset="ieee", transaction_id=tid, entity_id=entity, amount=amount, event_time=t)


def beh(entity="e1", as_of=400_000) -> BehaviorEvidence:
    return BehaviorEvidence(entity_id=entity, velocity_1h=0, velocity_24h=1, velocity_7d=2, anomaly_score=0.1,
                            behavior_prob=0.2, as_of_time=as_of)


def gra(entity="e1", ratio=0.0, as_of=400_000, **kw) -> GraphEvidence:
    return GraphEvidence(entity_id=entity, snapshot_id="s1", as_of_time=as_of, component_fraud_ratio=ratio, **kw)


# ------------------------------------------------------------------------------- mode + contract
def test_full_mode_when_graph_present(world):
    out = re_.risk_evaluator(case(), beh(), gra(), runtime=world["rt"])
    assert isinstance(out, RiskAssessment) and out.mode == "full"


def test_behavior_only_when_graph_none_does_not_raise(world):
    out = re_.risk_evaluator(case(), beh(), None, runtime=world["rt"])
    assert isinstance(out, RiskAssessment) and out.mode == "behavior_only"


@pytest.mark.parametrize("graph", [None, "g"])
@pytest.mark.parametrize("tid", ["1000", "1005", "1100", "1499"])
def test_cost_optimal_is_argmin_and_p_in_range(world, tid, graph):
    g = gra(ratio=0.7) if graph else None
    for amount in (0.0, 35.0, 900.0):
        out = re_.risk_evaluator(case(tid, amount=amount), beh(), g, runtime=world["rt"])
        assert isinstance(out, RiskAssessment)
        assert 0.0 <= out.p_fraud <= 1.0
        costs = out.expected_cost_by_action
        assert set(costs) == set(ACTIONS) and all(c >= 0 for c in costs.values())
        assert costs[out.cost_optimal_action] == min(costs.values())          # argmin of expected_cost_by_action
        ref_costs, ref_best, ref_margin = decide_cost_optimal(out.p_fraud, amount, "ieee")
        assert out.cost_optimal_action == ref_best and costs == ref_costs
        assert out.cost_margin_to_second_best == pytest.approx(ref_margin)
        assert out.cost_margin_to_second_best >= 0


def test_graph_changes_full_but_not_behavior_only(world):
    lo = re_.risk_evaluator(case(), beh(), gra(ratio=0.0), runtime=world["rt"])
    hi = re_.risk_evaluator(case(), beh(), gra(ratio=0.95), runtime=world["rt"])
    b1 = re_.risk_evaluator(case(), beh(), None, runtime=world["rt"])
    b2 = re_.risk_evaluator(case(), beh(), None, runtime=world["rt"])
    assert hi.p_fraud > lo.p_fraud
    assert b1.p_fraud == b2.p_fraud                                              # deterministic


def test_shap_outputs(world):
    out = re_.risk_evaluator(case(), beh(), gra(ratio=0.5), runtime=world["rt"])
    assert len(out.top_shap_features) == 5
    mags = [abs(v) for _, v in out.top_shap_features]
    assert mags == sorted(mags, reverse=True)
    assert set(out.shap_by_family) == set(fu.FAMILIES)
    assert out.model_version == "fusion_v1" and out.cost_matrix_version == "v1"


def test_shap_contributions_sum_to_margin(world):
    b, X = world["bundle"], world["X"].iloc[:50]
    c = np.asarray(b.booster.predict(X, pred_contrib=True))
    raw = b.raw(X)
    np.testing.assert_allclose(c.sum(axis=1), np.log(raw / (1 - raw)), atol=1e-6)


# ---------------------------------------------------------------------------------------- errors
def test_unknown_transaction_is_tool_error(world):
    out = re_.risk_evaluator(case("999999"), beh(), None, runtime=world["rt"])
    assert isinstance(out, ToolError) and out.error_type == "feature_lookup_miss" and not out.retryable


def test_entity_mismatch_and_temporal_leak(world):
    assert re_.risk_evaluator(case(), beh("other"), None, runtime=world["rt"]).error_type == "validation_error"
    assert re_.risk_evaluator(case(), beh(as_of=600_000), None, runtime=world["rt"]).error_type == "temporal_leak"
    assert re_.risk_evaluator(case(), beh(), gra(as_of=600_000), runtime=world["rt"]).error_type == "temporal_leak"


def test_missing_model_is_tool_error(tmp_path):
    out = re_.risk_evaluator(case(), beh(), None, runtime=re_.Runtime(root=tmp_path))
    assert isinstance(out, ToolError) and out.error_type == "model_unavailable"


# ------------------------------------------------------------------ evidence mapping / masking
def test_graph_mapping_covers_graph_cols_exactly():
    g = gra(ratio=0.4, entity_is_new=True, hops_to_known_fraud=None, embedding_similarity_to_fraud=None,
            suspicious_pattern="mule_chain", component_size=7)
    f = re_.graph_evidence_to_features(g)
    assert set(f) == set(fu.GRAPH_COLS) and "g_account_lifetime" not in f
    assert f["g_entity_is_new"] == 1 and f["g_component_size"] == 7 and np.isnan(f["g_hops_to_known_fraud"])
    assert f["g_embedding_similarity_to_fraud"] == 0.0 and f["g_suspicious_pattern"] == "mule_chain"
    assert "g_component_id" not in f and "g_community_id" not in f


def test_assemble_row_masks_graph_when_unused(world):
    b, store = world["bundle"], world["rt"].store("ieee")
    r = re_.assemble_row(store.row("1005"), b, gra(ratio=0.9), use_graph=False)
    assert r[fu.GRAPH_AVAIL].iloc[0] == 0 and r[fu.GRAPH_COLS].isna().all().all()
    r2 = re_.assemble_row(store.row("1005"), b, gra(ratio=0.9), use_graph=True)
    assert r2[fu.GRAPH_AVAIL].iloc[0] == 1 and r2["g_component_fraud_ratio"].iloc[0] == 0.9


def test_masked_training_set_fraction_and_state(world):
    X = world["X"].iloc[:1000]
    y = world["df"]["_y"].to_numpy()[:1000]
    Xa, ya, k = fu.masked_training_set(X, y, np.ones(1000), 0.30, 42)
    assert k == 300 and len(Xa) == 1000 and len(ya) == 1000 and ya.sum() == y.sum()
    masked = Xa[fu.GRAPH_AVAIL].to_numpy() == 0
    assert masked.sum() == 300
    assert Xa.loc[masked, fu.GRAPH_COLS].isna().all().all()                 # ALL graph columns NaN when masked
    assert Xa.loc[~masked, fu.GRAPH_COLS[:3]].notna().all().all()
    # rows natively without a graph are never counted in the masking pool
    avail = np.r_[np.ones(500), np.zeros(500)]
    _, _, k2 = fu.masked_training_set(X, y, avail, 0.30, 42)
    assert k2 == 150


def test_bundle_roundtrip(world, tmp_path):
    b = world["bundle"]
    fu.save_bundle(b, tmp_path / "m")
    for f in ("model.txt", "calibrator.joblib", "feature_cols.json", "meta.json"):
        assert (tmp_path / "m" / f).exists()
    b2 = fu.load_bundle(tmp_path / "m")
    X = world["X"].iloc[:40]
    for mode in fu.MODES:
        np.testing.assert_allclose(b.calibrated(X, mode), b2.calibrated(X, mode), atol=1e-9)


def test_format_risk_card_deterministic(world):
    out = re_.risk_evaluator(case(), beh(), gra(ratio=0.6), runtime=world["rt"])
    c1, c2 = re_.format_risk_card(out), re_.format_risk_card(out)
    assert c1 == c2
    assert c1["cost_optimal_action"] == out.cost_optimal_action == c1["action_ranking"][0]
    assert c1["second_best_action"] == c1["action_ranking"][1]
    assert set(c1["expected_cost_by_action"]) == set(ACTIONS) and c1["graph_used"] is True
    assert len(c1["top_shap_features"]) == 5 and set(c1["shap_by_family"]) == set(fu.FAMILIES)


def test_supervised_model_outputs_are_excluded_from_behavior_features():
    # M2's replay table stores the behavior model's in-sample outputs next to the real features
    for leaky in ("behavior_prob", "shap1_name", "shap1_val", "shap2_val", "shap3_name", "top_shap", "pred_score"):
        assert fu.is_model_output_column(leaky), leaky
    for ok in ("anomaly_score", "velocity_1h", "velocity_24h", "has_history", "amount_zscore", "new_device",
               "time_since_last_tx", "predecessor_count"):
        assert not fu.is_model_output_column(ok), ok
