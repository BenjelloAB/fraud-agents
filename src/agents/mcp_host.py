"""MCP host client: pins tool descriptions by SHA-256 and enforces specialist allow-lists.

MCP standardizes plugging, not trust:
  * tools/list is hashed (description + inputSchema) and compared with
    EXPECTED_TOOL_HASHES (configs/agents.yaml). Mismatch -> SecurityError (fail closed).
  * discovery never widens permissions: only tools in the specialist allow-list are callable.
  * isError results are mapped to ToolError; no token passthrough.

CLI:  python -m src.agents.mcp_host --print-hashes     (show YAML block)
      python -m src.agents.mcp_host --write-hashes     (append to configs/agents.yaml if absent)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Protocol

import yaml

from src.contracts.schemas import ToolError
from src.tools.mcp_servers import tool_hash

ROOT = Path(__file__).resolve().parents[2]
AGENTS_YAML = ROOT / "configs" / "agents.yaml"


class SecurityError(RuntimeError):
    """Raised when a tool description hash does not match the pinned value."""


class Transport(Protocol):
    def request(self, method: str, params: dict | None = None) -> dict: ...


class InProcessTransport:
    def __init__(self, server) -> None:
        self.server, self._id = server, 0

    def request(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        resp = self.server.handle({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})
        if "error" in resp:
            raise RuntimeError(resp["error"]["message"])
        return resp["result"]


class StdioTransport:
    def __init__(self, cmd: list[str]) -> None:
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=ROOT)
        self._id = 0

    def request(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        resp = json.loads(self.p.stdout.readline())
        if "error" in resp:
            raise RuntimeError(resp["error"]["message"])
        return resp["result"]

    def close(self) -> None:
        self.p.terminate()


def compute_hashes(server) -> dict[str, str]:
    return {t["name"]: tool_hash(t) for t in server.list_tools()}


def load_expected_hashes(server_name: str, path: Path = AGENTS_YAML) -> dict[str, str]:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return (cfg.get("EXPECTED_TOOL_HASHES") or {}).get(server_name, {})


class MCPHostClient:
    def __init__(self, transport: Transport, server_name: str, expected_hashes: dict[str, str],
                 allowed_tools: set[str]) -> None:
        self.t, self.server_name = transport, server_name
        self.expected, self.allowed = expected_hashes, set(allowed_tools)
        self._verified = False

    def list_tools(self) -> list[dict]:
        tools = self.t.request("tools/list")["tools"]
        for tool in tools:
            exp = self.expected.get(tool["name"])
            if exp is None or exp != tool_hash(tool):
                raise SecurityError(f"tool '{tool['name']}' on {self.server_name}: description hash mismatch (fail closed)")
        self._verified = True
        return [t for t in tools if t["name"] in self.allowed]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict | ToolError:
        if name not in self.allowed:
            return ToolError(tool=name, error_type="not_allowed", message="tool not in specialist allow-list", retryable=False)
        if not self._verified:
            self.list_tools()                      # hash check happens before first call
        try:
            res = self.t.request("tools/call", {"name": name, "arguments": arguments})
        except Exception as exc:
            return ToolError(tool=name, error_type="transport_error", message=type(exc).__name__, retryable=True)
        if res.get("isError"):
            text = (res.get("content") or [{}])[0].get("text", "error")
            return ToolError(tool=name, error_type="tool_error", message=text[:200], retryable=False)
        return res.get("structuredContent", {})

    def read_resource(self, uri: str) -> str:
        return self.t.request("resources/read", {"uri": uri})["contents"][0]["text"]


def _servers():
    from src.tools.mcp_servers.graph_server import GraphServer
    from src.tools.mcp_servers.txn_server import TxnServer
    return {"fraud-graph-server": GraphServer(tx_runner=lambda c, p: []), "txn-store-server": TxnServer(loader=lambda d: None)}


def hashes_yaml() -> str:
    block = {s.name: compute_hashes(s) for s in _servers().values()}
    return yaml.safe_dump({"EXPECTED_TOOL_HASHES": block}, sort_keys=True)


if __name__ == "__main__":
    if "--print-hashes" in sys.argv:
        print(hashes_yaml())
    elif "--write-hashes" in sys.argv:
        text = AGENTS_YAML.read_text(encoding="utf-8") if AGENTS_YAML.exists() else ""
        if "EXPECTED_TOOL_HASHES" in text:
            print("EXPECTED_TOOL_HASHES already present: remove it first to regenerate.")
        else:
            AGENTS_YAML.write_text(text.rstrip() + "\n\n" + hashes_yaml(), encoding="utf-8")
            print("written to", AGENTS_YAML)
