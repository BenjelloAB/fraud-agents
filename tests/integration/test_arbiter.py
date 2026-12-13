"""M7 integration scenarios: fake LLM, injected tools, real LangGraph + SQLite checkpointer."""
from __future__ import annotations

from pathlib import Path

from src.agents.arbiter import ArbiterConfig, ArbiterDeps
from src.agents.graph_app import (build_supervisor_app, resume_case, run_case, sqlite_checkpointer)
from src.agents.llm_client import FakeLLMClient
from src.contracts.schemas import BehaviorEvidence, Case, GraphEvidence, RiskAssessment
from src.observability.logger import TraceLogger
from src.policy.cost_matrix import decide_cost_optimal

# Fixed test costs so the expected actions do not depend on configs/cost_matrix.yaml.
PARAMS = {"fn_amount_multiplier": 1.0, "chargeback_fee": 15.0, "challenge_fixed_cost": 1.0,
          "challenge_catch_rate": 0.5, "challenge_abandon_rate": 0.1, "challenge_abandon_loss_pct": 0.1,
          "hold_review_cost": 5.0, "hold_catch_rate": 0.9, "hold_friction_cost": 10.0,
          "block_review_cost": 5.0, "block_catch_rate": 1.0, "block_friction_cost": 20.0,
          "guard_band_abs_margin": 0.5, "guard_band_rel_margin": 0.05}
COSTS = {"ieee": PARAMS, "paysim": PARAMS}


def step(i, tool, **args):
    return {"step": i, "description": tool, "tool": tool, "args": args}


def plan(*tools):
    return {"plan": [step(i, t) for i, t in enumerate(tools, 1)]}


SHORT = plan("behavior_analyst", "risk_evaluator", "arbiter_decide")
FULL = plan("behavior_analyst", "graph_detector", "risk_evaluator", "arbiter_decide")
BAD = plan("arbiter_decide", "behavior_analyst", "risk_evaluator")


def proposal(action, p, graph_missing=True):
    text = f"p_fraud is {p}. Drivers amount_zscore and velocity_24h."
    if graph_missing:
        text += " Graph evidence is not available."
    return {"action": action, "cited_evidence_fields": ["p_fraud", "top_shap_features"], "justification": text}


DRIVERS = [("amount_zscore", 0.4), ("velocity_24h", 0.2)]


def behavior_tool(case):
    return BehaviorEvidence(entity_id=case.entity_id, velocity_1h=0, velocity_24h=1, velocity_7d=2,
                            anomaly_score=0.1, behavior_prob=0.05, top_shap_features=DRIVERS,
                            as_of_time=case.event_time)


def graph_tool(case):
    return GraphEvidence(entity_id=case.entity_id, snapshot_id=case.snapshot_id, as_of_time=case.event_time)


def failing_graph_tool(case):
    raise RuntimeError("neo4j unavailable")


def risk_tool(p):
    def tool(case, behavior, graph, use_balances=False):
        costs, best, margin = decide_cost_optimal(p, case.amount, case.dataset, cfg=PARAMS)
        return RiskAssessment(p_fraud=p, mode="full" if graph else "behavior_only", expected_cost_by_action=costs,
                              cost_optimal_action=best, cost_margin_to_second_best=margin,
                              top_shap_features=DRIVERS, model_version="test")
    return tool


def make_case(case_id, amount):
    return Case(case_id=case_id, dataset="ieee", transaction_id="t1", entity_id="e1", amount=amount,
                event_time=1000, snapshot_id="snap1")


def make_deps(trace_path, responses, p, *, known=False, pct=0.6, graph=graph_tool, config=None):
    return ArbiterDeps(llm=FakeLLMClient(responses=responses), logger=TraceLogger(trace_path, enabled=True),
                       config=config or ArbiterConfig(), cost_cfg=COSTS,
                       prescreen_fn=lambda case: (known, pct),
                       tool_fns={"behavior_analyst": behavior_tool, "graph_detector": graph,
                                 "risk_evaluator": risk_tool(p)})


