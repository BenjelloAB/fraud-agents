"""Wire models for the API (UI_SPEC Appendix A). Domain contracts stay in src.contracts.schemas."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from src.contracts.schemas import ActionName, CaseRecord, Case, Decision


class Health(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    status: Literal["ok", "degraded", "down"]
    neo4j: Literal["connected", "degraded", "offline"]
    neo4j_connected: bool
    llm_mode: Literal["fake", "cached", "live"]
    provider: Optional[str] = None
    model: Optional[str] = None
    model_version: str
    pending_reviews: int


class Config(BaseModel):
    max_llm_calls: int
    max_tokens: int
    max_backtracks: int
    max_plan_steps: int


class DecideResponse(Decision):
    review_id: Optional[str] = None


class CaseSummary(BaseModel):
    case_id: str
    dataset: str
    tag: str
    amount: float
    event_time: int
    action: Optional[ActionName] = None
    status: Optional[str] = None
    override_flag: bool = False
    human_required: bool = False


class CasePage(BaseModel):
    items: list[CaseSummary]
    next_cursor: Optional[str] = None
    total: int


class GuardBand(BaseModel):
    inside: bool
    reason: str
    upper_bound: Optional[float] = None


class CaseDetail(CaseRecord):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())
    case: Case
    tag: str
    first_try_plan_valid: bool
    routing_path: list[str]
    llm_calls: int
    total_tokens: int
    backtrack_count: int
    degraded: bool
    degraded_reason: Optional[str] = None
    faithfulness: Optional[dict] = None
    analyst_note: Optional[str] = None
    similar_cases: Optional[dict] = None
    proposed_action: Optional[str] = None
    guard_band: GuardBand
    tool_errors: list[dict] = Field(default_factory=list)


class QueueItem(BaseModel):
    case_id: str
    proposed_action: ActionName
    justification: str
    risk: Optional[dict] = None
    degraded_reason: Optional[str] = None
    expected_exposure: float


class Queue(BaseModel):
    items: list[QueueItem]
    count: int


class ResumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["approved", "rejected", "timeout_challenge"]
    analyst_note: Optional[str] = Field(default=None, max_length=200)
    final_action: Optional[Literal["APPROVE", "CHALLENGE"]] = None


class Neighborhood(BaseModel):
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    truncated: bool
    returned: int
    limit: int
    illustrative: bool = False
