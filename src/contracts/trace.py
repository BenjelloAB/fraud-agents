"""TraceEvent: one JSONL line per LLM call, tool call, validation, guardrail trip..."""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field

EventType = Literal["llm_call", "tool_call", "validation", "guardrail_trip",
                    "interrupt", "resume", "override", "fallback"]


class TraceEvent(BaseModel):
    trace_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    case_id: str
    ts: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    node: str
    event_type: EventType
    agent: Optional[str] = None
    tool: Optional[str] = None
    payload_ref: Optional[str] = None
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0

    @property
    def tokens(self) -> int:
        return self.tokens_in + self.tokens_out
