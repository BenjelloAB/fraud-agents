"""Circuit breaker, timeout guard and breaker-through-specialist behaviour (all offline)."""
from __future__ import annotations

import time

import pytest

from src.agents.guardrails_basic import CircuitBreaker, args_hash
from src.agents.specialists import run_behavior_specialist
from src.contracts.schemas import Case, ToolError
from src.observability.logger import TraceLogger


class Counter:
    """Callable tool double: fails (ToolError) for the first `fail_n` calls unless `always_fail`."""

    def __init__(self, fail_n=0, always_fail=False, raises=False):
        self.calls, self.fail_n, self.always_fail, self.raises = 0, fail_n, always_fail, raises

    def __call__(self, x=None):
        self.calls += 1
        if self.raises and (self.always_fail or self.calls <= self.fail_n):
            raise RuntimeError("boom")
        if self.always_fail or self.calls <= self.fail_n:
            return ToolError(tool="t", error_type="upstream", message="down", retryable=True)
        return {"ok": x}


def test_three_consecutive_failures_then_fourth_short_circuits():
    br, t = CircuitBreaker(), Counter(always_fail=True)
    for i in range(3):                                   # different args each time -> only the consecutive rule trips
        assert br.call("t", t, i).error_type == "upstream"
    assert t.calls == 3
    out = br.call("t", t, 99)
    assert isinstance(out, ToolError) and out.error_type == "circuit_open" and out.retryable is False
    assert out.tool == "t" and t.calls == 3              # underlying tool NOT called
    assert br.is_open("t")


def test_two_identical_failures_then_third_identical_short_circuits():
    br, t = CircuitBreaker(), Counter(always_fail=True)
    assert br.call("t", t, "same").error_type == "upstream"
    assert br.call("t", t, "same").error_type == "upstream"
    out = br.call("t", t, "same")
    assert out.error_type == "circuit_open" and t.calls == 2
    assert "identical" in out.message
    assert not br.is_open("t")                           # tool-level breaker still closed (only 2 consecutive)
    assert br.call("t", t, "different").error_type == "upstream"   # a different call still goes through
    assert t.calls == 3


def test_success_resets_consecutive_counter():
    br, t = CircuitBreaker(), Counter(fail_n=2)
    assert br.call("t", t, 1).error_type == "upstream"
    assert br.call("t", t, 2).error_type == "upstream"
    assert br.call("t", t, 3) == {"ok": 3}               # success
    assert br.snapshot()["consecutive"]["t"] == 0
    t2 = Counter(always_fail=True)
    for i in range(3):
        br.call("t", t2, 100 + i)
    assert br.call("t", t2, 1000).error_type == "circuit_open"


def test_success_clears_identical_counter_for_that_call():
    br, t = CircuitBreaker(), Counter(fail_n=1)
    assert br.call("t", t, "k").error_type == "upstream"
    assert br.call("t", t, "k") == {"ok": "k"}
    assert br.snapshot()["identical"] == {}


def test_exceptions_are_converted_and_counted():
    br, t = CircuitBreaker(), Counter(always_fail=True, raises=True)
    for i in range(3):
        out = br.call("t", t, i)
        assert isinstance(out, ToolError) and out.error_type == "internal_error" and "boom" in out.message
    assert br.call("t", t, 7).error_type == "circuit_open"


def test_tools_are_isolated():
    br = CircuitBreaker()
    bad = Counter(always_fail=True)
    for i in range(3):
        br.call("a", bad, i)
    assert br.call("a", bad, 9).error_type == "circuit_open"
    assert br.call("b", Counter(), 1) == {"ok": 1}


def test_refused_calls_do_not_deepen_the_breaker_and_reset_closes_it():
    br, t = CircuitBreaker(), Counter(always_fail=True)
    for i in range(3):
        br.call("t", t, i)
    for i in range(5):
        assert br.call("t", t, 50 + i).error_type == "circuit_open"
    assert br.snapshot()["consecutive"]["t"] == 3 and len(br.trips) == 5
    br.reset("t")
    assert br.call("t", t, 1).error_type == "upstream"   # reaches the tool again


