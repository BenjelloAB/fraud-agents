"""FastAPI service over the LangGraph supervisor.

Two graph flavours share node names, so either can resume the other's checkpoint:
  * supervisor: the real `build_supervisor_app` (any case in live/fake mode, unknown cases in cached);
  * replay:     cached mode only, for curated demo cases. Plan and evidence come from
                data/demo/demo_cases.jsonl (hand-written, ILLUSTRATIVE, not model output); router,
                fail-safe, interrupt, resume and finalize are the real graph_app nodes.
Single-process by design (one SQLite writer lock): run one uvicorn worker.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.agents.arbiter import ROOT, ArbiterConfig, ArbiterDeps
from src.agents.decision import PROMPT_VERSION, template_justification
from src.agents.faithfulness import score_faithfulness
from src.agents.graph_app import (NODE_FOR_TOOL, ArbiterState, build_supervisor_app, initial_state,
                                  make_nodes, pending_interrupt, sqlite_checkpointer, thread_config,
                                  wire_ending)
from src.agents.llm_client import LLMError, OpenAICompatibleClient
from src.api import schemas as api
from src.api.auth import require_analyst
from src.contracts.schemas import (BehaviorEvidence, Case, CaseRecord, Decision, GraphEvidence, Plan,
                                   RiskAssessment, SimilarCaseItem, SimilarCasesCard)
from src.memory.schema import LABEL_SOURCES
from src.memory.store import CaseStore
from src.observability.logger import TraceLogger

log = logging.getLogger("fraud_api")
ID_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,128}$")
# ASSUMPTION: mirrors the thresholds quoted in UI_SPEC App. B; verify the formula against decision.py.
GUARD_REL, GUARD_ABS = 0.15, {"ieee": 2.0, "paysim": 5.0}
LABEL_DELAY = {"ieee": 3600, "paysim": 1}      # ASSUMPTION: analyst label delay, in event_time units


# ------------------------------------------------------------------------------------------ settings
def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Minimal .env loader; real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


@dataclass
class Settings:
    llm_mode: str
    state_dir: Path
    demo_dir: Path
    trace_path: Path
    cors_origins: list[str]

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        mode = os.environ.get("LLM_MODE", "cached").lower()
        if mode not in ("fake", "cached", "live"):
            raise ValueError("LLM_MODE must be fake, cached or live")
        demo = Path(os.environ.get("DEMO_DIR", ROOT / "data" / "demo"))
        cached = mode == "cached"
        state = os.environ.get("API_STATE_DIR") or (demo / "state" if cached else ROOT / "data" / "memory")
        trace = os.environ.get("TRACE_PATH") or ROOT / "reports" / "traces" / (
            "demo_replay.jsonl" if cached else "api_traces.jsonl")
        origins = os.environ.get("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        return cls(mode, Path(state), demo, Path(trace), [o.strip() for o in origins.split(",") if o.strip()])


# ------------------------------------------------------------------------------------- sanitising
def clean_text(value: str, limit: int = 200) -> str:
    value = "".join(c if c.isprintable() else " " for c in value)
    return " ".join(re.sub(r"[<>{}\[\]`|\\]", " ", value).split())[:limit]


def sanitize_case(case: Case) -> Case:
    for name in ("case_id", "transaction_id", "entity_id", "counterparty_id", "snapshot_id"):
        v = getattr(case, name)
        if v is not None and not ID_RE.match(v):
            raise HTTPException(422, f"{name} contains characters that are not allowed")
    return case.model_copy(update={
        "normalized_categoricals": {clean_text(k, 64): clean_text(v) if isinstance(v, str) else v
                                    for k, v in case.normalized_categoricals.items()},
        "untrusted_free_text": {clean_text(k, 64): clean_text(v)
                                for k, v in case.untrusted_free_text.items()}})


def digest(case: Case) -> str:
    return hashlib.sha256(json.dumps(case.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


# --------------------------------------------------------------------------------------- service
class _NoLLM:
    def generate_structured(self, *a, **k):
        raise LLMError("no LLM available in this mode")


def offline_llm():
    """The repo's fake client if it exists under this name; otherwise every call fails safe (degraded)."""
    try:
        from src.agents.llm_client import FakeLLMClient  # type: ignore
        return FakeLLMClient()
    except Exception:
        log.warning("FakeLLMClient unavailable: non-replay cases will run through the fail-safe")
        return _NoLLM()


