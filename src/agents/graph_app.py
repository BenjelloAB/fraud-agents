"""Supervisor StateGraph: central router, typed state, guardrails, SQLite checkpoints, human interrupt.

    START -> node_plan -> arbiter_router -> {behavior, graph, risk, memory} -> arbiter_router ...
                                         -> node_decide | node_failsafe
                                            -> (HOLD/BLOCK) node_flag_pending -> node_human_interrupt
                                            -> node_finalize -> END
"""
from __future__ import annotations

import dataclasses
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Callable, Optional, TypedDict

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.agents.arbiter import (HUMAN_ACTIONS, ROOT, ArbiterDeps, Budget, BudgetExceeded, apply_human_outcome,
                                emit, failsafe_action)
from src.agents.decision import PROMPT_VERSION, decide, template_justification
from src.agents.executor import execute_step
from src.agents.faithfulness import score_faithfulness
from src.agents.llm_client import BaseLLMClient, LLMError, OpenAICompatibleClient
from src.agents.planner import make_plan, prescreen_case
from src.contracts import schemas
from src.contracts.schemas import (BehaviorEvidence, Case, Decision, GraphEvidence, Plan, RiskAssessment,
                                   SimilarCasesCard)

CHECKPOINT_PATH = ROOT / "data" / "memory" / "langgraph_checkpoints.sqlite"
NODE_FOR_TOOL = {"behavior_analyst": "node_behavior", "graph_detector": "node_graph",
                 "risk_evaluator": "node_risk", "retrieve_similar_cases": "node_memory",
                 "arbiter_decide": "node_decide"}


class ArbiterState(TypedDict, total=False):
    case: Case
    prescreen: dict
    plan: Plan | None
    step_idx: int
    behavior: BehaviorEvidence | None
    graph: GraphEvidence | None
    risk: RiskAssessment | None
    similar_cases: SimilarCasesCard | None
    decision: Decision | None
    degraded: bool
    degraded_reason: str | None
    llm_calls: int
    total_tokens: int
    backtrack_count: int
    first_try_plan_valid: bool
    # additions
    trace_id: str
    next_node: str
    faithfulness: dict | None
    analyst_note: str | None


def initial_state(case: Case) -> ArbiterState:
    """Every key is reset, so re-running a finished thread never inherits old evidence."""
    return ArbiterState(case=case, prescreen={}, plan=None, step_idx=0, behavior=None, graph=None, risk=None,
                        similar_cases=None, decision=None, degraded=False, degraded_reason=None, llm_calls=0,
                        total_tokens=0, backtrack_count=0, first_try_plan_valid=False,
                        trace_id=uuid.uuid4().hex, next_node="", faithfulness=None, analyst_note=None)


def sqlite_checkpointer(path: str | Path = CHECKPOINT_PATH) -> SqliteSaver:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    names = [c.__name__ for c in schemas.CONTRACT_CLASSES]
    try:   # newer langgraph-checkpoint versions restrict which classes may be deserialised
        serde = JsonPlusSerializer(allowed_msgpack_modules=[("src.contracts.schemas", n) for n in names])
    except TypeError:
        serde = JsonPlusSerializer()
    return SqliteSaver(conn, serde=serde)


