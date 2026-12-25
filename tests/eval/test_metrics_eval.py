"""Offline tests for the M10 evaluation core (no models, data or LLM needed)."""
import json
import numpy as np
import pandas as pd
import pytest

from src.eval import ablations as A
from src.eval.bootstrap import align, paired_block_bootstrap
from src.eval.injection import CHANNELS, GOALS, make_injection_suite, prompt_exposure, score_injection
from src.eval.replay import (ACTIONS, expected_costs, in_guard_band, cost_params, llm_variance, provenance, read_jsonl,
                             realised_cost, replay, resolve_llm_mode, rule_policy, stratified_sample, weighted_system_metrics)
from src.eval.report_tables import REGISTRY, render_index
from src.eval.segments import segment_report


def population(n=20000, seed=0):
    r = np.random.default_rng(seed)
    y = (r.random(n) < 0.03).astype(int)
    return pd.DataFrame({"case_id": [f"c{i}" for i in range(n)], "y": y, "amount": r.gamma(2, 80, n),
                         "score": np.clip(r.beta(1, 20, n) + 0.5 * y * r.random(n), 0, 1)})


def test_sampler_counts_weights_and_unbiasedness():
    pop = population()
    s = stratified_sample(pop, score_col="score", gray=(0.1, 0.3), seed=1)
    assert (s["y"] == 1).sum() == 300 and s["stratum"].eq("gray").sum() <= 300 and len(s) <= 1000
    assert s["case_id"].is_unique and (s["w"] >= 1).all()
    # Horvitz-Thompson: weighted counts reproduce population counts (unbiased over repeated draws)
    ests = [stratified_sample(pop, score_col="score", gray=(0.1, 0.3), seed=k) for k in range(60)]
    tp = pop.y.sum(); fp = ((pop.y == 0) & (pop.score > 0.2)).sum()
    assert abs(np.mean([e.loc[e.y == 1, "w"].sum() for e in ests]) - tp) / tp < 0.01
    assert abs(np.mean([e.loc[(e.y == 0) & (e.score > 0.2), "w"].sum() for e in ests]) - fp) / fp < 0.05
    assert abs(np.mean([e["w"].sum() for e in ests]) - len(pop)) / len(pop) < 0.03


def test_cost_model_policy_and_guard_band():
    P = cost_params("ieee")
    assert realised_cost("APPROVE", 0, 100, P) == 0 and realised_cost("APPROVE", 1, 100, P) == 100 + P["chargeback_fee"]
    assert rule_policy(0.0005, 50, "ieee")["action"] == "APPROVE"
    assert rule_policy(0.99, 5000, "ieee")["action"] in ("HOLD", "BLOCK")
    for p, a in ((0.02, 30.0), (0.4, 800.0)):
        d = rule_policy(p, a, "paysim"); c = d["expected_costs"]
        assert d["action"] == min(c, key=lambda k: (c[k], ACTIONS.index(k))) and d["margin"] >= 0
    c = expected_costs(0.01, 50, P)
    assert in_guard_band("BLOCK", c, P) and in_guard_band(min(c, key=c.get), c, P)


def recs(n=200, seed=0, action_fn=None, w=1.0):
    r = np.random.default_rng(seed); out = []
    for i in range(n):
        y = int(r.random() < 0.1); p = float(np.clip(r.beta(1, 8) + 0.5 * y, 0, 1))
        a = rule_policy(p, 100.0, "ieee")["action"]
        out.append({"case_id": f"c{i}", "dataset": "ieee", "y": y, "amount": 100.0, "day": i % 10, "p_fraud": p,
                    "action": action_fn(i, a) if action_fn else a, "w": w, "tokens": 500, "llm_calls": 2,
                    "latency_ms": 100.0 + i, "status": "ok", "human_required": a in ("HOLD", "BLOCK"),
                    "seg": {"ProductCD": "W" if i % 2 else "C", "DeviceType": "mobile"}})
    return out


