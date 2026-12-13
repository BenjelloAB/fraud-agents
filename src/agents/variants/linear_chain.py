"""Ablation A3: fixed behavior -> graph -> risk -> decide, same tools, guard band and HITL.
No planner, no step skipping, no backtracking. (The graph step is skipped only if the case has no snapshot.)"""
from __future__ import annotations

from typing import Any, Optional

from langgraph.graph import START, StateGraph

from src.agents.arbiter import ROOT, ArbiterDeps
from src.agents.graph_app import (ArbiterState, make_nodes, resolve_deps, sqlite_checkpointer, wire_ending)
from src.agents.llm_client import BaseLLMClient
from src.agents.plan_validator import fallback_plan

# Separate file: both variants use thread_id=case_id and must not share threads.
CHECKPOINT_PATH = ROOT / "data" / "memory" / "langgraph_checkpoints_linear.sqlite"


def build_linear_chain_app(checkpointer: Any = None, *, deps: Optional[ArbiterDeps] = None,
                           llm: Optional[BaseLLMClient] = None):
    deps = resolve_deps(deps, llm)
    nodes = make_nodes(deps)

    def node_init(state):
        case = state["case"]
        known, pct = deps.prescreen_fn(case)
        return {"plan": fallback_plan(case),
                "prescreen": {"is_known_entity": known, "amount_percentile": pct}}

    g = StateGraph(ArbiterState)
    g.add_node("node_init", node_init)
    for name in ("node_behavior", "node_graph", "node_risk", "node_decide", "node_failsafe",
                 "node_flag_pending", "node_human_interrupt", "node_finalize"):
        g.add_node(name, nodes[name])

    def then(next_node: str):
        return lambda s: "node_failsafe" if s.get("degraded") else next_node

    def after_behavior(s):
        if s.get("degraded"):
            return "node_failsafe"
        return "node_graph" if s["case"].snapshot_id is not None else "node_risk"

    g.add_edge(START, "node_init")
    g.add_edge("node_init", "node_behavior")
    g.add_conditional_edges("node_behavior", after_behavior, ["node_graph", "node_risk", "node_failsafe"])
    g.add_conditional_edges("node_graph", then("node_risk"), ["node_risk", "node_failsafe"])
    g.add_conditional_edges("node_risk", then("node_decide"), ["node_decide", "node_failsafe"])
    wire_ending(g)
    return g.compile(checkpointer=checkpointer or sqlite_checkpointer(CHECKPOINT_PATH))