# ------------------------------------------------------------------------------------------------ nodes
def make_nodes(deps: ArbiterDeps) -> dict[str, Callable]:
    cfg = deps.config

    def budget_of(state) -> Budget:
        return Budget(state.get("llm_calls", 0), state.get("total_tokens", 0))

    def spent(b: Budget) -> dict:
        return {"llm_calls": b.llm_calls, "total_tokens": b.total_tokens}

    def prescreen_of(case: Case) -> dict:
        known, pct = deps.prescreen_fn(case)
        return prescreen_case(case, known, pct, cfg=cfg)

    def node_plan(state):
        case, budget = state["case"], budget_of(state)
        pre = prescreen_of(case)
        plan, first_try = make_plan(case, pre, deps, budget, state["trace_id"])
        return {"prescreen": pre, "plan": plan, "first_try_plan_valid": first_try, **spent(budget)}

    def arbiter_router(state):
        if state.get("degraded"):
            return {"next_node": "node_failsafe"}
        plan, idx = state.get("plan"), state.get("step_idx", 0)
        trip = budget_of(state).exceeded(cfg)
        step = plan.plan[idx] if plan and idx < len(plan.plan) else None
        if trip is None:
            if step is None:
                trip = "plan_exhausted_without_decision"
            elif idx >= cfg.max_plan_steps:
                trip = "max_plan_steps"
            elif (step.tool == "graph_detector" and state.get("graph") is not None
                  and state.get("backtrack_count", 0) >= cfg.max_backtracks):
                trip = "max_backtracks"
        if trip:
            emit(deps, state["case"].case_id, state["trace_id"], "arbiter_router", "guardrail_trip", payload=trip)
            return {"next_node": "node_failsafe", "degraded": True, "degraded_reason": trip}
        return {"next_node": NODE_FOR_TOOL[step.tool]}

    def tool_node(tool: str):
        def node(state):
            step = state["plan"].plan[state["step_idx"]]
            update = execute_step(tool, step.args, state, deps)
            return {**update, "step_idx": state["step_idx"] + 1}
        return node

    def node_decide(state):
        case, budget = state["case"], budget_of(state)
        if state.get("risk") is None:
            return {"degraded": True, "degraded_reason": "no_risk_assessment"}
        try:
            decision, faith = decide(case, state.get("behavior"), state.get("graph"), state["risk"],
                                     state.get("similar_cases"), deps, budget, state["trace_id"],
                                     state["plan"].plan_id)
        except (LLMError, BudgetExceeded) as e:
            return {"degraded": True, "degraded_reason": f"decide:{type(e).__name__}", **spent(budget)}
        trip = budget.exceeded(cfg)
        if trip:
            emit(deps, case.case_id, state["trace_id"], "node_decide", "guardrail_trip", payload=trip)
            return {"degraded": True, "degraded_reason": trip, **spent(budget)}
        emit(deps, case.case_id, state["trace_id"], "node_decide", "validation", agent="arbiter_decide",
             payload=f"action={decision.action}")
        return {"decision": decision, "faithfulness": faith, **spent(budget)}

    def node_failsafe(state):
        case, risk = state["case"], state.get("risk")
        behavior, graph = state.get("behavior"), state.get("graph")
        pre = state.get("prescreen") or prescreen_of(case)
        action = failsafe_action(case, behavior, graph, risk, pre, cfg)
        text, cited = template_justification(action, behavior, graph, risk, True)
        plan = state.get("plan")
        decision = Decision(action=action, justification=text, cited_evidence_fields=cited, status="degraded",
                            prompt_version=PROMPT_VERSION, plan_id=plan.plan_id if plan else None,
                            trace_id=state["trace_id"])
        faith = score_faithfulness(decision, behavior, graph, risk, dataset=case.dataset,
                                   cfg=deps.cost_params(case.dataset))
        emit(deps, case.case_id, state["trace_id"], "node_failsafe", "fallback",
             payload=f"action={action};reason={state.get('degraded_reason')}")
        return {"decision": decision, "faithfulness": faith}

    # Separate from the interrupt node: LangGraph re-runs an interrupted node from its start on resume.
    def node_flag_pending(state):
        decision = state["decision"].model_copy(update={"status": "pending_human", "human_required": True})
        emit(deps, state["case"].case_id, state["trace_id"], "node_flag_pending", "interrupt",
             payload=f"action={decision.action}")
        return {"decision": decision}

    def node_human_interrupt(state):
        case, decision, risk = state["case"], state["decision"], state.get("risk")
        resume = interrupt({"case_id": case.case_id, "proposed_action": decision.action,
                            "justification": decision.justification,
                            "risk": risk.model_dump(mode="json") if risk else None,
                            "degraded_reason": state.get("degraded_reason")})
        final, note = apply_human_outcome(decision, resume, state.get("degraded", False))
        emit(deps, case.case_id, state["trace_id"], "node_human_interrupt", "resume",
             payload=f"outcome={final.human_outcome};action={final.action}")
        return {"decision": final, "analyst_note": note}

    def node_finalize(state):
        d = state["decision"]
        emit(deps, state["case"].case_id, state["trace_id"], "node_finalize", "validation",
             payload=f"final_action={d.action};status={d.status}")
        deps.release(state["case"].case_id)
        return {}

    return {"node_plan": node_plan, "arbiter_router": arbiter_router,
            "node_behavior": tool_node("behavior_analyst"), "node_graph": tool_node("graph_detector"),
            "node_risk": tool_node("risk_evaluator"), "node_memory": tool_node("retrieve_similar_cases"),
            "node_decide": node_decide, "node_failsafe": node_failsafe, "node_flag_pending": node_flag_pending,
            "node_human_interrupt": node_human_interrupt, "node_finalize": node_finalize}


