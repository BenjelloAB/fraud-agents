"""Circuit breaker + timeout guard for tool calls (S3 loops & errors).

Rules (defaults from configs/agents.yaml):
  * `max_consecutive_failures` (3): after 3 consecutive failures of a tool, the 4th call to that tool is refused.
  * `max_identical_failures` (2): after 2 failures of the SAME (tool, arguments), a 3rd identical call is refused.
  * A refused call returns ToolError(error_type="circuit_open", retryable=False) WITHOUT invoking the tool.
A "failure" is a returned ToolError or a raised exception (converted to ToolError). A success resets the tool's
consecutive counter and the identical-failure counter of that exact call. State is per breaker instance (use one
breaker per case/run); `reset()` closes it manually. Thread-safe (M7 may run the behavior and graph steps in
parallel). Refused calls never count as failures, so the breaker cannot lock itself deeper.
"""
from __future__ import annotations

import hashlib
import json
import threading
from typing import Any, Callable, Optional

from pydantic import BaseModel

from src.contracts.schemas import ToolError


def _canon(o: Any) -> Any:
    if isinstance(o, BaseModel):
        return o.model_dump(mode="json")
    if isinstance(o, dict):
        return {str(k): _canon(v) for k, v in sorted(o.items(), key=lambda kv: str(kv[0]))}
    if isinstance(o, (list, tuple)):
        return [_canon(v) for v in o]
    if isinstance(o, (str, int, float, bool)) or o is None:
        return o
    return repr(o)


def args_hash(*args: Any, **kwargs: Any) -> str:
    """Stable short hash of call arguments (pydantic models by value)."""
    blob = json.dumps({"a": _canon(args), "k": _canon(kwargs)}, sort_keys=True, default=repr)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def run_with_timeout(fn: Callable, args: tuple, kwargs: dict, timeout_s: Optional[float], tool: str) -> Any:
    """Run fn(*args, **kwargs); on timeout return a retryable ToolError. A timed-out call cannot be killed in
    Python: its daemon thread is abandoned (its late result is discarded)."""
    if timeout_s is None:
        return fn(*args, **kwargs)
    box: dict[str, Any] = {}

    def target():
        try:
            box["value"] = fn(*args, **kwargs)
        except BaseException as e:      # noqa: BLE001 - re-raised in the caller's thread
            box["error"] = e

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        return ToolError(tool=tool, error_type="timeout", message=f"no result within {timeout_s}s", retryable=True)
    if "error" in box:
        raise box["error"]
    return box["value"]


class CircuitBreaker:
    def __init__(self, max_consecutive_failures: int = 3, max_identical_failures: int = 2):
        if max_consecutive_failures < 1 or max_identical_failures < 1:
            raise ValueError("thresholds must be >= 1")
        self.max_consecutive_failures = max_consecutive_failures
        self.max_identical_failures = max_identical_failures
        self._lock = threading.Lock()
        self._consecutive: dict[str, int] = {}
        self._identical: dict[tuple[str, str], int] = {}
        self._open: dict[str, str] = {}              # tool -> reason it was opened
        self.trips: list[dict] = []                  # audit log of refusals (reason, tool)

    # ------------------------------------------------------------------ state
    def check(self, tool: str, key: str) -> Optional[ToolError]:
        """Return a circuit_open ToolError if this call must be refused, else None."""
        with self._lock:
            reason = None
            if self._consecutive.get(tool, 0) >= self.max_consecutive_failures:
                reason = f"{self._consecutive[tool]} consecutive failures of '{tool}'"
            elif self._identical.get((tool, key), 0) >= self.max_identical_failures:
                reason = f"{self._identical[(tool, key)]} identical failing calls to '{tool}'"
            if reason is None:
                return None
            self.trips.append({"tool": tool, "reason": reason})
        return ToolError(tool=tool, error_type="circuit_open", message=f"circuit open: {reason}", retryable=False)

    def record_success(self, tool: str, key: str) -> None:
        with self._lock:
            self._consecutive[tool] = 0
            self._identical.pop((tool, key), None)

    def record_failure(self, tool: str, key: str) -> None:
        with self._lock:
            self._consecutive[tool] = self._consecutive.get(tool, 0) + 1
            self._identical[(tool, key)] = self._identical.get((tool, key), 0) + 1

    def is_open(self, tool: str) -> bool:
        with self._lock:
            return self._consecutive.get(tool, 0) >= self.max_consecutive_failures

    def reset(self, tool: Optional[str] = None) -> None:
        with self._lock:
            if tool is None:
                self._consecutive.clear(); self._identical.clear()
            else:
                self._consecutive.pop(tool, None)
                for k in [k for k in self._identical if k[0] == tool]:
                    del self._identical[k]

    def snapshot(self) -> dict:
        with self._lock:
            return {"consecutive": dict(self._consecutive),
                    "identical": {f"{t}:{h}": n for (t, h), n in self._identical.items()}}

    # ------------------------------------------------------------------- call
    def call(self, tool: str, fn: Callable, *args: Any, key: Optional[str] = None,
             timeout_s: Optional[float] = None, **kwargs: Any) -> Any:
        """Invoke fn through the breaker. Returns fn's result, or a ToolError (circuit_open / timeout /
        exception converted). Never raises. `key` overrides the argument hash used for identical-call detection."""
        k = key if key is not None else args_hash(*args, **kwargs)
        refused = self.check(tool, k)
        if refused is not None:
            return refused
        try:
            out = run_with_timeout(fn, args, kwargs, timeout_s, tool)
        except Exception as e:           # noqa: BLE001 - tool boundary
            out = ToolError(tool=tool, error_type="internal_error", message=f"{type(e).__name__}: {e}"[:300],
                            retryable=False)
        if isinstance(out, ToolError):
            self.record_failure(tool, k)
        else:
            self.record_success(tool, k)
        return out
