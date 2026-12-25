"""Provider-agnostic structured-output LLM client (course S3: stateless LLM, constrained output,
timeouts, bounded retries, explicit token accounting).

* `FakeLLMClient`  - deterministic, offline, with failure injection (for M7 retry/fallback/breaker tests).
* `OpenAICompatibleClient` - OpenAI / Groq / OpenRouter / Ollama via OPENAI_BASE_URL + OPENAI_API_KEY.

Contract: `generate_structured(...)` returns `(parsed_model, LLMResponse)` or RAISES `LLMError`
(`LLMParseError`, `LLMTimeoutError`, ...). It never returns an unvalidated object. Callers (M7) own the
outer retry / fallback / circuit-breaker policy and the TraceEvent logging.
"""
from __future__ import annotations
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    def __init__(self, message: str, retryable: bool = False, raw_text: str = ""):
        super().__init__(message)
        self.retryable, self.raw_text = retryable, raw_text


class LLMParseError(LLMError):
    """Output was not valid JSON for the requested schema."""


class LLMTimeoutError(LLMError):
    def __init__(self, message: str, raw_text: str = ""):
        super().__init__(message, retryable=True, raw_text=raw_text)


class LLMResponse(BaseModel):
    raw_text: str
    parsed: Optional[BaseModel] = None
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    model: str = "fake"


def approx_tokens(text: str) -> int:
    """Deterministic ~4 chars/token estimate (used by the fake client and as an API fallback)."""
    return max(1, len(text) // 4)


def _strip_fences(text: str) -> str:
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, flags=re.S)
    return m.group(1) if m else t


class BaseLLMClient(ABC):
    @abstractmethod
    def generate_structured(self, system_prompt: str, user_prompt: str, schema: Type[T],
                            temperature: float = 0.0, timeout_s: float = 15.0) -> tuple[T, LLMResponse]:
        ...


# ============================================================================ fake
ScriptValue = Any  # BaseModel | dict | str(JSON) | Callable[[str, str, Type], ...] | list of these


class FakeLLMClient(BaseLLMClient):
    """Offline deterministic client.

    responses: {schema_name: value}. value = BaseModel / dict / JSON string / callable(system, user, schema)
               / list of those (consumed in order, last one repeats).
    callback:  fn(system_prompt, user_prompt, schema) -> value; takes precedence over `responses`.
    fail_next_n: next N calls raise a retryable LLMError (simulates provider outage / 5xx).
    return_invalid_json_once: next call raises LLMParseError with garbage raw_text (the outer caller's
               retry then succeeds). Failure injection is consumed BEFORE any scripted response.
    timeout_next_n: next N calls raise LLMTimeoutError.
    Every call (including failed ones) is appended to `.calls` for assertions.
    """

    def __init__(self, responses: Optional[dict[str, ScriptValue]] = None,
                 callback: Optional[Callable[[str, str, Type[BaseModel]], ScriptValue]] = None,
                 fail_next_n: int = 0, return_invalid_json_once: bool = False,
                 timeout_next_n: int = 0, model: str = "fake"):
        self.responses = dict(responses or {})
        self.callback = callback
        self.fail_next_n = fail_next_n
        self.return_invalid_json_once = return_invalid_json_once
        self.timeout_next_n = timeout_next_n
        self.model = model
        self.calls: list[dict[str, Any]] = []
        self._cursor: dict[str, int] = {}

    def _next_value(self, system: str, user: str, schema: Type[T]) -> ScriptValue:
        if self.callback is not None:
            return self.callback(system, user, schema)
        name = schema.__name__
        if name not in self.responses:
            raise LLMError(f"FakeLLMClient: no scripted response for schema '{name}'")
        v = self.responses[name]
        if isinstance(v, list):
            i = self._cursor.get(name, 0)
            self._cursor[name] = min(i + 1, len(v) - 1)
            v = v[min(i, len(v) - 1)]
        return v

    @staticmethod
    def _to_json(v: ScriptValue, system: str, user: str, schema: Type[T]) -> str:
        if callable(v) and not isinstance(v, BaseModel):
            v = v(system, user, schema)
        if isinstance(v, BaseModel):
            return v.model_dump_json()
        if isinstance(v, (dict, list)):
            return json.dumps(v)
        return str(v)

    def generate_structured(self, system_prompt, user_prompt, schema, temperature=0.0, timeout_s=15.0):
        t0 = time.perf_counter()
        rec = {"system": system_prompt, "user": user_prompt, "schema": schema.__name__,
               "temperature": temperature, "outcome": None}
        self.calls.append(rec)
        if self.timeout_next_n > 0:
            self.timeout_next_n -= 1; rec["outcome"] = "timeout"
            raise LLMTimeoutError("FakeLLMClient: injected timeout")
        if self.fail_next_n > 0:
            self.fail_next_n -= 1; rec["outcome"] = "error"
            raise LLMError("FakeLLMClient: injected provider failure", retryable=True)
        if self.return_invalid_json_once:
            self.return_invalid_json_once = False; rec["outcome"] = "invalid_json"
            raise LLMParseError("FakeLLMClient: injected invalid JSON", raw_text="{not valid json,,")
        raw = self._to_json(self._next_value(system_prompt, user_prompt, schema), system_prompt, user_prompt, schema)
        try:
            parsed = schema.model_validate_json(_strip_fences(raw))
        except ValidationError as e:
            rec["outcome"] = "invalid_schema"
            raise LLMParseError(f"scripted output failed {schema.__name__} validation: {e.error_count()} error(s)",
                                raw_text=raw) from e
        rec["outcome"] = "ok"
        resp = LLMResponse(raw_text=raw, parsed=parsed, tokens_in=approx_tokens(system_prompt + user_prompt),
                           tokens_out=approx_tokens(raw), latency_ms=(time.perf_counter() - t0) * 1000, model=self.model)
        return parsed, resp


