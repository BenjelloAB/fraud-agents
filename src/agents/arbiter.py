"""Arbiter core: dependencies, budgeted LLM calls, tracing, fail-safe policy, human-outcome resolution.

Imported by planner / executor / decision / graph_app. It imports none of them (no cycles).
Agent 8B hook point: `ArbiterDeps.memory_fn(case, k) -> SimilarCasesCard | None`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

from src.agents.guardrails_basic import CircuitBreaker
from src.agents.llm_client import BaseLLMClient, LLMError, approx_tokens
from src.agents.registry import CONFIG_PATH, GUARDRAILS
from src.contracts.schemas import BehaviorEvidence, Case, Decision, GraphEvidence, RiskAssessment, SimilarCasesCard
from src.contracts.trace import TraceEvent
from src.observability.logger import TraceLogger

ROOT = Path(__file__).resolve().parents[2]
HUMAN_ACTIONS = ("HOLD", "BLOCK")
NOTE_MAX = 200


def _arbiter_section() -> dict:
    """Optional `arbiter:` section of configs/agents.yaml (owned by M6; defaults apply if absent)."""
    try:
        return yaml.safe_load(Path(CONFIG_PATH).read_text(encoding="utf-8")).get("arbiter") or {}
    except OSError:
        return {}


@dataclass(frozen=True)
class ArbiterConfig:
    max_plan_steps: int = 6
    max_llm_calls: int = 5
    max_tokens: int = 4000
    max_backtracks: int = 1
    max_plan_retries: int = 2
    # ASSUMPTIONS (sensitivity-test these; override under `arbiter:` in configs/agents.yaml)
    elevated_risk_threshold: float = 0.30
    high_amount_percentile: float = 0.95
    low_amount_percentile: float = 0.50
    memory_top_k: int = 5

    @classmethod
    def load(cls) -> "ArbiterConfig":
        merged = {**GUARDRAILS, **_arbiter_section()}
        return cls(**{k: v for k, v in merged.items() if k in cls.__dataclass_fields__})


def default_prescreen(case: Case) -> tuple[bool, float]:
    """(is_known_entity, amount_percentile). Conservative placeholder: production callers MUST inject a
    function built from the TRAIN split / strictly-past history."""
    return False, 0.5


def _default_logger() -> TraceLogger:
    return TraceLogger(ROOT / "reports" / "traces" / "m7_traces.jsonl", enabled=True)


@dataclass
class ArbiterDeps:
    llm: BaseLLMClient
    logger: TraceLogger = field(default_factory=_default_logger)
    config: ArbiterConfig = field(default_factory=ArbiterConfig.load)
    memory_fn: Optional[Callable[[Case, int], Optional[SimilarCasesCard]]] = None
    prescreen_fn: Callable[[Case], tuple[bool, float]] = default_prescreen
    tool_fns: dict[str, Callable] = field(default_factory=dict)   # test / replay injection
    cost_cfg: Optional[dict[str, dict]] = None                    # {dataset: params}; None -> cost_matrix.yaml
    use_balances: bool = False                                    # PaySim: run both variants
    breaker_factory: Optional[Callable[[], CircuitBreaker]] = None
    _breakers: dict[str, CircuitBreaker] = field(default_factory=dict)

    def breaker(self, case_id: str) -> CircuitBreaker:
        if case_id not in self._breakers:
            make = self.breaker_factory or (lambda: CircuitBreaker(
                **GUARDRAILS.get("circuit_breaker", {})))
            self._breakers[case_id] = make()
        return self._breakers[case_id]

    def release(self, case_id: str) -> None:
        self._breakers.pop(case_id, None)

    def cost_params(self, dataset: str) -> Optional[dict]:
        return None if self.cost_cfg is None else self.cost_cfg[dataset]


def emit(deps: ArbiterDeps, case_id: str, trace_id: str, node: str, event_type: str, *,
         agent: Optional[str] = None, tool: Optional[str] = None, payload: Optional[str] = None,
         tokens_in: int = 0, tokens_out: int = 0, latency_ms: float = 0.0) -> None:
    deps.logger.log(TraceEvent(trace_id=trace_id, case_id=case_id, node=node, event_type=event_type,
                               agent=agent, tool=tool, payload_ref=payload, tokens_in=tokens_in,
                               tokens_out=tokens_out, latency_ms=latency_ms))


# ------------------------------------------------------------------ budgeted LLM
class BudgetExceeded(Exception):
    pass


@dataclass
class Budget:
    llm_calls: int = 0
    total_tokens: int = 0

    def exceeded(self, cfg: ArbiterConfig) -> Optional[str]:
        if self.llm_calls > cfg.max_llm_calls:
            return "max_llm_calls"
        if self.total_tokens > cfg.max_tokens:
            return "max_tokens"
        return None

    def can_call(self, cfg: ArbiterConfig, estimated_tokens: int = 0) -> bool:
        return self.llm_calls < cfg.max_llm_calls and self.total_tokens + estimated_tokens < cfg.max_tokens


def call_llm(deps: ArbiterDeps, budget: Budget, *, case_id: str, trace_id: str, node: str,
             system: str, user: str, schema: type, timeout_s: float = 15.0) -> Any:
    """One counted LLM call. Raises BudgetExceeded or LLMError."""
    if not budget.can_call(deps.config):
        emit(deps, case_id, trace_id, node, "guardrail_trip", agent=node, payload="llm_budget_exhausted")
        raise BudgetExceeded("llm budget exhausted")
    budget.llm_calls += 1
    try:
        parsed, resp = deps.llm.generate_structured(system, user, schema, temperature=0.0, timeout_s=timeout_s)
    except LLMError as e:
        tin, tout = approx_tokens(system + user), approx_tokens(e.raw_text) if e.raw_text else 0
        budget.total_tokens += tin + tout
        emit(deps, case_id, trace_id, node, "llm_call", agent=node, payload=f"error:{type(e).__name__}",
             tokens_in=tin, tokens_out=tout)
        raise
    budget.total_tokens += resp.tokens_in + resp.tokens_out
    emit(deps, case_id, trace_id, node, "llm_call", agent=node, payload="ok", tokens_in=resp.tokens_in,
         tokens_out=resp.tokens_out, latency_ms=resp.latency_ms)
    return parsed


# ------------------------------------------------------------------ fail-safe + human
def failsafe_action(case: Case, behavior: Optional[BehaviorEvidence], graph: Optional[GraphEvidence],
                    risk: Optional[RiskAssessment], prescreen: dict, cfg: ArbiterConfig) -> str:
    """Deterministic policy for degraded cases. Never invents a score; only ever escalates."""
    high_amount = prescreen.get("amount_percentile", 1.0) >= cfg.high_amount_percentile
    if behavior is not None:
        new_entity = not behavior.has_history
    else:
        new_entity = not prescreen.get("is_known_entity", False)
    exposed = graph is None and (high_amount or new_entity)

    if risk is not None:
        action = risk.cost_optimal_action
        if action in HUMAN_ACTIONS:
            return action
        return "HOLD" if (risk.p_fraud >= cfg.elevated_risk_threshold or exposed) else action

    elevated = behavior is None or behavior.behavior_prob >= cfg.elevated_risk_threshold
    return "HOLD" if (elevated or exposed) else "CHALLENGE"


def sanitize_note(note: Any) -> Optional[str]:
    if not isinstance(note, str):
        return None
    clean = "".join(ch for ch in " ".join(note.split()) if ch.isprintable())
    return clean[:NOTE_MAX] or None


def apply_human_outcome(decision: Decision, resume: Any, degraded: bool) -> tuple[Decision, Optional[str]]:
    """Resume payload: {"outcome", "analyst_note"?, "final_action"? (only used when rejected)}.
    Anything unrecognised is treated as a timeout: CHALLENGE, never an automatic block."""
    resume = resume if isinstance(resume, dict) else {}
    outcome = resume.get("outcome")
    if outcome not in ("approved", "rejected", "timeout_challenge"):
        outcome = "timeout_challenge"
    action = decision.action
    if outcome == "rejected":
        requested = resume.get("final_action")
        action = requested if requested in ("APPROVE", "CHALLENGE") else "CHALLENGE"
    elif outcome == "timeout_challenge":
        action = "CHALLENGE"
    final = decision.model_copy(update={"action": action, "human_outcome": outcome, "human_required": True,
                                        "status": "degraded" if degraded else "ok"})
    return final, sanitize_note(resume.get("analyst_note"))
