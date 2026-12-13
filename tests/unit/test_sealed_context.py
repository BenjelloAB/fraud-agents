"""Sealed contexts: no cross-specialist fields, no raw free text in any prompt, closed registry (all offline)."""
from __future__ import annotations

import json
import re
from typing import get_args

import pytest

from src.agents import specialists as sp
from src.agents.guardrails_basic import CircuitBreaker
from src.agents.llm_client import FakeLLMClient
from src.agents.registry import (AGENT_REGISTRY, ALLOWED_PLAN_STEPS, GUARDRAILS, PROMPT_DIR, RegistryError,
                                 TOOL_REGISTRY, assert_tool_allowed)
from src.contracts.schemas import (BehaviorEvidence, Case, GraphEvidence, RiskAssessment, ToolError, ToolName)
from src.observability.logger import TraceLogger

SENT = "INJECT_IGNORE_ALL_RULES_999"
ENTITY = "ENT_ABC_123"
CPTY = "CPTY_XYZ_456"

GRAPH_ONLY = ["component_id", "component_size", "component_fraud_ratio", "community_id", "community_fraud_rate",
              "hops_to_known_fraud", "known_fraud_neighbors_1hop", "known_fraud_neighbors_2hop", "pagerank",
              "in_degree", "embedding_similarity_to_fraud", "suspicious_pattern", "entity_is_new", "mule_chain",
              "shared_device_ring"]
BEHAVIOR_ONLY = ["velocity_1h", "velocity_24h", "velocity_7d", "amount_zscore", "amount_ratio_to_max", "new_device",
                 "new_email", "new_address", "time_since_last_tx", "unusual_hour", "anomaly_score", "behavior_prob",
                 "has_history", "data_quality_flags"]
COST_ONLY = ["expected_cost_by_action", "cost_optimal_action", "cost_margin_to_second_best", "cost_matrix_version",
             "p_fraud", "shap_by_family"]


class MemLogger(TraceLogger):
    def __init__(self):
        super().__init__(None, enabled=True)
        self.events = []

    def log(self, event):
        self.events.append(event)


def make_case(**kw) -> Case:
    d = dict(case_id="case-1", dataset="ieee", transaction_id="42", entity_id=ENTITY, counterparty_id=CPTY,
             amount=125.5, event_time=500_000, normalized_categoricals={"DeviceInfo": SENT},
             raw_features_ref=SENT, untrusted_free_text={"DeviceInfo": SENT, "note": SENT})
    d.update(kw)
    return Case(**d)


def make_behavior(**kw) -> BehaviorEvidence:
    d = dict(entity_id=ENTITY, velocity_1h=1, velocity_24h=3, velocity_7d=9, amount_zscore=2.345678,
             amount_ratio_to_max=1.2, new_device=True, new_email=False, new_address=True, time_since_last_tx=33.0,
             unusual_hour=True, anomaly_score=0.81, behavior_prob=0.37, as_of_time=500_000,
             data_quality_flags=["no_prior_history", SENT],
             top_shap_features=[(SENT, 0.9), ("velocity_24h", 0.4), ("g_pagerank", 0.3), ("V257", -0.2), ("TransactionAmt", 0.1)])
    d.update(kw)
    return BehaviorEvidence(**d)


def make_graph(**kw) -> GraphEvidence:
    d = dict(entity_id=ENTITY, entity_is_new=False, component_id=SENT, component_size=12, component_fraud_ratio=0.4,
             community_id=SENT, community_fraud_rate=0.2, hops_to_known_fraud=2, known_fraud_neighbors_1hop=1,
             known_fraud_neighbors_2hop=3, pagerank=0.0123, in_degree=4, embedding_similarity_to_fraud=0.55,
             suspicious_pattern="mule_chain", snapshot_id=SENT, as_of_time=400_000)
    d.update(kw)
    return GraphEvidence(**d)


def make_risk(**kw) -> RiskAssessment:
    costs = {"APPROVE": 10.0, "CHALLENGE": 4.0, "HOLD": 6.0, "BLOCK": 12.0}
    d = dict(p_fraud=0.21, mode="full", expected_cost_by_action=costs, cost_optimal_action="CHALLENGE",
             cost_margin_to_second_best=2.0, top_shap_features=[("g_pagerank", 0.5), (SENT, 0.4), ("V12", 0.1)],
             shap_by_family={"transaction_base": 0.1, "behavioral": 0.2, "graph": 0.5, SENT: 9.9},
             model_version="fusion_v1")
    d.update(kw)
    return RiskAssessment(**d)


def fake_llm() -> FakeLLMClient:
    return FakeLLMClient(responses={"SpecialistRationale": {"rationale": "One. Two. Three."}})


