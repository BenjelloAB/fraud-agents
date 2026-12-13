"""LLM proposes, code disposes: guard band, faithfulness check, one bounded revision, template fallback."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.agents.arbiter import ArbiterDeps, Budget, BudgetExceeded, call_llm, emit, sanitize_note
from src.agents.faithfulness import score_faithfulness
from src.agents.llm_client import LLMError, approx_tokens
from src.agents.registry import AGENT_REGISTRY
from src.agents.specialists import behavior_card, graph_card, render_prompt, risk_card
from src.contracts.schemas import (ActionName, BehaviorEvidence, Case, Decision, GraphEvidence, RiskAssessment,
                                   SimilarCasesCard)
from src.policy.guard_band import is_within_guard_band

PROMPT = "decider_v1"
PROMPT_VERSION = "decider_v1"


class DecisionProposal(BaseModel):
    """The only fields the LLM may set. Flags and statuses are set by code."""
    model_config = ConfigDict(extra="forbid")
    action: ActionName
    cited_evidence_fields: list[str] = Field(default_factory=list, max_length=20)
    justification: str = Field(min_length=1, max_length=1200)


def _memory_card(card: Optional[SimilarCasesCard]) -> Optional[list[dict]]:
    if card is None:
        return None
    return [{"similarity": round(i.similarity, 3), "label": i.label, "action": i.action,
             "untrusted_analyst_note_quote": sanitize_note(i.quoted_analyst_note)} for i in card.items[:5]]


def template_justification(action: str, behavior: Optional[BehaviorEvidence], graph: Optional[GraphEvidence],
                           risk: Optional[RiskAssessment], degraded: bool) -> tuple[str, list[str]]:
    """Code-written text grounded by construction."""
    parts, cited = [f"Action {action} set by deterministic policy."], []
    if risk is not None:
        parts.append(f"p_fraud={risk.p_fraud:.4f}; cost-optimal action is {risk.cost_optimal_action}.")
        cited += ["p_fraud", "cost_optimal_action"]
    else:
        parts.append("Risk assessment is not available.")
    pairs, source = [], None
    if risk is not None and risk.top_shap_features:
        pairs, source = risk.top_shap_features, "top_shap_features"
    elif behavior is not None and behavior.top_shap_features:
        pairs, source = behavior.top_shap_features, "top_shap_features"
    if pairs:
        parts.append("Main drivers: " + ", ".join(n for n, _ in pairs[:3]) + ".")
        cited.append(source)
    if graph is None:
        parts.append("Graph evidence is not available.")
    else:
        parts.append(f"Graph pattern: {graph.suspicious_pattern}.")
        cited.append("suspicious_pattern")
    if degraded:
        parts.append("The case ran in degraded mode.")
    return " ".join(parts), cited


def decide(case: Case, behavior: Optional[BehaviorEvidence], graph: Optional[GraphEvidence],
           risk: RiskAssessment, similar: Optional[SimilarCasesCard], deps: ArbiterDeps, budget: Budget,
           trace_id: str, plan_id: Optional[str]) -> tuple[Decision, dict]:
    """Raises LLMError / BudgetExceeded when no proposal can be obtained (caller goes to fail-safe)."""
    cfg = deps.cost_params(case.dataset)
    timeout = AGENT_REGISTRY["arbiter_decide"].timeout_s
    card = {"amount": round(case.amount, 2),
            "behavior": behavior_card(behavior) if behavior else None,
            "graph": graph_card(graph) if graph else None,
            "risk": risk_card(risk),
            "similar_cases": _memory_card(similar)}
    _, system, user = render_prompt(PROMPT, card, dataset=case.dataset)

    def ask(extra: str = "") -> DecisionProposal:
        return call_llm(deps, budget, case_id=case.case_id, trace_id=trace_id, node="arbiter_decide",
                        system=system, user=user + extra, schema=DecisionProposal, timeout_s=timeout)

    def build(action: str, justification: str, cited: list[str], **kw) -> Decision:
        return Decision(action=action, justification=justification, cited_evidence_fields=cited,
                        prompt_version=PROMPT_VERSION, plan_id=plan_id, trace_id=trace_id, **kw)

    def check(d: Decision) -> dict:
        res = score_faithfulness(d, behavior, graph, risk, dataset=case.dataset, cfg=cfg)
        emit(deps, case.case_id, trace_id, "faithfulness", "validation", agent="arbiter_decide",
             payload=f"score={res['score']:.1f};failed={[k for k in ('R1','R2','R3','R4','R5') if not res[k]]}")
        return res

    proposal = ask()
    ok, reason = is_within_guard_band(proposal.action, risk, case.dataset, cfg=cfg)
    if not ok:
        # The LLM's text argued for the rejected action, so it is replaced by grounded code text.
        action = risk.cost_optimal_action
        text, cited = template_justification(action, behavior, graph, risk, False)
        decision = build(action, text, cited, override_flag=True, override_reason=reason)
        emit(deps, case.case_id, trace_id, "guard_band", "override", agent="arbiter_decide",
             payload=f"{proposal.action}->{action};{reason}"[:300])
        return decision, check(decision)

    decision = build(proposal.action, proposal.justification, proposal.cited_evidence_fields)
    result = check(decision)
    if result["score"] == 1.0:
        return decision, result

    extra = ("\n\nA checker rejected your justification:\n" + "\n".join(result["failures"])
             + f"\nKeep action {decision.action}. Fix only justification and cited_evidence_fields.")
    if budget.can_call(deps.config, approx_tokens(system + user + extra) + 300):
        try:
            revised = ask(extra)          # one revision; the action is frozen
            candidate = build(decision.action, revised.justification, revised.cited_evidence_fields)
            res = check(candidate)
            if res["score"] == 1.0:
                return candidate, res
        except (LLMError, BudgetExceeded):
            pass

    text, cited = template_justification(decision.action, behavior, graph, risk, False)
    decision = build(decision.action, text, cited)
    emit(deps, case.case_id, trace_id, "faithfulness", "fallback", agent="arbiter_decide",
         payload="template_justification")
    return decision, check(decision)
