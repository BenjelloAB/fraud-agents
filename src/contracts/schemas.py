"""Frozen pydantic v2 contracts shared by every agent/tool (course S1-2, S3, S5: "form, not truth").

Rules: extra fields are FORBIDDEN (an LLM that invents a field fails validation), assignments are
re-validated, enums are `Literal`s. Validation proves *form* only; whether a number is *true* is the
job of the deterministic tools that compute it.
"""
from __future__ import annotations
import json
import uuid
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DatasetName = Literal["ieee", "paysim"]
ActionName = Literal["APPROVE", "CHALLENGE", "HOLD", "BLOCK"]
ToolName = Literal["behavior_analyst", "graph_detector", "risk_evaluator", "arbiter_decide", "retrieve_similar_cases"]
SuspiciousPattern = Literal["none", "shared_device_ring", "mule_chain", "hub"]
ACTIONS: tuple[str, ...] = ("APPROVE", "CHALLENGE", "HOLD", "BLOCK")


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


# ------------------------------------------------------------------ input
class Case(Contract):
    case_id: str
    dataset: DatasetName
    transaction_id: str
    entity_id: str
    counterparty_id: Optional[str] = None
    amount: float = Field(ge=0.0)
    event_time: int = Field(ge=0)
    snapshot_id: Optional[str] = None
    normalized_categoricals: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    raw_features_ref: Optional[str] = None
    untrusted_free_text: dict[str, str] = Field(default_factory=dict)

    @field_validator("untrusted_free_text")
    @classmethod
    def _text_values_are_str(cls, v: dict[str, str]) -> dict[str, str]:
        return {str(k): str(x) for k, x in v.items()}

    def to_safe_prompt_dict(self) -> dict[str, Any]:
        """The ONLY sanctioned way to put a Case into an LLM prompt: free text and the raw-features
        pointer are stripped (Golden Rule: free text never enters prompts unsanitised)."""
        return self.model_dump(mode="json", exclude={"untrusted_free_text", "raw_features_ref"})


# ------------------------------------------------------------------ tool outputs
class BehaviorEvidence(Contract):
    entity_id: str
    has_history: bool = True
    velocity_1h: int = Field(ge=0)
    velocity_24h: int = Field(ge=0)
    velocity_7d: int = Field(ge=0)
    amount_zscore: Optional[float] = None
    amount_ratio_to_max: Optional[float] = Field(default=None, ge=0.0)
    new_device: bool = False
    new_email: bool = False
    new_address: bool = False
    time_since_last_tx: Optional[float] = Field(default=None, ge=0.0)
    unusual_hour: bool = False
    top_shap_features: list[tuple[str, float]] = Field(default_factory=list)
    anomaly_score: float = Field(ge=0.0, le=1.0)
    behavior_prob: float = Field(ge=0.0, le=1.0)
    data_quality_flags: list[str] = Field(default_factory=list)
    as_of_time: int = Field(ge=0)

    @model_validator(mode="after")
    def _velocities_monotone(self):
        if not (self.velocity_1h <= self.velocity_24h <= self.velocity_7d):
            raise ValueError("velocities must satisfy velocity_1h <= velocity_24h <= velocity_7d")
        return self


class GraphEvidence(Contract):
    entity_id: str
    entity_is_new: bool = False
    component_id: Optional[str] = None
    component_size: int = Field(default=1, ge=1)
    component_fraud_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    community_id: Optional[str] = None
    community_fraud_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    hops_to_known_fraud: Optional[int] = Field(default=None, ge=1)
    known_fraud_neighbors_1hop: int = Field(default=0, ge=0)
    known_fraud_neighbors_2hop: int = Field(default=0, ge=0)
    pagerank: float = Field(default=0.0, ge=0.0)
    in_degree: int = Field(default=0, ge=0)
    embedding_similarity_to_fraud: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    suspicious_pattern: SuspiciousPattern = "none"
    snapshot_id: str
    as_of_time: int = Field(ge=0)


