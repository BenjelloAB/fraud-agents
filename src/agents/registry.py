"""Single-source-of-truth agent/tool registry, loaded from configs/agents.yaml and validated at import.

Exports
  AGENT_REGISTRY      dict[str, AgentSpec]  (insertion order = canonical order of the yaml)
  ALLOWED_PLAN_STEPS  tuple[str, ...]       exactly the registry keys; M7's plan validator must use this
  TOOL_REGISTRY       dict[str, ToolSpec]   tool name -> lazily resolved callable
  AllowedToolLiteral  the `ToolName` Literal from src.contracts.schemas (re-exported; same names, checked here)
  GUARDRAILS / LLM_CFG  parsed guardrail and llm sections
"""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import Callable, Optional, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.contracts import schemas
from src.contracts.schemas import ToolName

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "agents.yaml"
PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
AllowedToolLiteral = ToolName
_BUILTIN_TYPES = {"int", "str", "float", "bool", "None"}


class RegistryError(ValueError):
    pass


class AgentSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: str
    description: str
    allowed_tools: tuple[str, ...]
    input: tuple[str, ...]
    output: str
    timeout_s: float = Field(gt=0)
    token_budget: int = Field(gt=0)
    prompt: Optional[str] = None

    @field_validator("allowed_tools")
    @classmethod
    def _tools_known(cls, v):
        bad = [t for t in v if t not in get_args(ToolName)]
        if bad:
            raise ValueError(f"unknown tool names {bad}")
        return v


class ToolSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: str
    callable_path: Optional[str] = None
    note: Optional[str] = None

    @property
    def implemented(self) -> bool:
        return self.callable_path is not None

    def resolve(self) -> Callable:
        if self.callable_path is None:
            raise RegistryError(f"tool '{self.name}' has no callable in this module ({self.note})")
        mod, _, fn = self.callable_path.partition(":")
        return getattr(importlib.import_module(mod), fn)


def _check_type_names(spec: AgentSpec) -> None:
    for t in (*spec.input, spec.output):
        for part in (p.strip() for p in t.split("|")):
            if part not in _BUILTIN_TYPES and not hasattr(schemas, part):
                raise RegistryError(f"agent '{spec.name}': type '{part}' is not a contract in schemas.py")


def load_registry(path: Path = CONFIG_PATH) -> tuple[dict[str, AgentSpec], dict[str, ToolSpec], dict, dict]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    agents = {n: AgentSpec(name=n, **d) for n, d in raw["agents"].items()}
    tools = {n: ToolSpec(name=n, callable_path=d.get("callable"), note=d.get("note")) for n, d in raw["tools"].items()}
    allowed = set(get_args(ToolName))
    if set(agents) != allowed:
        raise RegistryError(f"registry agents {sorted(agents)} != ToolName literal {sorted(allowed)}")
    if set(tools) != allowed:
        raise RegistryError(f"tools section {sorted(tools)} != ToolName literal {sorted(allowed)}")
    for spec in agents.values():
        _check_type_names(spec)
        if spec.prompt and not (PROMPT_DIR / f"{spec.prompt}.md").exists():
            raise RegistryError(f"agent '{spec.name}': prompt file {spec.prompt}.md missing")
    return agents, tools, raw.get("guardrails", {}), raw.get("llm", {})


AGENT_REGISTRY, TOOL_REGISTRY, GUARDRAILS, LLM_CFG = load_registry()
ALLOWED_PLAN_STEPS: tuple[str, ...] = tuple(AGENT_REGISTRY)


def tools_for(agent: str) -> tuple[str, ...]:
    return AGENT_REGISTRY[agent].allowed_tools


def assert_tool_allowed(agent: str, tool: str) -> None:
    """Closed tool lists: a specialist can only call what the registry lists for it."""
    if tool not in AGENT_REGISTRY[agent].allowed_tools:
        raise RegistryError(f"agent '{agent}' may not call '{tool}' (allowed: {AGENT_REGISTRY[agent].allowed_tools})")


def resolve_tool(tool: str) -> Callable:
    return TOOL_REGISTRY[tool].resolve()