class Service:
    def __init__(self, settings: Settings):
        self.s = settings
        self.lock = threading.RLock()
        self.requests: Counter = Counter()
        self.cfg = ArbiterConfig.load()
        settings.state_dir.mkdir(parents=True, exist_ok=True)
        self.store = CaseStore(settings.state_dir / "cases.sqlite")
        self.meta = sqlite3.connect(str(settings.state_dir / "api_meta.sqlite"), check_same_thread=False)
        with self.meta:
            self.meta.execute("CREATE TABLE IF NOT EXISTS cases(case_id TEXT PRIMARY KEY, hash TEXT, doc TEXT)")
            self.meta.execute("CREATE TABLE IF NOT EXISTS idem(key TEXT PRIMARY KEY, hash TEXT, response TEXT)")
        self.fixtures = self._load_fixtures()
        self.checkpointer = sqlite_checkpointer(settings.state_dir / "langgraph_checkpoints.sqlite")
        logger = TraceLogger(settings.trace_path, enabled=True)
        live = settings.llm_mode == "live"
        llm = OpenAICompatibleClient(max_parse_retries=0) if live else offline_llm()
        self.deps = ArbiterDeps(llm=llm, logger=logger, config=self.cfg, memory_fn=self.similar_cases)
        self.graph = build_supervisor_app(self.checkpointer, deps=self.deps)
        self.replay = self._build_replay() if settings.llm_mode == "cached" else None
        self._neo4j: tuple[float, str] = (0.0, "offline")

    def close(self) -> None:
        self.store.close()
        self.meta.close()
        self.checkpointer.conn.close()

    # ---------------------------------------------------------------- replay graph
    def _load_fixtures(self) -> dict[str, dict]:
        path = self.s.demo_dir / "demo_cases.jsonl"
        if self.s.llm_mode != "cached" or not path.exists():
            return {}
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        out = {r["case"]["case_id"]: r for r in rows}
        cache = self.s.demo_dir / "llm_cache.json"
        if cache.exists():
            for cid, entry in json.loads(cache.read_text(encoding="utf-8")).get("entries", {}).items():
                if cid in out and entry.get("plan"):
                    out[cid]["replay"]["plan"] = entry["plan"]
        return out

    def _build_replay(self):
        nodes = make_nodes(self.deps)          # real router / failsafe / interrupt / resume / finalize

        def fx(state) -> dict:
            return self.fixtures[state["case"].case_id]["replay"]

        def node_plan(state):
            f = fx(state)
            return {"plan": Plan.model_validate(f["plan"]), "prescreen": f["prescreen"],
                    "first_try_plan_valid": True}

        def evidence(key: str, field: str, model):
            def node(state):
                raw = fx(state).get(key)
                update: dict[str, Any] = {"step_idx": state["step_idx"] + 1,
                                          field: model.model_validate(raw) if raw else None}
                if raw is None:
                    tool = {"behavior": "behavior_analyst", "graph": "graph_detector", "risk": "risk_evaluator"}[key]
                    update |= {"degraded": True, "degraded_reason": f"tool_error:{tool}"}
                return update
            return node

        def node_memory(state):
            return {"step_idx": state["step_idx"] + 1, "similar_cases": self.similar_cases(state["case"],
                    self.cfg.memory_top_k, state.get("graph"))}

        def node_decide(state):
            case, f = state["case"], fx(state)
            b, g, r = state.get("behavior"), state.get("graph"), state.get("risk")
            if r is None:
                return {"degraded": True, "degraded_reason": "no_risk_assessment"}
            proposed = f.get("proposed_action") or r.cost_optimal_action
            action = r.cost_optimal_action
            override = proposed != action
            text, cited = template_justification(action, b, g, r, False)
            decision = Decision(
                action=action, justification=text, cited_evidence_fields=cited, override_flag=override,
                override_reason=(f"SIMULATED proposal {proposed} (scripted, not an LLM output) is outside the "
                                 f"guard band; kept {action}.") if override else None,
                prompt_version=PROMPT_VERSION, plan_id=state["plan"].plan_id, trace_id=state["trace_id"])
            faith = score_faithfulness(decision, b, g, r, dataset=case.dataset, cfg=None)
            self.deps.logger.log(_event(state, "node_decide", "validation", f"replay;action={action}"))
            return {"decision": decision, "faithfulness": faith}

        nodes.update(node_plan=node_plan, node_decide=node_decide, node_memory=node_memory,
                     node_behavior=evidence("behavior", "behavior", BehaviorEvidence),
                     node_graph=evidence("graph", "graph", GraphEvidence),
                     node_risk=evidence("risk", "risk", RiskAssessment))
        g = StateGraph(ArbiterState)
        for name, fn in nodes.items():
            g.add_node(name, fn)
        g.add_edge(START, "node_plan")
        g.add_edge("node_plan", "arbiter_router")
        g.add_conditional_edges("arbiter_router", lambda s: s["next_node"],
                                list(NODE_FOR_TOOL.values()) + ["node_failsafe"])
        for name in ("node_behavior", "node_graph", "node_risk", "node_memory"):
            g.add_edge(name, "arbiter_router")
        wire_ending(g)
        return g.compile(checkpointer=self.checkpointer)

    # ---------------------------------------------------------------- memory
    def similar_cases(self, case: Case, k: int, graph: Optional[GraphEvidence] = None) -> SimilarCasesCard:
        """Exact-match retrieval over CaseStore's leakage-safe as-of query."""
        items = []
        rows = self.store.get_labeled_rows_as_of(case.dataset, case.event_time)
        notes = self.store.get_notes_as_of([r["case_id"] for r in rows], case.event_time)
        for row in rows:
            keys = {"entity_id": case.entity_id, "counterparty_id": case.counterparty_id,
                    "component_id": graph.component_id if graph else None}
            matched = [n for n, v in keys.items() if v and row[n] == v]
            if not matched or row["case_id"] == case.case_id:
                continue
            age = case.event_time - row["event_time"]
            note = notes.get(row["case_id"])
            items.append(SimilarCaseItem(
                case_id=row["case_id"], similarity=min(1.0, 0.5 + 0.2 * len(matched)),
                label="fraud" if row["analyst_label"] == 1 else "legit", action=row["action"],
                time_bucket=f"{age // (86400 if case.dataset == 'ieee' else 24)}d ago",
                matched_fields=matched, quoted_analyst_note=note[:220] if note else None))
        items.sort(key=lambda i: -i.similarity)
        return SimilarCasesCard(as_of_time=case.event_time, retriever="graph_neighborhood", items=items[:k])

    # ---------------------------------------------------------------- persistence
    def doc(self, case_id: str) -> Optional[dict]:
        row = self.meta.execute("SELECT doc FROM cases WHERE case_id=?", (case_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def docs(self) -> list[dict]:
        return [json.loads(r[0]) for r in self.meta.execute("SELECT doc FROM cases")]

    def _persist(self, case: Case, state: dict, path: list[str]) -> dict:
        fixture = self.fixtures.get(case.case_id) if self.replay else None
        risk, decision = state.get("risk"), state["decision"]
        record = CaseRecord(
            case_id=case.case_id, dataset=case.dataset, transaction_id=case.transaction_id,
            entity_id=case.entity_id, event_time=case.event_time, decision_time=case.event_time,
            behavior_evidence=state.get("behavior"), graph_evidence=state.get("graph"), risk_assessment=risk,
            plan=state.get("plan"), decision=decision,
            model_version=risk.model_version if risk else model_version(),
            prompt_version=decision.prompt_version)
        self.store.upsert_case(record, counterparty_id=case.counterparty_id, amount=case.amount)

        upper = None
        if risk:
            low = min(risk.expected_cost_by_action.values())
            upper = round(low + max(GUARD_REL * low, GUARD_ABS[case.dataset]), 4)
        if decision.override_flag:
            reason = decision.override_reason or "action replaced by the cost-optimal rule"
        else:
            reason = "fail-safe policy chose the action" if state.get("degraded") else "inside guard band"
        similar = state.get("similar_cases")
        sim_replay = fixture["replay"] if fixture else {}
        doc = record.model_dump(mode="json") | {
            "case": case.model_dump(mode="json"), "tag": case_tag(case, fixture, self.deps.use_balances),
            "first_try_plan_valid": state.get("first_try_plan_valid", False), "routing_path": path,
            "llm_calls": state.get("llm_calls", 0), "total_tokens": state.get("total_tokens", 0),
            "backtrack_count": state.get("backtrack_count", 0), "degraded": state.get("degraded", False),
            "degraded_reason": state.get("degraded_reason"), "faithfulness": state.get("faithfulness"),
            "analyst_note": state.get("analyst_note"),
            "similar_cases": similar.model_dump(mode="json") if similar else None,
            "proposed_action": sim_replay.get("proposed_action"),
            "guard_band": {"inside": not decision.override_flag, "reason": reason, "upper_bound": upper},
            "tool_errors": sim_replay.get("tool_errors", [])}
        with self.meta:
            self.meta.execute("INSERT OR REPLACE INTO cases VALUES (?,?,?)",
                              (case.case_id, digest(case), json.dumps(doc)))
        return doc

    def _run(self, graph, payload, case_id: str, path: list[str]) -> dict:
        cfg = thread_config(case_id)
        for chunk in graph.stream(payload, cfg, stream_mode="updates"):
            for node in chunk:
                node = "node_human_interrupt" if node == "__interrupt__" else node
                if not path or path[-1] != node:
                    path.append(node)
        return graph.get_state(cfg).values

    # ---------------------------------------------------------------- operations
    def decide(self, case: Case, idem_key: Optional[str] = None) -> api.DecideResponse:
        case = sanitize_case(case)
        h = digest(case)
        with self.lock:
            if idem_key:
                row = self.meta.execute("SELECT hash, response FROM idem WHERE key=?", (idem_key,)).fetchone()
                if row:
                    if row[0] != h:
                        raise HTTPException(409, "Idempotency-Key was already used with a different body")
                    return api.DecideResponse.model_validate_json(row[1])
            seen = self.meta.execute("SELECT hash, doc FROM cases WHERE case_id=?", (case.case_id,)).fetchone()
            if seen:
                if seen[0] != h:
                    raise HTTPException(409, "case_id already exists with a different body")
                doc = json.loads(seen[1])
            else:
                fixture = self.fixtures.get(case.case_id)
                use_replay = (self.replay is not None and fixture is not None
                              and digest(sanitize_case(Case.model_validate(fixture["case"]))) == h)
                graph = self.replay if use_replay else self.graph
                if pending_interrupt(graph, case.case_id) is not None:
                    # crashed after checkpointing but before persisting: rebuild from the checkpoint
                    state, path = graph.get_state(thread_config(case.case_id)).values, []
                else:
                    state = initial_state(case)
                    if use_replay:
                        state["trace_id"] = uuid.uuid5(uuid.NAMESPACE_URL, case.case_id).hex
                    path = []
                    state = self._run(graph, state, case.case_id, path)
                doc = self._persist(case, state, path)
            pending = doc["decision"]["status"] == "pending_human"
            response = api.DecideResponse(**doc["decision"], review_id=case.case_id if pending else None)
            if idem_key:
                with self.meta:
                    self.meta.execute("INSERT INTO idem VALUES (?,?,?)", (idem_key, h, response.model_dump_json()))
            return response

    def resume(self, case_id: str, body: api.ResumeRequest, analyst_id: str) -> Decision:
        with self.lock:
            doc = self.doc(case_id)
            if doc is None:
                raise HTTPException(404, "unknown case_id")
            if pending_interrupt(self.graph, case_id) is None:
                raise HTTPException(409, "case has no pending human review")
            path = doc["routing_path"]
            state = self._run(self.graph, Command(resume=body.model_dump()), case_id, path)
            final: Decision = state["decision"]
            self._persist(Case.model_validate(doc["case"]), state, path)
            # Only unambiguous outcomes become labels: confirmed => fraud, overturned to APPROVE => legit.
            label = 1 if body.outcome == "approved" else (
                0 if body.outcome == "rejected" and final.action == "APPROVE" else None)
            if label is not None:
                when = doc["decision_time"] + LABEL_DELAY[doc["dataset"]]
                source = "analyst" if "analyst" in LABEL_SOURCES else sorted(LABEL_SOURCES)[0]
                self.store.record_label(case_id, label, when, source, analyst_id,
                                        raw_note=body.analyst_note, authenticated=True)
            return final

    def queue(self) -> list[api.QueueItem]:
        items = []
        for d in self.docs():
            if d["decision"]["status"] != "pending_human":
                continue
            risk, behavior = d["risk_assessment"], d["behavior_evidence"]
            p = risk["p_fraud"] if risk else (behavior["behavior_prob"] if behavior else 1.0)
            items.append(api.QueueItem(
                case_id=d["case_id"], proposed_action=d["decision"]["action"],
                justification=d["decision"]["justification"], risk=risk,
                degraded_reason=d["degraded_reason"], expected_exposure=round(p * d["case"]["amount"], 2)))
        return sorted(items, key=lambda i: (-i.expected_exposure, i.case_id))

    # ---------------------------------------------------------------- graph store
    def neo4j_status(self) -> str:
        checked, status = self._neo4j
        if time.monotonic() - checked < 10:
            return status
        try:
            with neo4j_driver() as driver:
                driver.verify_connectivity()
                try:
                    with driver.session() as session:
                        session.run("RETURN 1").consume()
                    status = "connected"
                except Exception:
                    status = "degraded"
        except Exception:
            status = "offline"
        self._neo4j = (time.monotonic(), status)
        return status


def _event(state, node: str, event_type: str, payload: str):
    from src.contracts.trace import TraceEvent
    return TraceEvent(trace_id=state["trace_id"], case_id=state["case"].case_id, node=node,
                      event_type=event_type, agent="arbiter_decide", tool=None, payload_ref=payload,
                      tokens_in=0, tokens_out=0, latency_ms=0.0)


def case_tag(case: Case, fixture: Optional[dict], use_balances: bool) -> str:
    if fixture:
        return fixture["tag"]
    if case.dataset == "ieee":
        return "ieee"
    return "paysim_with_balances" if use_balances else "paysim_without_balances"


def neo4j_driver():
    from neo4j import GraphDatabase
    return GraphDatabase.driver(
        os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ.get("NEO4J_PASSWORD", "")),
        connection_timeout=1.0)


def model_version() -> str:
    try:
        m = re.search(r"model_version=([\w.\-]+)", (ROOT / "reports" / "INDEX.md").read_text(encoding="utf-8"))
    except OSError:
        m = None
    return m.group(1) if m else "v1"


# ---------------------------------------------------------------------------------- graph view
def live_neighborhood(case: dict, hops: int, limit: int) -> Optional[dict]:
    """ASSUMPTION: nodes carry `id`, known fraud is `is_fraud` + `label_time`, edges carry `first_seen`
    or `step`. Edges and labels without a timestamp <= the case time are excluded (no leakage)."""
    query = (f"MATCH p=(f {{id:$id}})-[*1..{int(hops)}]-(n) "
             "WHERE all(r IN relationships(p) WHERE coalesce(r.first_seen, r.step) <= $t) "
             "WITH n, p ORDER BY length(p) WITH n, head(collect(p)) AS p LIMIT $lim "
             "RETURN n.id AS id, head(labels(n)) AS type, length(p) AS hop, "
             "coalesce(n.is_fraud AND n.label_time <= $t, false) AS fraud, "
             "[r IN relationships(p) | {source:startNode(r).id, target:endNode(r).id, type:type(r), "
             "first_seen:r.first_seen, step:r.step, amount:r.amount}] AS rels")
    with neo4j_driver() as driver, driver.session() as session:
        rows = list(session.run(query, id=case["entity_id"], t=case["event_time"], lim=limit + 1))
    if not rows:
        return None
    kept = rows[:limit]
    nodes = [{"id": case["entity_id"], "type": "Entity", "label": case["entity_id"], "hop": 0,
              "is_known_fraud": False, "is_focus": True}]
    nodes += [{"id": r["id"], "type": r["type"], "label": str(r["id"]), "hop": r["hop"],
               "is_known_fraud": r["fraud"], "is_focus": False} for r in kept]
    edges = {(e["source"], e["target"], e["type"]): e for r in kept for e in r["rels"]}
    return {"nodes": nodes, "edges": list(edges.values()), "truncated": len(rows) > limit,
            "returned": len(kept), "limit": limit, "illustrative": False}


def illustrative_neighborhood(case: dict, view: dict, hops: int, limit: int) -> dict:
    nodes = [{"id": case["entity_id"], "type": "Entity", "label": case["entity_id"], "hop": 0,
              "is_known_fraud": False, "is_focus": True}]
    nodes += [dict(n, is_focus=False) for n in view["nodes"] if n["hop"] <= hops]
    total = len(nodes) - 1
    nodes = nodes[:limit + 1]
    ids = {n["id"] for n in nodes}
    edges = [e for e in view["edges"] if e["source"] in ids and e["target"] in ids]
    return {"nodes": nodes, "edges": edges, "truncated": total > limit, "returned": len(nodes) - 1,
            "limit": limit, "illustrative": True}


# ------------------------------------------------------------------------------------- metrics
def _read_json(path: Optional[Path], name: str) -> Any:
    if path is None or not path.exists():
        return {"status": "skipped", "reason": f"{name} not found on disk"}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "error", "reason": f"{name} is not readable JSON"}