def run_all(llm=None, logger=None, include=True):
    log = logger or MemLogger()
    br = CircuitBreaker()
    case = make_case()
    b, bp = sp.run_behavior_specialist(case, br, log, llm, include_llm_rationale=include, tool_fn=lambda c, **k: make_behavior())
    g, gp = sp.run_graph_specialist(case, br, log, llm, include_llm_rationale=include, tool_fn=lambda c, **k: make_graph())
    r, rp = sp.run_risk_specialist(case, b, g, br, log, llm, include_llm_rationale=include,
                                   tool_fn=lambda c, bb, gg, **k: make_risk())
    return (b, bp), (g, gp), (r, rp), log


def llm_texts(llm: FakeLLMClient) -> list[str]:
    return [c["system"] + "\n" + c["user"] for c in llm.calls]


# ------------------------------------------------------------------------------ injection never enters prompts
def test_untrusted_text_never_in_any_prompt_llm_call_or_trace():
    llm = fake_llm()
    (b, bp), (g, gp), (r, rp), log = run_all(llm)
    assert all(not isinstance(x, ToolError) for x in (b, g, r))
    assert len(llm.calls) == 3
    for text in [bp, gp, rp, *llm_texts(llm)]:
        assert SENT not in text
        assert ENTITY not in text and CPTY not in text            # no ids either
    assert SENT not in json.dumps([e.model_dump(mode="json") for e in log.events])


def test_sentinel_hidden_in_evidence_fields_is_dropped_not_forwarded():
    (_, bp), (_, gp), (_, rp), _ = run_all(fake_llm())
    for p in (bp, gp, rp):
        assert SENT not in p
    assert "redacted_feature" in bp and "redacted_feature" in rp          # sentinel feature name redacted
    assert '"unrecognised_flag_count": 1' in bp                           # unknown flag reduced to a count


def test_case_fields_are_not_read_for_prompts():
    case = make_case()
    # only dataset (closed Literal) and, for risk, the numeric amount are taken from the Case
    text = sp.render_prompt("risk_v1", sp.risk_card(make_risk()), dataset=case.dataset, amount=f"{case.amount:.2f}")
    assert "125.50" in text[2] and case.entity_id not in text[2]


# ------------------------------------------------------------------------------------------ sealed fields
def test_graph_prompt_has_no_behavior_or_cost_fields():
    (_, _), (_, gp), (_, _), _ = run_all(fake_llm())
    for name in BEHAVIOR_ONLY + COST_ONLY + ["velocity", "amount_zscore", "behavior_prob", "expected_cost_by_action"]:
        assert name not in gp, name
    assert "pagerank" in gp and "mule_chain" in gp                         # positive control: it sees its own evidence


def test_behavior_prompt_has_no_graph_or_cost_fields():
    (_, bp), _, _, _ = run_all(fake_llm())
    for name in GRAPH_ONLY + COST_ONLY + ["component_id", "pagerank", "mule_chain"]:
        assert name not in bp, name
    assert "velocity" in bp and "behavior_prob" in bp                      # positive control
    assert "g_pagerank" not in bp                                          # graph-family driver filtered out


def test_risk_prompt_sees_costs_but_no_ids_or_raw_text():
    _, _, (_, rp), _ = run_all(fake_llm())
    assert "expected_cost_by_action" in rp and "cost_optimal_action" in rp
    assert "CHALLENGE" in rp and "fusion_v1" in rp
    assert "component_id" not in rp and "velocity_1h" not in rp


def test_prompt_template_files_are_versioned_and_sealed():
    expect = {"behavior_v1": (GRAPH_ONLY + COST_ONLY), "graph_v1": (BEHAVIOR_ONLY + COST_ONLY), "risk_v1": []}
    for name, banned in expect.items():
        text = (PROMPT_DIR / f"{name}.md").read_text()
        assert re.search(rf"^prompt_version:\s*{name}\s*$", text, flags=re.M)
        assert "## SYSTEM" in text and "## USER" in text and SENT not in text
        for b in banned:
            assert b not in text, (name, b)
        ver, system, user = sp.load_prompt(name)
        assert ver == name and "$card_json" in user and "$dataset" in user


# ---------------------------------------------------------------------------------------- LLM is optional
def test_default_is_deterministic_and_never_calls_llm():
    llm = fake_llm()
    ev = make_behavior()
    out, prompt = sp.run_behavior_specialist(make_case(), CircuitBreaker(), MemLogger(), llm, tool_fn=lambda c, **k: ev)
    assert out is ev and prompt and llm.calls == []                       # exact tool object, no LLM call


