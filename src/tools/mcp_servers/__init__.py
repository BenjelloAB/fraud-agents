"""Minimal MCP server base (JSON-RPC 2.0) with Tools / Resources / Prompts.

Works with no SDK installed: `handle()` is a pure function used by the stdio
loop, the Streamable-HTTP endpoint (POST /mcp, bearer token, no SSE) and by the
in-process transport used in tests. Primitive ownership ("who decides?"):
  Tools -> the LLM decides | Resources -> the host app decides | Prompts -> the user decides.
"""
from __future__ import annotations

import hashlib
import json
import sys
from typing import Any, Callable

PROTOCOL_VERSION = "2025-06-18"


def tool_hash(tool: dict) -> str:
    """SHA-256 over description + inputSchema (anti tool-poisoning pin)."""
    payload = json.dumps({"description": tool["description"], "inputSchema": tool["inputSchema"]},
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}


def _validate(args: dict, schema: dict) -> str | None:
    props = schema.get("properties", {})
    for req in schema.get("required", []):
        if req not in args:
            return f"missing required argument: {req}"
    for k, v in args.items():
        if k not in props:
            return f"unknown argument: {k}"          # closed argument set
        t = props[k].get("type")
        if t in _TYPES and (not isinstance(v, _TYPES[t]) or (t == "integer" and isinstance(v, bool))):
            return f"argument {k} must be {t}"
        if "enum" in props[k] and v not in props[k]["enum"]:
            return f"argument {k} must be one of {props[k]['enum']}"
    return None


class MCPServerBase:
    name = "base"
    version = "1.0.0"

    def __init__(self) -> None:
        self._tools: dict[str, dict] = {}
        self._resources: dict[str, Callable[[], str]] = {}
        self._templates: dict[str, Callable[[str], str]] = {}   # prefix -> fn(rest)
        self._prompts: dict[str, dict] = {}

    # --- registration -------------------------------------------------
    def add_tool(self, name: str, description: str, input_schema: dict, fn: Callable[..., Any]) -> None:
        self._tools[name] = {"name": name, "description": description,
                             "inputSchema": input_schema, "fn": fn}

    def add_resource(self, uri: str, fn: Callable[[], str]) -> None:
        self._resources[uri] = fn

    def add_resource_template(self, prefix: str, fn: Callable[[str], str]) -> None:
        self._templates[prefix] = fn

    def add_prompt(self, name: str, description: str, arguments: list[str], template: str) -> None:
        self._prompts[name] = {"name": name, "description": description,
                               "arguments": [{"name": a, "required": True} for a in arguments],
                               "template": template}

    # --- public catalogue ----------------------------------------------
    def list_tools(self) -> list[dict]:
        return [{k: v for k, v in t.items() if k != "fn"} for t in self._tools.values()]

    # --- JSON-RPC --------------------------------------------------------
    def handle(self, req: dict) -> dict | None:
        rid, method, params = req.get("id"), req.get("method", ""), req.get("params") or {}
        if rid is None and method.startswith("notifications/"):
            return None
        try:
            result = self._dispatch(method, params)
        except KeyError as exc:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"not found: {exc}"}}
        except Exception as exc:  # never leak stack traces
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": type(exc).__name__}}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def _dispatch(self, method: str, p: dict) -> dict:
        if method == "initialize":
            return {"protocolVersion": PROTOCOL_VERSION, "serverInfo": {"name": self.name, "version": self.version},
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.list_tools()}
        if method == "tools/call":
            return self._call_tool(p.get("name", ""), p.get("arguments") or {})
        if method == "resources/list":
            return {"resources": [{"uri": u, "name": u} for u in self._resources]}
        if method == "resources/read":
            return {"contents": [{"uri": p["uri"], "mimeType": "text/plain", "text": self._read(p["uri"])}]}
        if method == "prompts/list":
            return {"prompts": [{k: v for k, v in pr.items() if k != "template"} for pr in self._prompts.values()]}
        if method == "prompts/get":
            pr = self._prompts[p["name"]]
            text = pr["template"].format(**{a["name"]: (p.get("arguments") or {}).get(a["name"], "") for a in pr["arguments"]})
            return {"messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
        raise KeyError(method)

    def _read(self, uri: str) -> str:
        if uri in self._resources:
            return self._resources[uri]()
        for prefix, fn in self._templates.items():
            if uri.startswith(prefix):
                return fn(uri[len(prefix):])
        raise KeyError(uri)

    def _call_tool(self, name: str, args: dict) -> dict:
        tool = self._tools.get(name)
        if tool is None:
            return self._err(f"unknown tool: {name}")
        bad = _validate(args, tool["inputSchema"])
        if bad:
            return self._err(bad)
        try:
            out = tool["fn"](**args)
        except ValueError as exc:       # clamp / validation errors from queries.py
            return self._err(f"invalid_request: {exc}")
        except Exception as exc:
            return self._err(f"tool_failure: {type(exc).__name__}")
        return {"isError": False, "content": [{"type": "text", "text": json.dumps(out, default=str)}],
                "structuredContent": out}

    @staticmethod
    def _err(msg: str) -> dict:
        return {"isError": True, "content": [{"type": "text", "text": msg}]}

    # --- transports --------------------------------------------------------
    def serve_stdio(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                resp = self.handle(json.loads(line))
            except json.JSONDecodeError:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()

    def http_app(self, bearer_token: str):
        """Streamable HTTP: POST /mcp with bearer token (no deprecated HTTP+SSE)."""
        from fastapi import FastAPI, Header, HTTPException, Request
        from fastapi.responses import JSONResponse, Response

        app = FastAPI(title=self.name)

        @app.post("/mcp")
        async def mcp(request: Request, authorization: str = Header(default="")):
            if authorization != f"Bearer {bearer_token}":
                raise HTTPException(status_code=401, detail="unauthorized")
            resp = self.handle(await request.json())
            return Response(status_code=202) if resp is None else JSONResponse(resp)

        return app
