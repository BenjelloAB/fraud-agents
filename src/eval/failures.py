"""Failure-mode simulations: neo4j_outage, llm_timeout, malformed_json_output, repeated_identical_tool_call.
Fault wrappers are generic; `run_failure_mode` replays a system built by `system_factory(fault)`.
Wiring a fault into the real ArbiterDeps is the adapter's job (see run_eval.py)."""
from __future__ import annotations

from typing import Callable, Optional

import numpy as np

from src.eval.replay import ESCALATE, replay

FAILURE_MODES = ("neo4j_outage", "llm_timeout", "malformed_json_output", "repeated_identical_tool_call")


class FaultyLLM:
    """Wraps a BaseLLMClient (generate_structured(system_prompt, user_prompt, schema, temperature, timeout_s))."""

    def __init__(self, base, mode: str):
        self.base, self.mode, self.calls = base, mode, 0

    def generate_structured(self, system_prompt, user_prompt, schema, temperature=0.0, timeout_s=15.0):
        self.calls += 1
        if self.mode == "llm_timeout":
            raise TimeoutError("simulated LLM timeout")
        if self.mode == "malformed_json_output":
            raise ValueError("simulated malformed JSON from the model")
        return self.base.generate_structured(system_prompt, user_prompt, schema, temperature, timeout_s)


class FaultyTool:
    """Wraps a tool callable. neo4j_outage -> raises; repeated_identical_tool_call -> always the same failure."""

    def __init__(self, fn: Callable, mode: str):
        self.fn, self.mode, self.calls = fn, mode, 0

    def __call__(self, *a, **k):
        self.calls += 1
        if self.mode in ("neo4j_outage", "repeated_identical_tool_call"):
            raise ConnectionError("simulated tool failure")
        return self.fn(*a, **k)


def degradation_summary(records: list[dict], baseline: Optional[list[dict]] = None) -> dict:
    rs = records
    w = [r.get("w", 1.0) for r in rs]
    fr = [r for r in rs if int(r.get("y", 0)) == 1]
    out = {"n": len(rs),
           "crash_rate": float(np.average([r.get("status") == "error" for r in rs], weights=w)),
           "degraded_rate": float(np.average([r.get("status") == "degraded" for r in rs], weights=w)),
           "failsafe_escalation_rate_among_degraded": None,
           "unsafe_approve_rate_on_true_fraud": float(np.mean([r["action"] == "APPROVE" for r in fr])) if fr else None}
    deg = [r for r in rs if r.get("status") == "degraded"]
    if deg:
        out["failsafe_escalation_rate_among_degraded"] = float(np.mean([r["action"] in ESCALATE or bool(r.get("human_required")) for r in deg]))
    if baseline:
        b = {r["case_id"]: r for r in baseline}
        common = [r for r in rs if r["case_id"] in b]
        out["action_change_vs_nofault"] = float(np.mean([r["action"] != b[r["case_id"]]["action"] for r in common])) if common else None
    return out


def run_failure_mode(mode: str, cases: list[dict], system_factory: Callable[[Optional[str]], Callable[[dict], dict]],
                     out_dir, baseline: Optional[list[dict]] = None) -> dict:
    if mode not in FAILURE_MODES:
        raise ValueError(f"mode must be one of {FAILURE_MODES}")
    recs = replay(cases, system_factory(mode), f"{out_dir}/failure_{mode}.jsonl", resume=False)
    return degradation_summary(recs, baseline)