def metrics_summary(root: Path = ROOT) -> dict:
    out = {n: _read_json(root / "reports" / "metrics" / f"{n}.json", n) for n in (
        "m10_model_level", "m10_system_level", "m10_injection_suite", "m10_segments",
        "m10_llm_live_groq_ieee", "m8_drift_preview")}
    for i in range(1, 9):
        found = sorted((root / "reports" / "ablations").glob(f"a{i}_*.json"))
        out[f"a{i}"] = _read_json(found[0] if found else None, f"a{i}")
    out["synthetic_drift_manifest"] = _read_json(root / "data" / "synthetic_drift" / "manifest.json", "manifest")
    index = root / "reports" / "INDEX.md"
    if index.exists():
        rows = []
        for line in index.read_text(encoding="utf-8").splitlines():
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if len(cells) == 6 and re.match(r"^(TAB|FIG)-\d+$", cells[0]):
                rows.append(dict(zip(("id", "type", "file", "generated_by", "report_section", "status"), cells)))
        out["index_status"] = rows
    else:
        out["index_status"] = {"status": "skipped", "reason": "reports/INDEX.md not found"}
    return out


# ------------------------------------------------------------------------------------------ app
def _error(status: int, kind: str, message: str, details: Any = None) -> JSONResponse:
    body = {"error": {"type": kind, "message": message}}
    if details:
        body["error"]["details"] = details
    return JSONResponse(body, status_code=status)


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = Service(settings)
        try:
            yield
        finally:
            app.state.service.close()

    app = FastAPI(title="fraud-agents API", version="1.0.0", lifespan=lifespan)

    def svc(request: Request) -> Service:
        return request.app.state.service

    @app.middleware("http")          # registered before CORS, so error responses keep CORS headers
    async def guard(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error on %s", request.url.path)
            return _error(500, "internal_error", "The request could not be processed.")
        route = request.scope.get("route")
        request.app.state.service.requests[f"{request.method} {getattr(route, 'path', 'unmatched')}"] += 1
        return response

    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "Idempotency-Key", "X-Analyst-API-Key"])

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return _error(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"loc": list(e["loc"]), "message": e["msg"]} for e in exc.errors()]   # no input echo
        return _error(422, "validation_error", "Request validation failed.", details)

    @app.get("/health", response_model=api.Health)
    def health(s: Service = Depends(svc)):
        neo = s.neo4j_status()
        live = s.s.llm_mode == "live"
        try:
            pending, status = len(s.queue()), "ok" if neo == "connected" else "degraded"
        except sqlite3.Error:
            pending, status = 0, "down"
        base = os.environ.get("OPENAI_BASE_URL", "")
        return api.Health(status=status, neo4j=neo, neo4j_connected=neo == "connected", llm_mode=s.s.llm_mode,
                          provider=("groq" if "groq" in base else "openai_compatible") if live else None,
                          model=os.environ.get("OPENAI_MODEL") if live else None,
                          model_version=model_version(), pending_reviews=pending)

    @app.get("/config", response_model=api.Config)
    def config():
        c = ArbiterConfig()
        return api.Config(max_llm_calls=c.max_llm_calls, max_tokens=c.max_tokens,
                          max_backtracks=c.max_backtracks, max_plan_steps=c.max_plan_steps)

    @app.post("/decide", response_model=api.DecideResponse)
    def decide(case: Case, idempotency_key: Optional[str] = Header(default=None, max_length=200),
               s: Service = Depends(svc)):
        return s.decide(case, idempotency_key)

    @app.get("/cases", response_model=api.CasePage)
    def cases(tag: Optional[str] = None, action: Optional[str] = None, status: Optional[str] = None,
              overridden: Optional[bool] = None, human_required: Optional[bool] = None, q: Optional[str] = None,
              cursor: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), s: Service = Depends(svc)):
        items = []
        for d in s.docs():
            dec = d["decision"]
            row = api.CaseSummary(case_id=d["case_id"], dataset=d["dataset"], tag=d["tag"],
                                  amount=d["case"]["amount"], event_time=d["event_time"], action=dec["action"],
                                  status=dec["status"], override_flag=dec["override_flag"],
                                  human_required=dec["human_required"])
            wanted = ((tag, row.tag), (action, row.action), (status, row.status),
                      (overridden, row.override_flag), (human_required, row.human_required))
            text = f"{d['case_id']} {d['transaction_id']} {d['entity_id']}".lower()
            if all(w is None or w == v for w, v in wanted) and (not q or q.lower() in text):
                items.append(row)
        items.sort(key=lambda r: (-r.event_time, r.case_id))
        end = cursor + limit
        return api.CasePage(items=items[cursor:end], next_cursor=str(end) if end < len(items) else None,
                            total=len(items))

    def need(s: Service, case_id: str) -> dict:
        doc = s.doc(case_id)
        if doc is None:
            raise HTTPException(404, "unknown case_id")
        return doc

    @app.get("/cases/{case_id}", response_model=api.CaseDetail)
    @app.get("/case/{case_id}", response_model=api.CaseDetail, include_in_schema=False)
    def case_detail(case_id: str, s: Service = Depends(svc)):
        doc = need(s, case_id)
        stored = s.store.conn.execute("SELECT record_json FROM cases WHERE case_id=?", (case_id,)).fetchone()
        if stored:                                   # labels live in CaseStore
            rec = json.loads(stored[0])
            doc.update(analyst_label=rec["analyst_label"], label_time=rec["label_time"])
        return doc

    @app.get("/cases/{case_id}/graph-neighborhood", response_model=api.Neighborhood)
    def neighborhood(case_id: str, hops: int = 2, limit: int = 50, s: Service = Depends(svc)):
        hops, limit = min(max(hops, 1), 3), min(max(limit, 1), 200)
        doc = need(s, case_id)
        if s.neo4j_status() == "connected":
            try:
                live = live_neighborhood(doc["case"], hops, limit)
                if live:
                    return live
            except Exception:
                log.warning("neo4j neighborhood query failed", exc_info=True)
        view = (s.fixtures.get(case_id) or {}).get("replay", {}).get("neighborhood")
        if view:
            return illustrative_neighborhood(doc["case"], view, hops, limit)
        raise HTTPException(503, "Live neighborhood unavailable (Neo4j offline or no data for this entity)")

    @app.get("/queue", response_model=api.Queue)
    def queue(s: Service = Depends(svc)):
        items = s.queue()
        return api.Queue(items=items, count=len(items))

    @app.post("/queue/{case_id}/resume", response_model=Decision)
    def resume(case_id: str, body: api.ResumeRequest, analyst: str = Depends(require_analyst),
               s: Service = Depends(svc)):
        return s.resume(case_id, body, analyst)

    @app.post("/review/{review_id}", response_model=Decision)
    def review(review_id: str, body: api.ResumeRequest, analyst: str = Depends(require_analyst),
               s: Service = Depends(svc)):
        return s.resume(review_id, body, analyst)

    @app.get("/traces")
    def traces(case_id: Optional[str] = None, trace_id: Optional[str] = None,
               s: Service = Depends(svc)) -> list[dict]:
        events = []
        if s.s.trace_path.exists():
            for line in s.s.trace_path.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if (not case_id or e.get("case_id") == case_id) and (not trace_id or e.get("trace_id") == trace_id):
                    events.append(e)
        return sorted(events, key=lambda e: str(e.get("timestamp") or e.get("ts") or ""))  # stable: file order

    @app.get("/metrics-summary")
    def summary(s: Service = Depends(svc)):
        return metrics_summary() | {"request_counts": dict(s.requests)}

    return app


app = create_app()
