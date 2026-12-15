# fraud-sandbox: isolated runtime for <execute_python> analytics (M9)
# Runtime isolation flags are applied by runner.py at `docker run` time:
#   --network none --read-only --tmpfs /tmp:size=64m --memory 512m --cpus 1.0
#   --pids-limit 64 --user 1000:1000 --rm   (no env vars, extract mounted :ro)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin sandbox
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY harness.py /app/harness.py
RUN chmod 0444 /app/harness.py
USER 1000:1000
WORKDIR /tmp
ENTRYPOINT []
CMD ["python", "/app/harness.py", "/data/extract.parquet"]
