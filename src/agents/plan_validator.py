"""Layer 2 plan validation (meaning), after pydantic `Plan` validation (form). Pure code."""
from __future__ import annotations

from src.agents.registry import ALLOWED_PLAN_STEPS
from src.contracts.schemas import Case, Plan, Step

ALLOWED_ARGS: dict[str, dict[str, tuple[int, int]]] = {   # tool -> {arg: (min, max)} integers
    "graph_detector": {"hops": (1, 3)},
    "retrieve_similar_cases": {"k": (1, 10)},
}


def validate_plan(plan: Plan, case: Case, allow_memory_tool: bool = False) -> tuple[bool, list[str]]:
    tools = [s.tool for s in plan.plan]
    errors: list[str] = []

    for t in tools:
        if t not in ALLOWED_PLAN_STEPS:
            errors.append(f"Rule 0: unregistered tool '{t}'")

    if tools[-1] != "arbiter_decide" or "arbiter_decide" in tools[:-1]:
        errors.append("Rule 1: 'arbiter_decide' must be the last step and appear exactly once")

    decide_at = tools.index("arbiter_decide") if "arbiter_decide" in tools else len(tools)
    risk_idx = [i for i, t in enumerate(tools) if t == "risk_evaluator"]
    if not risk_idx or risk_idx[0] > decide_at:
        errors.append("Rule 2: 'risk_evaluator' must appear and precede 'arbiter_decide'")

    if risk_idx and "behavior_analyst" not in tools[:risk_idx[0]]:
        errors.append("Rule 3: 'behavior_analyst' must appear before 'risk_evaluator'")
    elif not risk_idx and "behavior_analyst" not in tools:
        errors.append("Rule 3: 'behavior_analyst' is required")

    n_graph = tools.count("graph_detector")
    if n_graph > 2:
        errors.append("Rule 4: 'graph_detector' at most 2 times")
    if n_graph and case.snapshot_id is None:
        errors.append("Rule 4: 'graph_detector' not allowed: this case has no graph snapshot")

    n_mem = tools.count("retrieve_similar_cases")
    if n_mem > 1:
        errors.append("Rule 5: 'retrieve_similar_cases' at most once")
    if n_mem and not allow_memory_tool:
        errors.append("Rule 5: 'retrieve_similar_cases' is not available")

    for s in plan.plan:
        spec = ALLOWED_ARGS.get(s.tool, {})
        for key, value in s.args.items():
            if key not in spec:
                errors.append(f"Rule 6: unknown arg '{key}' for '{s.tool}'")
                continue
            lo, hi = spec[key]
            if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
                errors.append(f"Rule 6: arg '{key}' of '{s.tool}' must be an integer in [{lo}, {hi}]")

    # Rule 7 (addition to the spec): graph evidence gathered after the risk score would never be scored.
    if risk_idx and n_graph and max(i for i, t in enumerate(tools) if t == "graph_detector") > risk_idx[-1]:
        errors.append("Rule 7: every 'graph_detector' step must precede 'risk_evaluator'")

    return (not errors), errors


def fallback_plan(case: Case) -> Plan:
    """Safe fixed plan. The graph step is dropped when there is no snapshot (Rule 4)."""
    tools = ["behavior_analyst"]
    if case.snapshot_id is not None:
        tools.append("graph_detector")
    tools += ["risk_evaluator", "arbiter_decide"]
    return Plan(plan=[Step(step=i, description=f"fixed safe plan: {t}", tool=t)
                      for i, t in enumerate(tools, 1)])