def start(tmp: Path, case, deps):
    app = build_supervisor_app(sqlite_checkpointer(tmp / "cp.sqlite"), deps=deps)
    return app, run_case(app, case)


# ------------------------------------------------------------------ scenarios (reused by the trace tests)
def scenario_low_risk(trace, tmp):
    deps = make_deps(trace, {"Plan": SHORT, "DecisionProposal": proposal("APPROVE", 0.02)}, 0.02,
                     known=True, pct=0.2, graph=failing_graph_tool)
    return start(tmp, make_case("s1", 20.0), deps)[1]


def scenario_retry(trace, tmp):
    deps = make_deps(trace, {"Plan": [BAD, SHORT], "DecisionProposal": proposal("APPROVE", 0.02)}, 0.02)
    return start(tmp, make_case("s2", 20.0), deps)[1], deps.llm


def scenario_fallback(trace, tmp):
    deps = make_deps(trace, {"Plan": BAD, "DecisionProposal": proposal("APPROVE", 0.02, False)}, 0.02)
    return start(tmp, make_case("s3", 20.0), deps)[1]


def scenario_override(trace, tmp):
    case = make_case("s4", 500.0)
    deps = make_deps(trace, {"Plan": FULL, "DecisionProposal": proposal("APPROVE", 0.92, False)}, 0.92)
    _, paused = start(tmp, case, deps)
    # brand-new graph + checkpointer: simulates a process restart
    app2 = build_supervisor_app(sqlite_checkpointer(tmp / "cp.sqlite"), deps=make_deps(trace, {}, 0.92))
    return paused, resume_case(app2, case.case_id, "approved")


def scenario_tool_failure(trace, tmp):
    deps = make_deps(trace, {"Plan": FULL}, 0.5, pct=0.99, graph=failing_graph_tool)
    return start(tmp, make_case("s5", 5000.0), deps)[1]


def scenario_budget(trace, tmp):
    deps = make_deps(trace, {"Plan": SHORT}, 0.02, config=ArbiterConfig(max_tokens=50))
    return start(tmp, make_case("s6", 20.0), deps)[1]


# ------------------------------------------------------------------ tests
def test_low_risk_short_plan(tmp_path):
    s = scenario_low_risk(tmp_path / "t.jsonl", tmp_path)
    assert s["decision"].action == "APPROVE" and s["graph"] is None
    assert not s["degraded"] and "__interrupt__" not in s
    assert s["faithfulness"]["score"] == 1.0


def test_invalid_plan_then_retry(tmp_path):
    s, llm = scenario_retry(tmp_path / "t.jsonl", tmp_path)
    assert s["first_try_plan_valid"] is False
    assert "Rule 1" in llm.calls[1]["user"]
    assert s["decision"].action == "APPROVE"


def test_repeated_invalid_plans_fall_back(tmp_path):
    trace = tmp_path / "t.jsonl"
    s = scenario_fallback(trace, tmp_path)
    assert [x.tool for x in s["plan"].plan] == ["behavior_analyst", "graph_detector", "risk_evaluator",
                                                "arbiter_decide"]
    assert '"fallback"' in trace.read_text()


def test_guard_band_override_and_resume(tmp_path):
    paused, final = scenario_override(tmp_path / "t.jsonl", tmp_path)
    d = paused["decision"]
    assert d.action == "BLOCK" and d.override_flag and d.status == "pending_human"
    assert "__interrupt__" in paused
    assert final["decision"].human_outcome == "approved"
    assert final["decision"].action == "BLOCK" and final["decision"].status == "ok"


def test_graph_failure_degrades_and_escalates(tmp_path):
    s = scenario_tool_failure(tmp_path / "t.jsonl", tmp_path)
    assert s["degraded"] and s["risk"] is None
    assert s["decision"].action == "HOLD" and s["decision"].status == "pending_human"


def test_token_budget_trips_guardrail(tmp_path):
    trace = tmp_path / "t.jsonl"
    s = scenario_budget(trace, tmp_path)
    assert s["degraded"] and s["degraded_reason"] == "max_tokens"
    assert s["behavior"] is None and s["decision"].action == "HOLD"
    assert "guardrail_trip" in trace.read_text()
