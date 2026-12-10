"""No-op by default; when enabled, appends one JSON line per event (decision D-16: own JSONL)."""
from __future__ import annotations
from pathlib import Path
from src.contracts.trace import TraceEvent


class TraceLogger:
    def __init__(self, path: str | Path | None = None, enabled: bool = False):
        self.path = Path(path) if path else None
        self.enabled = enabled

    def log(self, event: TraceEvent) -> None:
        if not self.enabled or self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(event.model_dump_json() + "\n")