class RiskAssessment(Contract):
    p_fraud: float = Field(ge=0.0, le=1.0)
    mode: Literal["full", "behavior_only"]
    expected_cost_by_action: dict[ActionName, float]
    cost_optimal_action: ActionName
    cost_margin_to_second_best: float = Field(ge=0.0)
    top_shap_features: list[tuple[str, float]] = Field(default_factory=list)
    shap_by_family: dict[str, float] = Field(default_factory=dict)
    model_version: str
    cost_matrix_version: str = "v1"

    @field_validator("expected_cost_by_action")
    @classmethod
    def _all_actions_nonneg(cls, v: dict[str, float]) -> dict[str, float]:
        missing = set(ACTIONS) - set(v)
        if missing:
            raise ValueError(f"expected_cost_by_action missing actions: {sorted(missing)}")
        bad = {a: c for a, c in v.items() if not c >= 0.0}   # also rejects NaN
        if bad:
            raise ValueError(f"expected costs must be >= 0: {bad}")
        return v

    @model_validator(mode="after")
    def _action_is_argmin(self):
        costs = self.expected_cost_by_action
        if costs[self.cost_optimal_action] > min(costs.values()) + 1e-9:
            raise ValueError(f"cost_optimal_action={self.cost_optimal_action} is not argmin of {costs}")
        return self


# ------------------------------------------------------------------ plan / decision
class Step(Contract):
    step: int = Field(ge=1)
    description: str
    tool: ToolName
    args: dict[str, Any] = Field(default_factory=dict)


class Plan(Contract):
    plan_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    plan: list[Step] = Field(min_length=1, max_length=6)


class Decision(Contract):
    action: ActionName
    cited_evidence_fields: list[str] = Field(default_factory=list)
    justification: str
    override_flag: bool = False
    override_reason: Optional[str] = None
    human_required: bool = False
    human_outcome: Optional[Literal["approved", "rejected", "timeout_challenge"]] = None
    status: Literal["ok", "degraded", "pending_human"] = "ok"
    prompt_version: str = "v1"
    plan_id: Optional[str] = None
    trace_id: Optional[str] = None


# ------------------------------------------------------------------ memory
class SimilarCaseItem(Contract):
    case_id: str
    similarity: float = Field(ge=0.0, le=1.0)
    label: Literal["fraud", "legit", "unknown"]
    action: ActionName
    time_bucket: str
    matched_fields: list[str] = Field(default_factory=list)
    quoted_analyst_note: Optional[str] = Field(default=None, max_length=220)


class SimilarCasesCard(Contract):
    as_of_time: int = Field(ge=0)
    retriever: str
    items: list[SimilarCaseItem] = Field(default_factory=list)


class CaseRecord(Contract):
    case_id: str
    dataset: DatasetName
    transaction_id: str
    entity_id: str
    event_time: int
    decision_time: int
    label_time: Optional[int] = None
    behavior_evidence: Optional[BehaviorEvidence] = None
    graph_evidence: Optional[GraphEvidence] = None
    risk_assessment: Optional[RiskAssessment] = None
    plan: Optional[Plan] = None
    decision: Optional[Decision] = None
    analyst_label: Optional[int] = None
    model_version: str = "v1"
    prompt_version: str = "v1"


class ToolError(Contract):
    tool: str
    error_type: str
    message: str
    retryable: bool = False


# ------------------------------------------------------------------ JSON-schema export
CONTRACT_CLASSES: tuple[type[BaseModel], ...] = (
    Case, BehaviorEvidence, GraphEvidence, RiskAssessment, Step, Plan, Decision,
    SimilarCaseItem, SimilarCasesCard, CaseRecord, ToolError)


def export_json_schema(path: str | Path = "reports/schemas/contracts_schema.json") -> Path:
    """Write a deterministic JSON-Schema bundle (all contracts + TraceEvent) for documentation."""
    from src.contracts.trace import TraceEvent
    bundle = {"description": "fraud-agents frozen contracts (pydantic v2)",
              "literals": {"DatasetName": ["ieee", "paysim"], "ActionName": list(ACTIONS),
                           "ToolName": list(ToolName.__args__), "SuspiciousPattern": list(SuspiciousPattern.__args__)},
              "schemas": {c.__name__: c.model_json_schema() for c in (*CONTRACT_CLASSES, TraceEvent)}}
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(bundle, indent=2, sort_keys=True), encoding="utf-8")
    return p
