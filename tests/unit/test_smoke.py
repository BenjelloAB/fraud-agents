import pytest
from pydantic import ValidationError
from src.config import load_global
from src.contracts.trace import TraceEvent
from src.observability.logger import TraceLogger


def test_split_ratios_sum_to_one():
    c = load_global().split
    assert abs(c.train + c.val + c.test - 1) < 1e-9


def test_env_override(monkeypatch):
    monkeypatch.setenv("FA__label_delay__paysim_steps", "48")
    assert load_global().label_delay.paysim_steps == 48


def test_trace_event_round_trip():
    e = TraceEvent(case_id="c1", node="n", event_type="tool_call")
    assert TraceEvent.model_validate_json(e.model_dump_json()) == e


def test_trace_event_rejects_unknown_type():
    with pytest.raises(ValidationError):
        TraceEvent(case_id="c1", node="n", event_type="nope")


def test_logger_noop_then_enabled(tmp_path):
    p = tmp_path / "t.jsonl"
    ev = TraceEvent(case_id="c1", node="n", event_type="llm_call")
    TraceLogger(p, enabled=False).log(ev)
    assert not p.exists()
    TraceLogger(p, enabled=True).log(ev)
    assert len(p.read_text().splitlines()) == 1
