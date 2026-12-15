"""M9 : socle MCP minimal (JSON-RPC 2.0) : tools / resources / prompts, stdio et HTTP « Streamable » (POST /mcp).

Sécurité : arguments validés strictement (clés inconnues refusées, bornes, longueurs), aucun Cypher/SQL brut,
hachage SHA-256 de chaque description d'outil (vérifié côté hôte), jeton bearer pour HTTP. Pas de SSE.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import sys
from pathlib import Path
from typing import Any, Callable, TextIO

import yaml

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[3]
PROTOCOL_VERSION = "2025-03-26"
_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}


class RPCError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def tool_hash(tool: dict) -> str:
    """SHA-256 de description + inputSchema (défense contre l'empoisonnement de description d'outil)."""
    payload = json.dumps({"description": tool["description"], "inputSchema": tool["inputSchema"]},
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_args(schema: dict, args: Any) -> dict:
    props = schema.get("properties", {})
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    extra = set(args) - set(props)
    if extra:
        raise ValueError(f"unexpected arguments: {sorted(extra)}")
    for k in schema.get("required", []):
        if k not in args:
            raise ValueError(f"missing argument: {k}")
    for k, v in args.items():
        spec = props[k]
        typ = spec["type"]
        if typ in ("integer", "number") and isinstance(v, bool):
            raise ValueError(f"{k}: wrong type")
        if not isinstance(v, _TYPES[typ]) or (typ == "integer" and isinstance(v, float)):
            raise ValueError(f"{k}: wrong type")
        if "enum" in spec and v not in spec["enum"]:
            raise ValueError(f"{k}: not in {spec['enum']}")
        if "minimum" in spec and v < spec["minimum"]:
            raise ValueError(f"{k}: below minimum {spec['minimum']}")
        if "maximum" in spec and v > spec["maximum"]:
            raise ValueError(f"{k}: above maximum {spec['maximum']}")
        if typ == "string" and len(v) > spec.get("maxLength", 200):
            raise ValueError(f"{k}: too long")
    return args


def read_policy(uri: str) -> str:
    if uri == "policy://cost-matrix":
        return (ROOT / "configs" / "cost_matrix.yaml").read_text(encoding="utf-8")
    if uri == "policy://rules":
        g = yaml.safe_load((ROOT / "configs" / "graph.yaml").read_text(encoding="utf-8")) or {}
        return json.dumps({"heuristics": g.get("heuristics", {}), "guardrails": g.get("guardrails", {})}, sort_keys=True)
    raise ValueError(f"unknown policy resource: {uri}")


def _err(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


class MCPServer:
    name = "mcp-server"

    def __init__(self):
        self.tools: dict[str, dict] = {}
        self.resources: list[tuple[str, str, Callable[[str], str]]] = []
        self.prompts: dict[str, dict] = {}
        self.add_resource("policy://", "Politiques en lecture seule (matrice de coûts, règles)", read_policy)

    # ------------------------------------------------------------- enregistrement
    def add_tool(self, name: str, description: str, properties: dict, required: list[str], fn: Callable[..., Any]):
        schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
        self.tools[name] = {"name": name, "description": description, "inputSchema": schema, "fn": fn}

    def add_resource(self, uri_prefix: str, description: str, reader: Callable[[str], str]):
        self.resources.append((uri_prefix, description, reader))

    def add_prompt(self, name: str, description: str, arguments: list[str], builder: Callable[[dict], str]):
        self.prompts[name] = {"name": name, "description": description, "arguments": arguments, "builder": builder}

    # ------------------------------------------------------------- protocole
    def handle(self, req: Any) -> dict | None:
        if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or "method" not in req:
            return _err(req.get("id") if isinstance(req, dict) else None, -32600, "invalid request")
        rid = req.get("id")
        if rid is None:                      # notification : pas de réponse
            return None
        try:
            return {"jsonrpc": "2.0", "id": rid, "result": self._dispatch(req["method"], req.get("params") or {})}
        except RPCError as e:
            return _err(rid, e.code, e.message)

    def _dispatch(self, method: str, params: dict) -> dict:
        if method == "initialize":
            return {"protocolVersion": PROTOCOL_VERSION, "serverInfo": {"name": self.name, "version": "1.0"},
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [{k: t[k] for k in ("name", "description", "inputSchema")} for t in self.tools.values()]}
        if method == "tools/call":
            return self._call_tool(params.get("name"), params.get("arguments") or {})
        if method == "resources/list":
            return {"resources": [{"uri": p, "name": p, "description": d} for p, d, _ in self.resources]}
        if method == "resources/read":
            uri = params.get("uri", "")
            for prefix, _, reader in self.resources:
                if isinstance(uri, str) and uri.startswith(prefix):
                    try:
                        return {"contents": [{"uri": uri, "mimeType": "text/plain", "text": reader(uri)}]}
                    except (ValueError, KeyError, OSError) as e:
                        raise RPCError(-32602, f"resource error: {type(e).__name__}") from e
            raise RPCError(-32602, "unknown resource")
        if method == "prompts/list":
            return {"prompts": [{k: p[k] for k in ("name", "description", "arguments")} for p in self.prompts.values()]}
        if method == "prompts/get":
            p = self.prompts.get(params.get("name"))
            if p is None:
                raise RPCError(-32602, "unknown prompt")
            try:
                text = p["builder"](params.get("arguments") or {})
            except ValueError as e:
                raise RPCError(-32602, str(e)) from e
            return {"messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
        raise RPCError(-32601, f"method not found: {method}")

    def _call_tool(self, name: Any, args: Any) -> dict:
        tool = self.tools.get(name) if isinstance(name, str) else None
        if tool is None:
            raise RPCError(-32602, "unknown tool")
        try:
            out = tool["fn"](**validate_args(tool["inputSchema"], args))
            return {"isError": False, "structuredContent": out,
                    "content": [{"type": "text", "text": json.dumps(out, default=str)}]}
        except Exception as e:  # noqa: BLE001  (une erreur d'outil devient isError, jamais une exception réseau)
            log.warning("tool %s failed", name, exc_info=True)
            return {"isError": True, "content": [{"type": "text", "text": f"tool_failure: {type(e).__name__}"}]}

    # ------------------------------------------------------------- transports
    def serve_stdio(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
        stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                resp = self.handle(json.loads(line))
            except json.JSONDecodeError:
                resp = _err(None, -32700, "parse error")
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()

    def http_app(self, bearer_token: str):
        """POST /mcp avec jeton bearer. Pas de SSE, pas de transmission de jeton à d'autres services."""
        from fastapi import FastAPI, Request
        from fastapi.responses import JSONResponse, Response

        app = FastAPI(title=self.name)

        @app.post("/mcp")
        async def mcp(request: Request):
            auth = request.headers.get("authorization", "")
            ok = auth.startswith("Bearer ") and hmac.compare_digest(auth[7:], bearer_token)
            if not ok:
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            try:
                body = await request.json()
            except Exception:  # noqa: BLE001
                return JSONResponse(_err(None, -32700, "parse error"), status_code=400)
            resp = self.handle(body)
            return Response(status_code=202) if resp is None else JSONResponse(resp)

        return app
