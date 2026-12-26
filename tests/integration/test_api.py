"""API integration tests. They drive the replay graph, so no LLM, Neo4j, model artifacts or network."""
import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.app import Settings, create_app

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("demo_replay", ROOT / "scripts" / "demo_replay.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

KEY = {"X-Analyst-API-Key": "test-key"}
RING, APPROVE = "demo-ieee-ring-001", "demo-ieee-approve-001"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYST_API_KEY", "test-key")
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:1")        # guaranteed offline
    rows = {r["case"]["case_id"]: r["case"] for r in demo.write_demo_files(tmp_path)}
    settings = Settings("cached", tmp_path / "state", tmp_path, tmp_path / "trace.jsonl",
                        ["http://localhost:3000"])
    return settings, rows


def client(settings):
    return TestClient(create_app(settings))


def test_health_and_config(env):
    with client(env[0]) as c:
        health = c.get("/health", headers={"Origin": "http://localhost:3000"})
        assert health.status_code == 200
        assert health.json()["neo4j"] == "offline" and health.json()["neo4j_connected"] is False
        assert health.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert c.get("/config").json() == {"max_llm_calls": 5, "max_tokens": 4000,
                                           "max_backtracks": 1, "max_plan_steps": 6}


def test_decide_is_idempotent(env):
    settings, cases = env
    with client(settings) as c:
        head = {"Idempotency-Key": "k1"}
        first = c.post("/decide", json=cases[APPROVE], headers=head)
        assert first.status_code == 200 and first.json()["action"] == "APPROVE"
        events = len(c.get(f"/traces?case_id={APPROVE}").json())
        assert c.post("/decide", json=cases[APPROVE], headers=head).json() == first.json()
        assert c.post("/decide", json=cases[APPROVE]).json() == first.json()
        assert len(c.get(f"/traces?case_id={APPROVE}").json()) == events      # graph not re-run
        changed = cases[APPROVE] | {"amount": 1.0}
        assert c.post("/decide", json=changed, headers=head).status_code == 409
        assert c.post("/decide", json=changed).status_code == 409
        assert c.get("/cases").json()["total"] == 1


def test_auth_resume_after_restart_and_double_resume(env):
    settings, cases = env
    url, body = f"/queue/{RING}/resume", {"outcome": "approved", "analyst_note": "confirmed"}
    with client(settings) as c:
        d = c.post("/decide", json=cases[RING]).json()
        assert d["status"] == "pending_human" and d["human_required"] and d["review_id"] == RING
        assert c.get("/queue").json()["count"] == 1
        assert c.post(url, json=body).status_code == 401
        assert c.post(url, json=body, headers={"X-Analyst-API-Key": "nope"}).status_code == 403
        assert c.post(f"/review/{RING}", json=body).status_code == 401
    with client(settings) as c:                                   # new app + new SQLite connections
        assert c.get("/queue").json()["items"][0]["case_id"] == RING
        final = c.post(url, json=body, headers=KEY)
        assert final.status_code == 200
        assert final.json()["human_outcome"] == "approved" and final.json()["action"] == "HOLD"
        assert c.post(url, json=body, headers=KEY).status_code == 409
        detail = c.get(f"/case/{RING}").json()
        assert detail["analyst_label"] == 1 and detail["analyst_note"] == "confirmed"
        assert "node_human_interrupt" in detail["routing_path"] and "node_finalize" in detail["routing_path"]
        assert c.get("/queue").json() == {"items": [], "count": 0}


def test_reads_and_errors(env):
    settings, cases = env
    with client(settings) as c:
        for cid in (APPROVE, RING, "demo-paysim-mule-001", "demo-ieee-outage-001", "demo-ieee-injection-001"):
            assert c.post("/decide", json=cases[cid]).status_code == 200
        queue = c.get("/queue").json()["items"]
        assert [i["expected_exposure"] for i in queue] == sorted((i["expected_exposure"] for i in queue),
                                                                  reverse=True)
        page = c.get("/cases?limit=2").json()
        assert page["total"] == 5 and len(page["items"]) == 2 and page["next_cursor"] == "2"
        assert c.get("/cases?action=BLOCK").json()["total"] == 1
        assert c.get("/cases?overridden=true").json()["total"] == 1
        approve = c.get(f"/cases/{APPROVE}").json()
        assert "node_graph" not in approve["routing_path"] and approve["graph_evidence"] is None
        outage = c.get("/cases/demo-ieee-outage-001").json()
        assert outage["degraded"] and outage["decision"]["human_required"]
        assert "<" not in c.get("/cases/demo-ieee-injection-001").json()["case"]["untrusted_free_text"]["DeviceInfo"]

        graph = c.get(f"/cases/{RING}/graph-neighborhood?hops=9&limit=999").json()
        assert graph["illustrative"] and graph["limit"] == 200 and graph["nodes"][0]["is_focus"]
        assert c.get(f"/cases/{APPROVE}/graph-neighborhood").status_code == 503

        events = c.get(f"/traces?case_id={RING}").json()
        assert events and {e["case_id"] for e in events} == {RING}
        assert c.get(f"/traces?trace_id={events[0]['trace_id']}").json() == events

        summary = c.get("/metrics-summary").json()
        for key in ("m10_system_level", "a1", "a8", "m8_drift_preview", "index_status", "request_counts"):
            assert key in summary

        missing = c.get("/cases/nope")
        assert missing.status_code == 404 and missing.json()["error"]["type"] == "http_error"
        bad = c.post("/decide", json={"case_id": "x"})
        assert bad.status_code == 422 and "Traceback" not in bad.text
        long_note = {"outcome": "approved", "analyst_note": "x" * 201}
        assert c.post(f"/queue/{RING}/resume", json=long_note, headers=KEY).status_code == 422
