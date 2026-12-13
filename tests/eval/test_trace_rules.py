"""Runs all scenarios into reports/traces/m7_sample_traces.jsonl, then checks course trace rules by code."""
from __future__ import annotations

import importlib.util
import json
from collections import defaultdict
from pathlib import Path

import pytest

from src.agents.registry import ALLOWED_PLAN_STEPS

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "reports" / "traces" / "m7_sample_traces.jsonl"

_spec = importlib.util.spec_from_file_location("m7_scenarios", ROOT / "tests" / "integration" / "test_arbiter.py")
scenarios = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scenarios)

N_SCENARIOS = 6


@pytest.fixture(scope="module")
def traces(tmp_path_factory):
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE.unlink(missing_ok=True)
    for name in ("low_risk", "retry", "fallback", "override", "tool_failure", "budget"):
        getattr(scenarios, f"scenario_{name}")(SAMPLE, tmp_path_factory.mktemp(name))
    grouped = defaultdict(list)
    for line in SAMPLE.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        grouped[event["trace_id"]].append(event)
    assert len(grouped) == N_SCENARIOS
    return list(grouped.values())


def _first(events, pred):
    return next((i for i, e in enumerate(events) if pred(e)), None)


def test_plan_validated_before_any_tool_call(traces):
    for events in traces:
        tool = _first(events, lambda e: e["event_type"] == "tool_call")
        if tool is None:
            continue
        ready = _first(events, lambda e: e["node"] == "plan_validator"
                       and (e["payload_ref"] or "").startswith(("plan_ok", "fallback_plan")))
        assert ready is not None and ready < tool


def test_risk_precedes_arbiter_decide(traces):
    for events in traces:
        decide = _first(events, lambda e: e["event_type"] == "llm_call" and e["agent"] == "arbiter_decide")
        if decide is None:
            continue
        risk = _first(events, lambda e: e["event_type"] == "tool_call" and e["tool"] == "risk_evaluator"
                      and e["payload_ref"].endswith("outcome=ok"))
        assert risk is not None and risk < decide


def test_interrupt_for_every_hold_or_block(traces):
    seen = 0
    for events in traces:
        proposed = [e["payload_ref"] for e in events
                    if (e["node"] in ("node_decide", "node_failsafe"))
                    and (e["payload_ref"] or "").startswith(("action=HOLD", "action=BLOCK"))]
        if proposed:
            seen += 1
            assert any(e["event_type"] == "interrupt" for e in events)
    assert seen >= 3


def test_no_unregistered_tools(traces):
    for events in traces:
        for e in events:
            if e["tool"]:
                assert e["tool"] in ALLOWED_PLAN_STEPS
