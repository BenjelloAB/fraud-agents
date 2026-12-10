.RECIPEPREFIX := >
PY ?= python
.DEFAULT_GOAL := help
.PHONY: help setup setup-all interim verify data up down logs neo4j-check test lock baseline features graph train agents eval demo

help: ## list targets
> @grep -E '^[a-z0-9-]+:.*##' Makefile | sed 's/:.*##/  -/'

setup: ## install core + ml + graph + dev dependencies
> $(PY) -m pip install -q ".[ml,graph,dev]"
setup-all: ## also install agents + api + data extras
> $(PY) -m pip install -q ".[data,ml,graph,agents,api,dev]"

interim: ## raw CSV -> typed Parquet in data/interim (needs the raw data)
> $(PY) scripts/make_interim.py
verify: ## verify raw + interim data -> reports/metrics/m0_data_verification.json
> $(PY) scripts/verify_data.py
data: interim verify ## reproduce interim Parquet from raw, then verify

up: ## start Neo4j + GDS (LOCAL machine only, needs Docker)
> docker compose up -d neo4j
down: ## stop containers (keeps volumes)
> docker compose down
logs: ## follow Neo4j logs
> docker compose logs -f neo4j
neo4j-check: ## prove Neo4j + GDS work and merge the result into the M0 JSON
> $(PY) scripts/check_neo4j.py

test: ## run the test suite
> $(PY) -m pytest -q
lock: ## freeze the CURRENT environment into requirements.lock (run in a clean venv)
> $(PY) -m pip freeze --exclude-editable > requirements.lock

baseline features graph train agents eval demo:
> @echo "[$@] not implemented yet (later module)"
