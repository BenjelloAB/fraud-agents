"""Phase A: deterministic pre-screen + LLM-generated typed Plan with bounded retries."""
from __future__ import annotations

from typing import Optional

from src.agents.arbiter import ArbiterConfig, ArbiterDeps, Budget, BudgetExceeded, call_llm, emit
from src.agents.llm_client import LLMError
from src.agents.plan_validator import fallback_plan, validate_plan
from src.agents.registry import AGENT_REGISTRY
from src.agents.specialists import render_prompt
from src.contracts.schemas import Case, Plan


def prescreen_case(case: Case, is_known_entity: bool, amount_percentile: float, *,
                   cfg: Optional[ArbiterConfig] = None) -> dict:
    """Pure, zero LLM. amount_percentile is in [0, 1], relative to the TRAIN distribution."""
    cfg = cfg or ArbiterConfig()
    pct = min(1.0, max(0.0, float(amount_percentile)))
    if pct >= cfg.high_amount_percentile:
        tier = "high"
    elif is_known_entity and pct < cfg.low_amount_percentile:
        tier = "low"
    else:
        tier = "medium"
    return {"dataset": case.dataset, "is_known_entity": bool(is_known_entity), "amount_percentile": round(pct, 4),
            "has_snapshot": case.snapshot_id is not None, "risk_tier_hint": tier}


def _agent_list(allow_memory: bool) -> str:
    return "\n".join(f"- {name}: {spec.description}" for name, spec in AGENT_REGISTRY.items()
                     if allow_memory or name != "retrieve_similar_cases")


def make_plan(case: Case, prescreen: dict, deps: ArbiterDeps, budget: Budget,
              trace_id: str) -> tuple[Plan, bool]:
    """Returns (plan, first_try_valid). Always returns a valid plan (LLM's or the fallback)."""
    allow_memory = deps.memory_fn is not None
    _, system, user = render_prompt("planner_v1", prescreen, agents=_agent_list(allow_memory))
    feedback = ""
    for attempt in range(deps.config.max_plan_retries + 1):
        try:
            plan = call_llm(deps, budget, case_id=case.case_id, trace_id=trace_id, node="planner",
                            system=system, user=user + feedback, schema=Plan)
        except BudgetExceeded:
            break
        except LLMError as e:
            detail = f"{e}; {e.__cause__}"[:600] if e.__cause__ else str(e)[:600]
            emit(deps, case.case_id, trace_id, "plan_validator", "validation", agent="planner",
                 payload=f"layer1_fail;attempt={attempt}")
            feedback = f"\n\nYour previous output was rejected:\n{detail}\nReturn a corrected JSON plan."
            continue
        ok, errors = validate_plan(plan, case, allow_memory)
        if ok:
            emit(deps, case.case_id, trace_id, "plan_validator", "validation", agent="planner",
                 payload="plan_ok;steps=" + ",".join(s.tool for s in plan.plan))
            return plan, attempt == 0
        emit(deps, case.case_id, trace_id, "plan_validator", "validation", agent="planner",
             payload=f"layer2_fail;attempt={attempt};" + " | ".join(errors)[:300])
        feedback = ("\n\nYour previous plan was rejected:\n" + "\n".join(errors)
                    + "\nReturn a corrected JSON plan.")

    plan = fallback_plan(case)
    emit(deps, case.case_id, trace_id, "plan_validator", "fallback", agent="planner",
         payload="fallback_plan;steps=" + ",".join(s.tool for s in plan.plan))
    return plan, False