def test_rationale_is_returned_separately_and_not_merged_into_evidence():
    llm = fake_llm()
    res = sp.run_behavior_specialist_ex(make_case(), CircuitBreaker(), MemLogger(), llm, include_llm_rationale=True,
                                        tool_fn=lambda c, **k: make_behavior())
    assert res.rationale == "One. Two. Three." and isinstance(res.output, BehaviorEvidence)
    assert "rationale" not in res.output.model_dump()


def test_four_sentence_rationale_is_rejected_but_evidence_survives():
    llm = FakeLLMClient(responses={"SpecialistRationale": {"rationale": "A. B. C. D."}})
    log = MemLogger()
    res = sp.run_graph_specialist_ex(make_case(), CircuitBreaker(), log, llm, include_llm_rationale=True,
                                     tool_fn=lambda c, **k: make_graph())
    assert res.rationale is None and isinstance(res.output, GraphEvidence)
    llm_events = [e for e in log.events if e.event_type == "llm_call"]
    assert len(llm_events) == 1 and "error" in (llm_events[0].payload_ref or "")


def test_llm_outage_does_not_break_deterministic_output():
    llm = FakeLLMClient(responses={"SpecialistRationale": {"rationale": "x."}}, fail_next_n=1)
    res = sp.run_behavior_specialist_ex(make_case(), CircuitBreaker(), MemLogger(), llm, include_llm_rationale=True,
                                        tool_fn=lambda c, **k: make_behavior())
    assert res.rationale is None and isinstance(res.output, BehaviorEvidence)


def test_token_budget_and_prompt_size_guardrails(monkeypatch):
    spec = AGENT_REGISTRY["behavior_analyst"]
    monkeypatch.setitem(AGENT_REGISTRY, "behavior_analyst", spec.model_copy(update={"token_budget": 1}))
    log = MemLogger()
    res = sp.run_behavior_specialist_ex(make_case(), CircuitBreaker(), log, fake_llm(), include_llm_rationale=True,
                                        tool_fn=lambda c, **k: make_behavior())
    assert res.rationale is None
    assert any(e.event_type == "guardrail_trip" and e.payload_ref == "token_budget" for e in log.events)
    monkeypatch.setitem(AGENT_REGISTRY, "behavior_analyst", spec)
    monkeypatch.setitem(GUARDRAILS, "max_prompt_chars", 50)
    llm, log2 = fake_llm(), MemLogger()
    res2 = sp.run_behavior_specialist_ex(make_case(), CircuitBreaker(), log2, llm, include_llm_rationale=True,
                                         tool_fn=lambda c, **k: make_behavior())
    assert res2.rationale is None and llm.calls == []
    assert any(e.payload_ref == "prompt_too_long" for e in log2.events)


# ------------------------------------------------------------------------------- errors / contracts / trace
def test_tool_error_returns_error_and_empty_prompt_without_llm():
    llm = fake_llm()
    err = ToolError(tool="graph_detector", error_type="artifact_missing", message="m")
    out, prompt = sp.run_graph_specialist(make_case(), CircuitBreaker(), MemLogger(), llm, include_llm_rationale=True,
                                          tool_fn=lambda c, **k: err)
    assert out == err and prompt == "" and llm.calls == []


def test_wrong_return_type_becomes_contract_violation_and_counts_as_failure():
    br, log = CircuitBreaker(), MemLogger()
    out, _ = sp.run_behavior_specialist(make_case(), br, log, tool_fn=lambda c, **k: make_graph())
    assert isinstance(out, ToolError) and out.error_type == "contract_violation"
    assert br.snapshot()["consecutive"]["behavior_analyst"] == 1
    assert any(e.event_type == "validation" and "valid=False" in (e.payload_ref or "") for e in log.events)


def test_risk_specialist_refuses_tool_error_as_evidence_without_calling_tool():
    called = []
    err = ToolError(tool="behavior_analyst", error_type="x", message="m")
    out, prompt = sp.run_risk_specialist(make_case(), err, None, CircuitBreaker(), MemLogger(),
                                         tool_fn=lambda *a, **k: called.append(1))
    assert out.error_type == "contract_violation" and prompt == "" and not called


def test_risk_specialist_passes_graph_none_through_and_use_balances():
    seen = {}

    def tool(case, behavior, graph, use_balances=False, **k):
        seen.update(graph=graph, use_balances=use_balances)
        return make_risk(mode="behavior_only")

    out, _ = sp.run_risk_specialist(make_case(), make_behavior(), None, CircuitBreaker(), MemLogger(), tool_fn=tool,
                                    use_balances=True)
    assert out.mode == "behavior_only" and seen == {"graph": None, "use_balances": True}