def after_decision(state) -> str:
    return "node_flag_pending" if state["decision"].action in HUMAN_ACTIONS else "node_finalize"


def after_decide(state) -> str:
    # node_decide leaves `decision` empty when it could not produce one
    return "node_failsafe" if state.get("decision") is None else after_decision(state)


def wire_ending(g: StateGraph) -> None:
    """Shared tail used by the supervisor and the linear chain."""
    g.add_conditional_edges("node_decide", after_decide, ["node_failsafe", "node_flag_pending", "node_finalize"])
    g.add_conditional_edges("node_failsafe", after_decision, ["node_flag_pending", "node_finalize"])
    g.add_edge("node_flag_pending", "node_human_interrupt")
    g.add_edge("node_human_interrupt", "node_finalize")
    g.add_edge("node_finalize", END)


def resolve_deps(deps: Optional[ArbiterDeps], llm: Optional[BaseLLMClient],
                 memory_fn: Optional[Callable] = None) -> ArbiterDeps:
    if deps is None:
        # max_parse_retries=0: M7 owns (and counts) every retry.
        deps = ArbiterDeps(llm=llm or OpenAICompatibleClient(max_parse_retries=0))
    elif llm is not None:
        deps = dataclasses.replace(deps, llm=llm)
    if memory_fn is not None:
        deps = dataclasses.replace(deps, memory_fn=memory_fn)
    return deps


def build_supervisor_app(checkpointer: Any = None, *, deps: Optional[ArbiterDeps] = None,
                         llm: Optional[BaseLLMClient] = None,
                         memory_fn: Optional[Callable[[Case, int], Optional[SimilarCasesCard]]] = None):
    deps = resolve_deps(deps, llm, memory_fn)
    nodes = make_nodes(deps)
    g = StateGraph(ArbiterState)
    for name, fn in nodes.items():
        g.add_node(name, fn)
    g.add_edge(START, "node_plan")
    g.add_edge("node_plan", "arbiter_router")
    targets = list(NODE_FOR_TOOL.values()) + ["node_failsafe"]
    g.add_conditional_edges("arbiter_router", lambda s: s["next_node"], targets)
    for name in ("node_behavior", "node_graph", "node_risk", "node_memory"):
        g.add_edge(name, "arbiter_router")
    wire_ending(g)
    return g.compile(checkpointer=checkpointer or sqlite_checkpointer())


# ------------------------------------------------------------------------------------------- run helpers
def thread_config(case_id: str) -> dict:
    return {"configurable": {"thread_id": case_id}, "recursion_limit": 50}


def pending_interrupt(app, case_id: str) -> Optional[dict]:
    snap = app.get_state(thread_config(case_id))
    for task in snap.tasks:
        if task.interrupts:
            return task.interrupts[0].value
    return None


def run_case(app, case: Case) -> dict:
    """Refuses to restart a thread that is waiting for a human (it would discard the pending review)."""
    if pending_interrupt(app, case.case_id) is not None:
        raise RuntimeError(f"case {case.case_id} is pending human review; resume it instead")
    return app.invoke(initial_state(case), thread_config(case.case_id))


def resume_case(app, case_id: str, outcome: str, analyst_note: Optional[str] = None,
                final_action: Optional[str] = None) -> dict:
    if pending_interrupt(app, case_id) is None:
        raise RuntimeError(f"case {case_id} has no pending human review")
    payload = {"outcome": outcome, "analyst_note": analyst_note, "final_action": final_action}
    return app.invoke(Command(resume=payload), thread_config(case_id))
