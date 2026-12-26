# Build from the repo root:  docker build -f docker/api/Dockerfile -t fraud-agents-api .
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# requirements.tx[t] copies the repo's file when there is one
COPY requirements.tx[t] ./
RUN if [ -f requirements.txt ]; then pip install -r requirements.txt; fi \
 && pip install "fastapi>=0.110" "uvicorn>=0.29" "pydantic>=2" "langgraph>=0.2" \
      "langgraph-checkpoint-sqlite>=1.0" "pyyaml>=6" "neo4j>=5"

COPY src ./src
COPY scripts ./scripts
COPY configs ./configs
COPY reports ./reports
COPY data/demo/demo_cases.jsonl data/demo/llm_cache.json ./data/demo/

# seed the demo queue at build time (cached mode: no API call), then drop root
RUN python scripts/demo_replay.py --mode cached \
 && useradd --create-home --uid 10001 app && chown -R app:app data reports
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4)"
CMD ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