def test_custom_thresholds_and_validation():
    br, t = CircuitBreaker(max_consecutive_failures=1, max_identical_failures=5), Counter(always_fail=True)
    br.call("t", t, 1)
    assert br.call("t", t, 2).error_type == "circuit_open"
    with pytest.raises(ValueError):
        CircuitBreaker(0, 2)


def test_timeout_returns_retryable_tool_error_and_counts_as_failure():
    br = CircuitBreaker()

    def slow(x):
        time.sleep(0.4)
        return x

    t0 = time.perf_counter()
    out = br.call("slow", slow, 1, timeout_s=0.05)
    assert time.perf_counter() - t0 < 0.3
    assert isinstance(out, ToolError) and out.error_type == "timeout" and out.retryable
    assert br.snapshot()["consecutive"]["slow"] == 1


def test_args_hash_is_stable_and_value_based():
    c1 = Case(case_id="c", dataset="ieee", transaction_id="1", entity_id="e", amount=1.0, event_time=5)
    c2 = Case(case_id="c", dataset="ieee", transaction_id="1", entity_id="e", amount=1.0, event_time=5)
    c3 = c1.model_copy(update={"amount": 2.0})
    assert args_hash(c1, a=1) == args_hash(c2, a=1) != args_hash(c3, a=1)


# --------------------------------------------------------------- through the specialist wrapper
class MemLogger(TraceLogger):
    def __init__(self):
        super().__init__(None, enabled=True)
        self.events = []

    def log(self, event):
        self.events.append(event)


def _case(i=1):
    return Case(case_id=f"c{i}", dataset="ieee", transaction_id=str(i), entity_id="e1", amount=10.0, event_time=100)


def test_specialist_refuses_when_breaker_open_and_emits_guardrail_trip():
    br, log, calls = CircuitBreaker(), MemLogger(), []

    def failing(case, **kw):
        calls.append(case.transaction_id)
        return ToolError(tool="behavior_analyst", error_type="KeyError", message="x")

    for i in range(3):
        out, prompt = run_behavior_specialist(_case(i), br, log, tool_fn=failing)
        assert isinstance(out, ToolError) and out.error_type == "KeyError" and prompt == ""
    out, prompt = run_behavior_specialist(_case(4), br, log, tool_fn=failing)
    assert out.error_type == "circuit_open" and len(calls) == 3 and prompt == ""
    types = [e.event_type for e in log.events]
    assert types.count("tool_call") == 4 and types.count("guardrail_trip") == 1
    assert types[-2:] == ["tool_call", "guardrail_trip"]


def test_specialist_identical_failing_case_trips_on_third_call():
    br, calls = CircuitBreaker(), []

    def failing(case, **kw):
        calls.append(1)
        return ToolError(tool="behavior_analyst", error_type="KeyError", message="x")

    for _ in range(2):
        run_behavior_specialist(_case(7), br, MemLogger(), tool_fn=failing)
    out, _ = run_behavior_specialist(_case(7), br, MemLogger(), tool_fn=failing)
    assert out.error_type == "circuit_open" and len(calls) == 2


def test_tool_exception_never_escapes_specialist():
    def exploding(case, **kw):
        raise ValueError("kaboom")

    out, _ = run_behavior_specialist(_case(), CircuitBreaker(), MemLogger(), tool_fn=exploding)
    assert isinstance(out, ToolError) and out.error_type == "internal_error"


def test_specialist_timeout_uses_registry_timeout_by_default_and_is_overridable():
    def slow(case, **kw):
        time.sleep(0.4)

    out, _ = run_behavior_specialist(_case(), CircuitBreaker(), MemLogger(), tool_fn=slow, timeout_s=0.05)
    assert out.error_type == "timeout"
