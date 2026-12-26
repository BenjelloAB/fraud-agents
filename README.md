# fraud-agents (Project 35) — multi-agent fraud review

A supervisor routes each transaction through specialist tools, a deterministic cost model proposes
`APPROVE` / `CHALLENGE` / `HOLD` / `BLOCK`, and `HOLD` / `BLOCK` pause for a human.

> **Read first.** PaySim is **synthetic**, and `paysim_with_balances` **leaks the label**: never present it as
> real performance. The full benchmark uses `llm_mode=fake` (n=700 per tag). The live Groq check is n=30,
> IEEE only, `Plan` schema only. The demo cases are **hand-written illustrations**, not results.

## Architecture

```
Next.js console (:3000)
        │ REST (CORS, X-Analyst-API-Key on writes)
        ▼
FastAPI (:8000) ──────────────► reports/*.json, INDEX.md  (/metrics-summary)
        │
        ▼
LangGraph supervisor:  node_plan → arbiter_router ⇄ {behavior, graph, risk, memory}
                                        │
                          node_decide / node_failsafe
                                        │ HOLD or BLOCK
                          node_flag_pending → node_human_interrupt → node_finalize
        │                        │                        │
   SQLite checkpoints       SQLite CaseStore        JSONL traces        Neo4j (optional)
```

## Quickstart without Docker

Python 3.11+, from the repo root. Docker and Neo4j are not needed.

```bash
python -m venv .venv
source .venv/bin/activate            # Git Bash on Windows: source .venv/Scripts/activate
pip install -r requirements.txt      # plus, if not listed there:
pip install fastapi uvicorn httpx pytest langgraph-checkpoint-sqlite

python scripts/demo_replay.py --mode cached        # 60 cases, no API call
export ANALYST_API_KEY=change-me                   # PowerShell: $env:ANALYST_API_KEY="change-me"
uvicorn src.api.app:app --port 8000                # docs at http://localhost:8000/docs
pytest -q tests/integration/test_api.py
```

Frontend: `cd frontend && npm install && npm run dev`, then open `http://localhost:3000`.

## Quickstart with Docker Compose

Run the demo script once so that `data/demo/` exists. If the repo has no compose file, save this as
`compose.api.yaml`, then run `docker compose -f compose.api.yaml up --build`.

```yaml
services:
  api:
    build: {context: ., dockerfile: docker/api/Dockerfile}
    ports: ["8000:8000"]
    environment:
      LLM_MODE: cached
      ANALYST_API_KEY: ${ANALYST_API_KEY:?set ANALYST_API_KEY}
      NEO4J_URI: bolt://neo4j:7687
      NEO4J_PASSWORD: ${NEO4J_PASSWORD:?set NEO4J_PASSWORD}
  neo4j:
    image: neo4j:5
    environment:
      NEO4J_AUTH: neo4j/${NEO4J_PASSWORD}
    ports: ["7474:7474", "7687:7687"]
```

The image starts with the demo queue already seeded. State is lost when the container is recreated; mount a
volume on `/app/data` to keep it.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `LLM_MODE` | `cached` | `cached` (replay demo cases), `fake`, or `live` |
| `ANALYST_API_KEY` | unset | required for resume; unset rejects every write |
| `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` | from `.env` | `https://api.groq.com/openai/v1`, `openai/gpt-oss-120b` |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | `bolt://localhost:7687`, `neo4j`, empty | optional |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | comma-separated |
| `API_STATE_DIR` | `data/demo/state` (cached), else `data/memory` | SQLite files |
| `TRACE_PATH` | `demo_replay.jsonl` (cached), else `api_traces.jsonl` in `reports/traces/` | trace file |
| `DEMO_DIR` | `data/demo` | demo cases and cache |

`demo_replay.py --mode live [--live-limit N]` records real `Plan` objects (at most 10, one call every 6.5 s).
Evidence, scores and justifications stay hand-written or templated. In `data/demo/llm_cache.json`,
`source` says whether a plan is `live` or `hand_written`.

## API

| Method and path | Purpose |
|---|---|
| `GET /health`, `GET /config` | status, LLM mode, guardrail limits |
| `POST /decide` | decide one `Case`; optional `Idempotency-Key`; a `case_id` cannot be reused with another body |
| `GET /cases`, `GET /cases/{id}` (`/case/{id}`) | list with filters and cursor; full detail |
| `GET /cases/{id}/graph-neighborhood?hops=&limit=` | neighborhood; `503` when unavailable |
| `GET /queue` | pending reviews, by `p_fraud × amount` |
| `POST /queue/{id}/resume` (`/review/{id}`) | analyst outcome; `401` / `403` / `409` |
| `GET /traces?case_id=&trace_id=` | trace events |
| `GET /metrics-summary` | report files; missing ones are `status: "skipped"` |

Errors are `{"error": {"type", "message", "details?"}}`, without stack traces.

## Next.js routes

| Route | Content |
|---|---|
| `/cases` | case review: plan, routing, evidence, costs, decision |
| `/graph` | entity neighborhood |
| `/queue` | human review |
| `/traces` | trace timeline |
| `/eval` | evaluation and ablations |
| `/drift` | drift and memory |

## Limitations

- One uvicorn worker (SQLite, in-process lock).
- Only write routes are authenticated. `POST /decide` and all reads are open: do not expose the API publicly,
  least of all with `LLM_MODE=live`, where anyone could spend your quota.
- `/cases` lists only cases decided through this API.
- Analyst labels: `approved` → fraud; `rejected` with `APPROVE` → legitimate; other outcomes record none.
  The label delay is assumed to be 1 h (IEEE) or 1 step (PaySim).
- Memory retrieval in the API is an exact match on entity, counterparty or component.
- The default `prescreen_fn` is a conservative placeholder; inject a train-split one for real use.
- `guard_band.upper_bound` and the live Neo4j query rest on assumptions about the decision rule and graph
  schema (see comments in `src/api/app.py`). Verify both before relying on them.