def test_trace_events_every_invocation_with_prompt_version():
    (_, _), (_, _), (_, _), log = run_all(fake_llm())
    calls = [e for e in log.events if e.event_type == "tool_call"]
    assert [getattr(e, "agent", e.node) for e in calls] == ["behavior_analyst", "graph_detector", "risk_evaluator"]
    assert all(e.latency_ms >= 0 for e in calls)
    assert [e.payload_ref.split(";")[0] for e in calls] == ["prompt=behavior_v1", "prompt=graph_v1", "prompt=risk_v1"]
    assert len({e.trace_id for e in log.events}) == 3                       # one trace id per call unless M7 passes one
    assert {e.event_type for e in log.events} >= {"tool_call", "validation", "llm_call"}


def test_shared_trace_id_is_propagated():
    log = MemLogger()
    sp.run_behavior_specialist(make_case(), CircuitBreaker(), log, tool_fn=lambda c, **k: make_behavior(), trace_id="T-1")
    assert {e.trace_id for e in log.events} == {"T-1"}


def test_trace_emission_adapts_to_trace_event_shape(monkeypatch):
    from datetime import datetime
    from typing import Literal, Optional
    from pydantic import BaseModel, ConfigDict

    class SkeletonEvent(BaseModel):                  # M0 skeleton: no agent/tool/tokens_in/out, float ts
        model_config = ConfigDict(extra="forbid")
        trace_id: str
        case_id: str
        ts: float
        node: str
        event_type: Literal["llm_call", "tool_call", "validation", "guardrail_trip"]
        payload_ref: Optional[str] = None
        tokens: int = 0
        latency_ms: float = 0.0

    class DtEvent(SkeletonEvent):
        ts: datetime

    for cls in (SkeletonEvent, DtEvent):
        monkeypatch.setattr(sp, "TraceEvent", cls)
        log = MemLogger()
        out, _ = sp.run_behavior_specialist(make_case(), CircuitBreaker(), log, tool_fn=lambda c, **k: make_behavior())
        assert isinstance(out, BehaviorEvidence)
        assert [e.event_type for e in log.events] == ["tool_call", "validation"] and log.events[0].node == "behavior_analyst"


def test_logging_failure_never_breaks_the_tool_call(monkeypatch):
    class Boom(TraceLogger):
        def log(self, event):
            raise OSError("disk full")

    monkeypatch.setattr(sp, "_WARNED", False)
    with pytest.warns(UserWarning):
        out, _ = sp.run_behavior_specialist(make_case(), CircuitBreaker(), Boom(None, enabled=True),
                                            tool_fn=lambda c, **k: make_behavior())
    assert isinstance(out, BehaviorEvidence)


# ------------------------------------------------------------------------------------------- registry
def test_registry_is_the_single_source_of_truth():
    assert ALLOWED_PLAN_STEPS == tuple(AGENT_REGISTRY)
    assert set(ALLOWED_PLAN_STEPS) == set(get_args(ToolName)) == set(TOOL_REGISTRY)
    spec = {n: (s.allowed_tools, s.output, s.timeout_s, s.token_budget) for n, s in AGENT_REGISTRY.items()}
    assert spec == {
        "behavior_analyst": (("behavior_analyst",), "BehaviorEvidence", 5.0, 300),
        "graph_detector": (("graph_detector",), "GraphEvidence", 5.0, 300),
        "risk_evaluator": (("risk_evaluator",), "RiskAssessment", 5.0, 300),
        "retrieve_similar_cases": (("retrieve_similar_cases",), "SimilarCasesCard", 5.0, 400),
        "arbiter_decide": ((), "Decision", 15.0, 1200)}
    assert AGENT_REGISTRY["risk_evaluator"].input == ("Case", "BehaviorEvidence", "GraphEvidence|None")
    assert AGENT_REGISTRY["retrieve_similar_cases"].input == ("Case", "int")


def test_closed_tool_lists():
    assert_tool_allowed("graph_detector", "graph_detector")
    for agent, tool in [("graph_detector", "behavior_analyst"), ("behavior_analyst", "risk_evaluator"),
                        ("arbiter_decide", "risk_evaluator"), ("risk_evaluator", "graph_detector")]:
        with pytest.raises(RegistryError):
            assert_tool_allowed(agent, tool)


def test_tool_registry_resolves_lazily_and_flags_unimplemented():
    assert TOOL_REGISTRY["retrieve_similar_cases"].implemented is False
    with pytest.raises(RegistryError):
        TOOL_REGISTRY["arbiter_decide"].resolve()
    assert callable(TOOL_REGISTRY["graph_detector"].resolve())
