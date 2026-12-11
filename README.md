# Project 35: multi-signal fraud detection (agentic)

Multi-agent fraud detection (behavioral, graph, risk, arbiter) on IEEE-CIS and PaySim,
with Neo4j + GDS, LangGraph and human-in-the-loop. See `docs/` for the Master Guide, decisions and registers.

## Where things run
- **Google Colab**: data work, EDA, training (data lives on Google Drive, symlinked into `data/`).
- **Local machine**: Docker (Neo4j + GDS), IDE. Windows users: use WSL2.
- GitHub is the single source of truth: `git pull` before you start, `git push` before you switch.

## Quick start (fresh clone, no data needed)
1. `python -m venv .venv` then activate it (`source .venv/bin/activate` or `.venv\Scripts\Activate.ps1`)
2. `cp .env.example .env` and set `NEO4J_PASSWORD` (at least 8 characters)
3. `make setup`
4. `make test`
5. `make up`, wait until `docker compose ps` says healthy, then `make neo4j-check`

## Data
1. Place IEEE-CIS CSVs in `data/raw/ieee_cis/` and PaySim CSV in `data/raw/paysim/`
2. `sha256sum data/raw/*/* > data/raw/checksums.txt`
3. `make data` converts to typed Parquet in `data/interim/` and verifies counts (`reports/metrics/m0_data_verification.json`).
