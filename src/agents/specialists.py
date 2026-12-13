"""Sealed, deterministic, tool-backed specialists (M6-part 2).

Design choice (documented trade-off): the evidence is computed by the deterministic tool, never by an LLM, so there
is zero score drift and the output is exactly the tool's contract object. An LLM is OPTIONAL
(`include_llm_rationale=True`) and only writes a <=3-sentence rationale from a strictly sealed prompt. The rationale
is advisory text: it is returned separately (never merged into the evidence object) and must be treated as data by
any downstream prompt.

Sealing rules enforced here (S5 instruction interference):
  * A specialist prompt is built ONLY from a sanitised card of its own evidence type. Behavior never sees graph or
    cost fields, graph never sees behavior or cost fields, and `Case.untrusted_free_text`, `raw_features_ref`,
    `normalized_categoricals`, entity/counterparty ids and component/community ids never enter any prompt.
  * Cards contain numbers, booleans, closed enums, a closed vocabulary of quality flags and feature names that match
    a strict naming pattern; anything else is dropped or redacted.

Public API (spec signatures; extras are keyword-only):
  run_behavior_specialist(case, breaker, logger, llm=None) -> (BehaviorEvidence | ToolError, sealed_prompt)
  run_graph_specialist(case, breaker, logger, llm=None)    -> (GraphEvidence | ToolError, sealed_prompt)
  run_risk_specialist(case, behavior, graph, breaker, logger, llm=None) -> (RiskAssessment | ToolError, sealed_prompt)
`sealed_prompt` is the sealed prompt rendered for the returned evidence ("" when the result is a ToolError). It is
sent to the LLM only when include_llm_rationale=True and an llm is supplied. The `*_ex` variants also return the
rationale, trace id and latency as a `SpecialistResult`.
"""
from __future__ import annotations

import json
import math
import re
import time
import uuid
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from string import Template
from typing import Any, Callable, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from src.agents.guardrails_basic import CircuitBreaker
from src.agents.llm_client import BaseLLMClient, LLMError
from src.agents.registry import (AGENT_REGISTRY, GUARDRAILS, LLM_CFG, PROMPT_DIR, assert_tool_allowed, resolve_tool)
from src.contracts.schemas import (ACTIONS, BehaviorEvidence, Case, GraphEvidence, RiskAssessment,
                                   ToolError)
from src.contracts.trace import TraceEvent
from src.observability.logger import TraceLogger

# ------------------------------------------------------------------------------------------ sanitising
KNOWN_QUALITY_FLAGS = frozenset({"no_prior_history"})           # closed vocabulary (behavior_analyst)
_PATTERNS = frozenset({"none", "shared_device_ring", "mule_chain", "hub"})
_FEATURE_OK = re.compile(r"^(?:[A-Z]\d{1,3}|id_\d{1,2}|[a-z][a-z0-9]*(?:_[a-z0-9]+){0,5}|[A-Z][a-z]+(?:[A-Z][a-z]+)*)$")
_FEATURE_EXTRA = frozenset({"ProductCD", "P_emaildomain", "R_emaildomain"})
_VERSION_OK = re.compile(r"^[a-z0-9][a-z0-9_.\-]{0,29}$")