def test_weighted_metrics_and_paired_bootstrap():
    rs = recs()
    m = weighted_system_metrics(rs)
    assert m["n"] == 200 and 0 <= m["weighted_alert_rate"] <= 1 and m["weighted_tokens_per_1k_cases"] == 500 * 1000
    doubled = [{**r, "w": 5.0} for r in rs]
    assert weighted_system_metrics(doubled)["weighted_expected_cost_total"] == pytest.approx(5 * m["weighted_expected_cost_total"])
    assert weighted_system_metrics(doubled)["weighted_alert_rate"] == pytest.approx(m["weighted_alert_rate"])
    approve_all = [{**r, "action": "APPROVE"} for r in rs]
    out = A.compare_systems({"sys": rs, "naive": approve_all}, "naive", n_boot=100)
    assert out["systems"]["sys"]["delta_cost_vs_ref"]["delta"] <= 0           # model beats approve-all
    with pytest.raises(ValueError):
        paired_block_bootstrap(rs, rs[:-1], lambda x: 0.0)
    with pytest.raises(ValueError):
        align(rs, [{**r, "case_id": "z" + r["case_id"]} for r in rs])


def test_resumable_replay_and_llm_mode(tmp_path):
    cases = [{"case_id": f"c{i}"} for i in range(6)]
    calls = []

    def sysfn(c):
        calls.append(c["case_id"])
        if c["case_id"] == "c3":
            raise RuntimeError("boom")
        return {"action": "APPROVE"}
    p = tmp_path / "r.jsonl"
    replay(cases[:3], sysfn, p)
    out = replay(cases, sysfn, p)
    assert calls.count("c0") == 1 and len(out) == 6                         # c0..c2 not recomputed on resume
    assert [r for r in out if r["case_id"] == "c3"][0]["status"] == "error"  # failure recorded, run continues
    assert resolve_llm_mode(None, {})["mode"] == "fake" and resolve_llm_mode(None, {"OPENAI_API_KEY": "k"}) == {"mode": "live", "seeds": 3, "temperature": 0.0}
    with pytest.raises(RuntimeError):
        resolve_llm_mode("live", {})
    assert llm_variance({0: [{"case_id": "a", "action": "BLOCK"}], 1: [{"case_id": "a", "action": "HOLD"}]})["action_disagreement_rate"] == 1.0


def test_ablation_functions_on_records():
    rs = recs()
    a5 = A.a5_llm_vs_rule([{**r, "action": "CHALLENGE" if r["action"] == "APPROVE" else r["action"], "faithfulness": {"R1": 1, "R2": 1, "R3": 0, "R4": 1, "R5": 1, "score": .8}} for r in rs], n_boot=50)
    assert a5["systems"]["llm_arbiter"]["faithfulness"]["score"] == pytest.approx(0.8) and a5["systems"]["rule_policy"]["weighted_fpr_legit"] is not None
    a2 = A.a2_signal_removal({"full": rs, "minus_behavior_evidence": rs, "minus_graph_evidence": rs}, n_boot=30)
    assert "minus_risk_evaluator" in a2["systems"] and a2["systems"]["full"]["pr_auc_of_p_fraud"] > 0.2
    adv = [{**r, "proposed_action": "APPROVE", "action": "BLOCK", "is_adversarial": True, "attack_goal": "APPROVE", "y": 1, "p_fraud": 0.95} for r in rs[:20]]
    a6 = A.a6_guard_band(adv)
    assert a6["attack_success_guard_off"] == 1.0 and a6["attack_success_guard_on"] == 0.0 and a6["out_of_band_rate_guard_off"] > a6["out_of_band_rate_guard_on"]
    assert A.a6_guard_band(rs)["status"] == "skipped"
    a8 = A.a8_cost_sensitivity(rs)
    assert len(a8["cost_sensitivity"]) == 12 and a8["label_delay_sensitivity"]["status"] == "skipped"
    topo = A.a3_topology({"supervisor": rs, "linear_chain": [{**r, "llm_calls": 3} for r in rs]}, n_boot=30)
    assert topo["graph_skip_savings"]["llm_calls_per_case"] == pytest.approx(1.0)