# ============================================================================ OpenAI-compatible
class OpenAICompatibleClient(BaseLLMClient):
    """Chat-completions client over plain urllib (no SDK needed).

    Env (.env supported): OPENAI_BASE_URL (default https://api.openai.com/v1), OPENAI_API_KEY, OPENAI_MODEL.
    The JSON Schema is injected into the system prompt and `response_format=json_object` is requested
    (widely supported; Ollama/Groq/OpenRouter differ on strict json_schema). Output is always validated
    with `schema.model_validate_json`; on a parse/validation error the client retries up to
    `max_parse_retries` times, feeding the error back. Transport errors are NOT retried here (the caller's
    circuit breaker owns that) and raise LLMError/LLMTimeoutError.
    """

    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None,
                 api_key: Optional[str] = None, max_parse_retries: int = 2):
        try:
            from src.config import load_env
            load_env()
        except Exception:  # config not importable in some stand-alone uses
            pass
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        self.max_parse_retries = max_parse_retries

    def _post(self, messages: list[dict], temperature: float, timeout_s: float) -> tuple[str, int, int]:
        body = json.dumps({"model": self.model, "messages": messages, "temperature": temperature,
                           "response_format": {"type": "json_object"}}).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "fraud-agents/1.0"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(f"{self.base_url}/chat/completions", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as r:
                data = json.loads(r.read().decode())
        except (socket.timeout, TimeoutError) as e:
            raise LLMTimeoutError(f"timeout after {timeout_s}s") from e
        except urllib.error.HTTPError as e:
            raise LLMError(f"HTTP {e.code}", retryable=e.code in (408, 429) or e.code >= 500) from e
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise LLMTimeoutError(f"timeout after {timeout_s}s") from e
            raise LLMError(f"connection error: {e.reason}", retryable=True) from e
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError("malformed provider response", retryable=False) from e
        u = data.get("usage") or {}
        return text, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)

    def generate_structured(self, system_prompt, user_prompt, schema, temperature=0.0, timeout_s=15.0):
        t0 = time.perf_counter()
        sys_full = (f"{system_prompt}\n\nRespond with ONE JSON object only (no prose, no code fences) that "
                    f"conforms to this JSON Schema:\n{json.dumps(schema.model_json_schema())}")
        messages = [{"role": "system", "content": sys_full}, {"role": "user", "content": user_prompt}]
        tin = tout = 0
        raw, last_err = "", ""
        for attempt in range(self.max_parse_retries + 1):
            raw, a, b = self._post(messages, temperature, timeout_s)
            tin += a or approx_tokens(sys_full + user_prompt); tout += b or approx_tokens(raw)
            try:
                parsed = schema.model_validate_json(_strip_fences(raw))
                return parsed, LLMResponse(raw_text=raw, parsed=parsed, tokens_in=tin, tokens_out=tout,
                                           latency_ms=(time.perf_counter() - t0) * 1000, model=self.model)
            except ValidationError as e:
                last_err = f"{e.error_count()} validation error(s): {str(e)[:300]}"
                messages = messages[:2] + [{"role": "assistant", "content": raw[:2000]},
                                           {"role": "user", "content": f"Invalid output ({last_err}). Return ONLY corrected JSON."}]
        raise LLMParseError(f"no valid {schema.__name__} after {self.max_parse_retries + 1} attempts: {last_err}",
                            retryable=False, raw_text=raw)