def _num(x: Any, nd: int = 4) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None if x is None else float(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return round(v, nd) if math.isfinite(v) else None


def _feature_name(name: Any) -> str:
    s = str(name)
    return s if (_FEATURE_OK.match(s) or s in _FEATURE_EXTRA) else "redacted_feature"


def _drivers(pairs, k: int, drop_prefix: tuple[str, ...] = ()) -> list[list]:
    out = []
    for name, val in list(pairs)[: k * 3]:
        if drop_prefix and str(name).startswith(drop_prefix):
            continue
        out.append([_feature_name(name), _num(val)])
        if len(out) == k:
            break
    return out


def _version(s: Any) -> str:
    s = str(s)
    return s if _VERSION_OK.match(s) else "redacted"


def behavior_card(ev: BehaviorEvidence) -> dict:
    """Prompt-safe behavior card: no ids, no graph/cost fields, no free text."""
    known = sorted(f for f in ev.data_quality_flags if f in KNOWN_QUALITY_FLAGS)
    return {
        "has_history": bool(ev.has_history),
        "velocity": {"1h": int(ev.velocity_1h), "24h": int(ev.velocity_24h), "7d": int(ev.velocity_7d)},
        "amount_zscore": _num(ev.amount_zscore), "amount_ratio_to_max": _num(ev.amount_ratio_to_max),
        "novelty": {"device": bool(ev.new_device), "email": bool(ev.new_email), "address": bool(ev.new_address)},
        "time_since_last_tx": _num(ev.time_since_last_tx, 1), "unusual_hour": bool(ev.unusual_hour),
        "anomaly_score": _num(ev.anomaly_score), "behavior_prob": _num(ev.behavior_prob),
        "top_drivers": _drivers(ev.top_shap_features, 3, drop_prefix=("g_",)),   # defensive: no graph-family names
        "data_quality_flags": known,
        "unrecognised_flag_count": len(ev.data_quality_flags) - len(known),
        "as_of_time": int(ev.as_of_time),
    }


def graph_card(ev: GraphEvidence) -> dict:
    """Prompt-safe graph card: no entity/component/community ids, no snapshot id, no behavior/cost fields."""
    pat = ev.suspicious_pattern if ev.suspicious_pattern in _PATTERNS else "none"
    return {
        "entity_is_new": bool(ev.entity_is_new), "component_size": int(ev.component_size),
        "component_fraud_ratio": _num(ev.component_fraud_ratio, 3), "community_fraud_rate": _num(ev.community_fraud_rate, 3),
        "hops_to_known_fraud": None if ev.hops_to_known_fraud is None else int(ev.hops_to_known_fraud),
        "known_fraud_neighbors_1hop": int(ev.known_fraud_neighbors_1hop),
        "known_fraud_neighbors_2hop": int(ev.known_fraud_neighbors_2hop),
        "pagerank": _num(ev.pagerank, 6), "in_degree": int(ev.in_degree),
        "embedding_similarity_to_fraud": _num(ev.embedding_similarity_to_fraud, 3),
        "suspicious_pattern": pat, "as_of_time": int(ev.as_of_time),
    }


def risk_card(ra: RiskAssessment) -> dict:
    costs = ra.expected_cost_by_action
    return {
        "p_fraud": _num(ra.p_fraud, 5), "mode": ra.mode, "cost_optimal_action": ra.cost_optimal_action,
        "cost_margin_to_second_best": _num(ra.cost_margin_to_second_best, 2),
        "expected_cost_by_action": {a: _num(costs[a], 2) for a in ACTIONS},
        "shap_by_family": {str(k): _num(v) for k, v in sorted(ra.shap_by_family.items())
                           if k in ("transaction_base", "behavioral", "graph")},
        "top_shap_features": _drivers(ra.top_shap_features, 5),
        "model_version": _version(ra.model_version), "cost_matrix_version": _version(ra.cost_matrix_version),
    }


# ---------------------------------------------------------------------------------------------- prompts
@lru_cache(maxsize=8)
def load_prompt(name: str) -> tuple[str, str, str]:
    """-> (prompt_version, system_text, user_template). File format: front matter + '## SYSTEM' + '## USER'."""
    text = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, flags=re.S)
    if not m:
        raise ValueError(f"{name}.md: missing front matter")
    ver = re.search(r"^prompt_version:\s*(\S+)\s*$", m.group(1), flags=re.M)
    sysm = re.search(r"^## SYSTEM\s*\n(.*?)^## USER\s*\n(.*)$", m.group(2), flags=re.S | re.M)
    if not ver or not sysm:
        raise ValueError(f"{name}.md: needs prompt_version, '## SYSTEM' and '## USER'")
    return ver.group(1), sysm.group(1).strip(), sysm.group(2).strip()


def render_prompt(name: str, card: dict, **fields: Any) -> tuple[str, str, str]:
    ver, system, tmpl = load_prompt(name)
    user = Template(tmpl).substitute(card_json=json.dumps(card, sort_keys=True, ensure_ascii=True), **fields)
    return ver, system, user


def _joined(system: str, user: str) -> str:
    return f"[SYSTEM]\n{system}\n\n[USER]\n{user}"


