"""Phase B: execute ONE tool step, forwarding typed outputs. Any ToolError stops the plan."""
from __future__ import annotations

import inspect
from typing import Any

from src.agents.arbiter import ArbiterDeps, emit
from src.agents.registry import resolve_tool
from src.agents.specialists import (run_behavior_specialist, run_graph_specialist, run_risk_specialist)
from src.contracts.schemas import SimilarCasesCard, ToolError


def _accepts(fn: Any, name: str) -> bool:
    params = inspect.signature(fn).parameters
    return name in params or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())


def _failed(tool: str, error_type: str) -> dict:
    return {"degraded": True, "degraded_reason": f"{tool}:{error_type}"}


def execute_step(tool: str, args: dict, state: dict, deps: ArbiterDeps) -> dict:
    """Returns the state update for this step (never raises for a tool failure)."""
    case, trace_id = state["case"], state["trace_id"]
    breaker = deps.breaker(case.case_id)
    common = {"trace_id": trace_id, "tool_fn": deps.tool_fns.get(tool)}

    if tool == "behavior_analyst":
        out, _ = run_behavior_specialist(case, breaker, deps.logger, **common)
        return _failed(tool, out.error_type) if isinstance(out, ToolError) else {"behavior": out}

    if tool == "graph_detector":
        extra = {}
        if "hops" in args:
            try:
                fn = common["tool_fn"] or resolve_tool(tool)
                if _accepts(fn, "hops"):
                    extra["hops"] = args["hops"]
                else:
                    emit(deps, case.case_id, trace_id, "node_graph", "validation", agent=tool,
                         payload="hops_ignored:tool_has_no_hops_parameter")
            except Exception:       # noqa: BLE001 - the breaker reports the real failure below
                pass
        out, _ = run_graph_specialist(case, breaker, deps.logger, **common, **extra)
        if isinstance(out, ToolError):
            return _failed(tool, out.error_type)
        update: dict = {"graph": out}
        if state.get("graph") is not None:
            update["backtrack_count"] = state.get("backtrack_count", 0) + 1
        return update

    if tool == "risk_evaluator":
        if state.get("behavior") is None:
            return _failed(tool, "missing_behavior_evidence")
        out, _ = run_risk_specialist(case, state["behavior"], state.get("graph"), breaker, deps.logger,
                                     use_balances=deps.use_balances, **common)
        return _failed(tool, out.error_type) if isinstance(out, ToolError) else {"risk": out}

    if tool == "retrieve_similar_cases":
        if deps.memory_fn is None:
            return {}
        k = args.get("k", deps.config.memory_top_k)
        out = breaker.call(tool, deps.memory_fn, case, k, timeout_s=5.0)
        ok = out is None or isinstance(out, SimilarCasesCard)
        emit(deps, case.case_id, trace_id, "node_memory", "tool_call", agent=tool, tool=tool,
             payload="outcome=ok" if ok else "outcome=error")
        return {"similar_cases": out} if ok else _failed(tool, getattr(out, "error_type", "contract_violation"))

    return _failed(tool, "unregistered_tool")