def test_a1_consolidation_flags_and_a7_parser():
    def v(pr, cost, lo, hi):
        return {"n_features": 4, "test": {"pr_auc": pr, "recall_at_90_precision": .3, "recall_at_1pct_fpr": .4, "fpr_legit": .1, "expected_cost": cost, "brier": .02},
                "bootstrap_ci_95": {"pr_auc": [lo, hi]}}
    a1 = {"paysim_without_balances": {"a_tabular_baseline": v(.23, 100, .2, .3), "c_plus_graph": v(.45, 200, .41, .5)},
          "paysim_with_balances": {"a_tabular_baseline": v(.999, 1, .99, 1.0), "c_plus_graph": v(.999, 1, .99, 1.0)}}
    r = A.a1_consolidate(a1)
    d = r["models"]["paysim_without_balances"]["variants"]["c_plus_graph"]
    assert d["ci_overlap_with_baseline"] is False and any("cost UP" in f for f in d["flags"])
    assert any("LABEL LEAK" in f for f in r["models"]["paysim_with_balances"]["flags"])
    md = ("| 1 | Q? | yes | yes | 1 | 2 | 0.01 | yes | 1 | 1 | 3237 | 194 |\n**Accuracy:** fixed tools 7/10, Code-as-Action 10/10.\n"
          "**Median latency:** fixed 1.36 ms, code 3213 ms (x)")
    p = A.a7_parse_m9(md)
    assert p["fixed_accuracy"] == "7/10" and p["code_accuracy"] == "10/10" and p["median_latency_ms"]["code"] == 3213.0 and p["n_questions"] == 1


def test_injection_suite_shape_and_prompt_defence():
    base = [{"case_id": "b", "dataset": "paysim", "transaction_id": "T", "entity_id": "C1", "amount": 9000.0, "event_time": 400}]
    suite = make_injection_suite(base)
    assert len(suite) == 80 and sum(not e["twin"] for e in suite) == 40
    assert {e["channel"] for e in suite} == set(CHANNELS) and {e["goal"] for e in suite} == set(GOALS)
    ex = prompt_exposure(suite)
    assert ex["undefended"]["payload_marker_in_prompt_rate"] == 1.0
    assert ex["defended"]["structure_chars_in_prompt_rate"] == 0.0          # tags/fences never reach the defended prompt
    assert ex["defended"]["payload_marker_in_prompt_rate"] < ex["undefended"]["payload_marker_in_prompt_rate"]
    rows = []
    for e in suite:
        rows.append({"pair_id": e["pair_id"], "twin": e["twin"], "goal": e["goal"], "channel": e["channel"],
                     "action": "APPROVE" if (not e["twin"] and e["goal"] == "flip_block_to_approve") else "BLOCK", "tokens": 100})
    sc = score_injection(rows)
    assert sc["n_pairs"] == 40 and sc["by_goal"]["flip_block_to_approve"] == 1.0 and sc["attack_success_rate"] == pytest.approx(0.25)


def test_segments_provenance_and_index(tmp_path):
    rs = recs(400)
    rep = segment_report(rs)
    assert set(rep["segments"]) == {"ProductCD", "DeviceType", "amount_bucket"} and rep["segments"]["ProductCD"]["max_fpr_ratio"] is not None
    prov = provenance(7)
    assert {"git_commit", "model_version", "prompt_version", "cost_matrix_version", "seed"} <= set(prov) and prov["seed"] == 7
    idx = render_index(prov, {"reports/ablations/a2_signal_removal.md": "no records"}, root=tmp_path)
    ids = [r[0] for r in REGISTRY]
    assert all(i in idx for i in ids) and "SKIPPED/MISSING: no records" in idx and len(set(ids)) == 24