# --------------------------------------------------------------------------------------- rationale (LLM)
_MAX_SENT = int(LLM_CFG.get("rationale_max_sentences", 3))
_MAX_CHARS = int(LLM_CFG.get("rationale_max_chars", 500))


class SpecialistRationale(BaseModel):
    """Structured output of the optional LLM step: at most 3 sentences, plain printable text."""
    model_config = ConfigDict(extra="forbid")
    rationale: str = Field(min_length=1, max_length=_MAX_CHARS)

    @field_validator("rationale")
    @classmethod
    def _short_plain(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v.isprintable():
            raise ValueError("rationale must be printable text")
        n = len([s for s in re.split(r"(?<=[.!?])\s+", v) if s])
        if n > _MAX_SENT:
            raise ValueError(f"rationale has {n} sentences; max {_MAX_SENT}")
        return v


# ------------------------------------------------------------------------------------------- tracing
class _NullLogger(TraceLogger):
    def __init__(self):
        super().__init__(None, enabled=False)


def _ts_value(annotation: Any):
    a = str(annotation)
    if "datetime" in a:
        return datetime.now(timezone.utc)
    if "str" in a:
        return datetime.now(timezone.utc).isoformat()
    return time.time()


_WARNED = False


def _emit(logger: Optional[TraceLogger], *, case_id: str, trace_id: str, event_type: str, agent: str, tool: str,
          latency_ms: float = 0.0, tokens_in: int = 0, tokens_out: int = 0, payload_ref: Optional[str] = None) -> None:
    """Build a TraceEvent from whatever fields the installed TraceEvent defines (M0 skeleton or 6A-extended) and log
    it. Logging must never break a tool call: failures warn once and are swallowed."""
    global _WARNED
    if logger is None:
        return
    try:
        fields = TraceEvent.model_fields
        cand = {"trace_id": trace_id, "case_id": case_id, "node": agent, "event_type": event_type,
                "payload_ref": payload_ref, "tokens": tokens_in + tokens_out, "tokens_in": tokens_in,
                "tokens_out": tokens_out, "latency_ms": float(latency_ms), "agent": agent, "tool": tool}
        if "ts" in fields:
            cand["ts"] = _ts_value(fields["ts"].annotation)
        logger.log(TraceEvent(**{k: v for k, v in cand.items() if k in fields}))
    except Exception as e:              # noqa: BLE001
        if not _WARNED:
            _WARNED = True
            warnings.warn(f"TraceEvent emission failed ({type(e).__name__}: {e}); events are being dropped")


# ----------------------------------------------------------------------------------------------- core
@dataclass
class SpecialistResult:
    output: Any
    prompt: str
    rationale: Optional[str]
    trace_id: str
    latency_ms: float
    prompt_version: str
    outcome: str
    meta: dict = field(default_factory=dict)


def _checked(fn: Callable, out_cls: type, tool: str) -> Callable:
    """Wrap a tool so a wrong/invalid return type becomes a ToolError (counted by the breaker)."""
    def inner(*a, **k):
        out = fn(*a, **k)
        if isinstance(out, ToolError):
            return out
        if not isinstance(out, out_cls):
            return ToolError(tool=tool, error_type="contract_violation",
                             message=f"expected {out_cls.__name__}, got {type(out).__name__}", retryable=False)
        try:
            out_cls.model_validate(out.model_dump())
        except ValidationError as e:
            return ToolError(tool=tool, error_type="contract_violation", message=str(e)[:200], retryable=False)
        return out
    return inner


def _lazy_tool(tool: str) -> Callable:
    return lambda *a, **k: resolve_tool(tool)(*a, **k)


def _rationale(llm: BaseLLMClient, system: str, user: str, agent: str, tool: str, logger, case_id: str,
               trace_id: str) -> Optional[str]:
    spec = AGENT_REGISTRY[agent]
    cap = int(GUARDRAILS.get("max_prompt_chars", 4000))
    if len(system) + len(user) > cap:
        _emit(logger, case_id=case_id, trace_id=trace_id, event_type="guardrail_trip", agent=agent, tool=tool,
              payload_ref="prompt_too_long")
        return None
    t0 = time.perf_counter()
    try:
        parsed, resp = llm.generate_structured(system, user, SpecialistRationale,
                                               temperature=float(LLM_CFG.get("temperature", 0.0)), timeout_s=spec.timeout_s)
    except LLMError as e:
        _emit(logger, case_id=case_id, trace_id=trace_id, event_type="llm_call", agent=agent, tool=tool,
              latency_ms=(time.perf_counter() - t0) * 1000, payload_ref=f"error:{type(e).__name__}")
        return None
    _emit(logger, case_id=case_id, trace_id=trace_id, event_type="llm_call", agent=agent, tool=tool,
          latency_ms=resp.latency_ms, tokens_in=resp.tokens_in, tokens_out=resp.tokens_out, payload_ref="ok")
    if resp.tokens_out > spec.token_budget:          # budget applies to completion tokens (documented assumption)
        _emit(logger, case_id=case_id, trace_id=trace_id, event_type="guardrail_trip", agent=agent, tool=tool,
              tokens_out=resp.tokens_out, payload_ref="token_budget")
        return None
    return parsed.rationale


def _run(*, agent: str, case: Case, out_cls: type, prompt_name: str, card_fn: Callable, prompt_fields: dict,
         call_args: tuple, call_kwargs: dict, breaker: CircuitBreaker, logger: Optional[TraceLogger],
         llm: Optional[BaseLLMClient], include_llm_rationale: bool, trace_id: Optional[str],
         tool_fn: Optional[Callable], timeout_s: Optional[float]) -> SpecialistResult:
    tool = agent                                      # one tool per specialist (registry: allowed_tools == [agent])
    assert_tool_allowed(agent, tool)
    spec = AGENT_REGISTRY[agent]
    trace_id = trace_id or uuid.uuid4().hex
    pver = load_prompt(prompt_name)[0]
    fn = _checked(tool_fn or _lazy_tool(tool), out_cls, tool)

    t0 = time.perf_counter()
    out = breaker.call(tool, fn, *call_args, timeout_s=timeout_s if timeout_s is not None else spec.timeout_s, **call_kwargs)
    latency = (time.perf_counter() - t0) * 1000
    is_err = isinstance(out, ToolError)
    outcome = f"error:{out.error_type}" if is_err else "ok"
    _emit(logger, case_id=case.case_id, trace_id=trace_id, event_type="tool_call", agent=agent, tool=tool,
          latency_ms=latency, payload_ref=f"prompt={pver};outcome={outcome}")
    if is_err and out.error_type == "circuit_open":
        _emit(logger, case_id=case.case_id, trace_id=trace_id, event_type="guardrail_trip", agent=agent, tool=tool,
              payload_ref=f"prompt={pver};{out.message[:80]}")
    elif not is_err or out.error_type == "contract_violation":
        _emit(logger, case_id=case.case_id, trace_id=trace_id, event_type="validation", agent=agent, tool=tool,
              payload_ref=f"prompt={pver};valid={not is_err}")
    if is_err:
        return SpecialistResult(out, "", None, trace_id, latency, pver, outcome)

    ver, system, user = render_prompt(prompt_name, card_fn(out), **prompt_fields)
    prompt = _joined(system, user)
    rationale = None
    if include_llm_rationale and llm is not None:
        rationale = _rationale(llm, system, user, agent, tool, logger, case.case_id, trace_id)
    return SpecialistResult(out, prompt, rationale, trace_id, latency, ver, outcome)


# ---------------------------------------------------------------------------------------- public API
def run_behavior_specialist_ex(case: Case, breaker: CircuitBreaker, logger: Optional[TraceLogger] = None,
                               llm: Optional[BaseLLMClient] = None, *, include_llm_rationale: bool = False,
                               trace_id: Optional[str] = None, tool_fn: Optional[Callable] = None,
                               timeout_s: Optional[float] = None, **tool_kwargs: Any) -> SpecialistResult:
    """`tool_kwargs` are forwarded to the tool (e.g. mode='live', history_df=...)."""
    return _run(agent="behavior_analyst", case=case, out_cls=BehaviorEvidence, prompt_name="behavior_v1",
                card_fn=behavior_card, prompt_fields={"dataset": case.dataset}, call_args=(case,),
                call_kwargs=tool_kwargs, breaker=breaker, logger=logger, llm=llm,
                include_llm_rationale=include_llm_rationale, trace_id=trace_id, tool_fn=tool_fn, timeout_s=timeout_s)


def run_graph_specialist_ex(case: Case, breaker: CircuitBreaker, logger: Optional[TraceLogger] = None,
                            llm: Optional[BaseLLMClient] = None, *, include_llm_rationale: bool = False,
                            trace_id: Optional[str] = None, tool_fn: Optional[Callable] = None,
                            timeout_s: Optional[float] = None, **tool_kwargs: Any) -> SpecialistResult:
    """`tool_kwargs` are forwarded to graph_detector (registry=..., tables=...)."""
    return _run(agent="graph_detector", case=case, out_cls=GraphEvidence, prompt_name="graph_v1",
                card_fn=graph_card, prompt_fields={"dataset": case.dataset}, call_args=(case,),
                call_kwargs=tool_kwargs, breaker=breaker, logger=logger, llm=llm,
                include_llm_rationale=include_llm_rationale, trace_id=trace_id, tool_fn=tool_fn, timeout_s=timeout_s)


def run_risk_specialist_ex(case: Case, behavior: BehaviorEvidence, graph: Optional[GraphEvidence],
                           breaker: CircuitBreaker, logger: Optional[TraceLogger] = None,
                           llm: Optional[BaseLLMClient] = None, *, include_llm_rationale: bool = False,
                           trace_id: Optional[str] = None, tool_fn: Optional[Callable] = None,
                           timeout_s: Optional[float] = None, use_balances: bool = False,
                           **tool_kwargs: Any) -> SpecialistResult:
    """graph=None -> mode 'behavior_only'. A ToolError passed as evidence is refused (the caller must branch)."""
    tid = trace_id or uuid.uuid4().hex
    bad = None
    if not isinstance(behavior, BehaviorEvidence):
        bad = "behavior must be a BehaviorEvidence"
    elif graph is not None and not isinstance(graph, GraphEvidence):
        bad = "graph must be a GraphEvidence or None"
    if bad:
        err = ToolError(tool="risk_evaluator", error_type="contract_violation", message=bad, retryable=False)
        _emit(logger, case_id=case.case_id, trace_id=tid, event_type="validation", agent="risk_evaluator",
              tool="risk_evaluator", payload_ref="valid=False")
        return SpecialistResult(err, "", None, tid, 0.0, load_prompt("risk_v1")[0], "error:contract_violation")
    return _run(agent="risk_evaluator", case=case, out_cls=RiskAssessment, prompt_name="risk_v1", card_fn=risk_card,
                prompt_fields={"dataset": case.dataset, "amount": f"{case.amount:.2f}"},
                call_args=(case, behavior, graph), call_kwargs={"use_balances": use_balances, **tool_kwargs},
                breaker=breaker, logger=logger, llm=llm, include_llm_rationale=include_llm_rationale,
                trace_id=tid, tool_fn=tool_fn, timeout_s=timeout_s)


def run_behavior_specialist(case: Case, breaker: CircuitBreaker, logger: Optional[TraceLogger] = None,
                            llm: Optional[BaseLLMClient] = None, **kw: Any) -> tuple[BehaviorEvidence | ToolError, str]:
    r = run_behavior_specialist_ex(case, breaker, logger, llm, **kw)
    return r.output, r.prompt


def run_graph_specialist(case: Case, breaker: CircuitBreaker, logger: Optional[TraceLogger] = None,
                         llm: Optional[BaseLLMClient] = None, **kw: Any) -> tuple[GraphEvidence | ToolError, str]:
    r = run_graph_specialist_ex(case, breaker, logger, llm, **kw)
    return r.output, r.prompt


def run_risk_specialist(case: Case, behavior: BehaviorEvidence, graph: Optional[GraphEvidence],
                        breaker: CircuitBreaker, logger: Optional[TraceLogger] = None,
                        llm: Optional[BaseLLMClient] = None, **kw: Any) -> tuple[RiskAssessment | ToolError, str]:
    r = run_risk_specialist_ex(case, behavior, graph, breaker, logger, llm, **kw)
    return r.output, r.prompt
