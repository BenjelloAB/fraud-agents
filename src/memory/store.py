"""CaseStore: SQLite case memory with three clocks per case (event_time, decision_time, label_time).

Anti-leakage contract: a case is visible at as_of_time T only if
        decision_time < T  AND  label_time IS NOT NULL  AND  label_time <= T.
`cases` keeps the label with the LATEST label_time (a later relabel hides the case from earlier
as-of queries rather than leaking the newer label); `label_history` is append-only (DB triggers).
Labels/notes are written only through `record_label(authenticated=True)`.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Iterable, Optional

from src.contracts.schemas import CaseRecord
from src.memory.notes_guard import sanitize_analyst_note
from src.memory.schema import DDL, LABEL_SOURCES, vector_from_evidence

_UPSERT = """INSERT INTO cases (case_id, dataset, transaction_id, entity_id, counterparty_id, component_id,
    event_time, decision_time, label_time, analyst_label, human_outcome, action, model_version,
    prompt_version, feature_vector_json, record_json)
 VALUES (:case_id,:dataset,:transaction_id,:entity_id,:counterparty_id,:component_id,:event_time,
    :decision_time,:label_time,:analyst_label,:human_outcome,:action,:model_version,:prompt_version,
    :feature_vector_json,:record_json)
 ON CONFLICT(case_id) DO UPDATE SET
    dataset=excluded.dataset, transaction_id=excluded.transaction_id, entity_id=excluded.entity_id,
    counterparty_id=COALESCE(excluded.counterparty_id, cases.counterparty_id),
    component_id=COALESCE(excluded.component_id, cases.component_id),
    event_time=excluded.event_time, decision_time=excluded.decision_time,
    label_time=COALESCE(excluded.label_time, cases.label_time),
    analyst_label=COALESCE(excluded.analyst_label, cases.analyst_label),
    human_outcome=COALESCE(excluded.human_outcome, cases.human_outcome),
    action=COALESCE(excluded.action, cases.action), model_version=excluded.model_version,
    prompt_version=excluded.prompt_version,
    feature_vector_json=COALESCE(excluded.feature_vector_json, cases.feature_vector_json),
    record_json=excluded.record_json"""


class CaseStore:
    def __init__(self, path: str | Path | None = None, allowed_analysts: Optional[Iterable[str]] = None):
        """path=None -> <repo>/data/memory/cases.sqlite ; ':memory:' for tests.
        allowed_analysts: optional allow-list on top of the authenticated flag."""
        if path is None:
            from src.config import ROOT
            path = ROOT / "data" / "memory" / "cases.sqlite"
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        with self._lock, self.conn:
            for stmt in DDL:
                self.conn.execute(stmt)
        self.allowed_analysts = set(allowed_analysts) if allowed_analysts is not None else None

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------------ writes
    @staticmethod
    def _row(record: CaseRecord, counterparty_id=None, action=None, amount=None, feature_vector=None) -> dict:
        d = record.decision
        act = action or (d.action if d else None) or (
            record.risk_assessment.cost_optimal_action if record.risk_assessment else None)
        vec = feature_vector if feature_vector is not None else vector_from_evidence(
            record.behavior_evidence, record.graph_evidence, amount)
        return {"case_id": record.case_id, "dataset": record.dataset, "transaction_id": record.transaction_id,
                "entity_id": record.entity_id, "counterparty_id": counterparty_id,
                "component_id": record.graph_evidence.component_id if record.graph_evidence else None,
                "event_time": int(record.event_time), "decision_time": int(record.decision_time),
                "label_time": record.label_time, "analyst_label": record.analyst_label,
                "human_outcome": d.human_outcome if d else None, "action": act,
                "model_version": record.model_version, "prompt_version": record.prompt_version,
                "feature_vector_json": json.dumps(vec), "record_json": record.model_dump_json()}

    def upsert_case(self, record: CaseRecord, *, counterparty_id: Optional[str] = None,
                    action: Optional[str] = None, amount: Optional[float] = None,
                    feature_vector: Optional[dict] = None) -> None:
        """Idempotent on case_id. Extra kwargs carry what CaseRecord does not (counterparty, amount,
        explicit action, precomputed vector). Re-upserting never erases an existing label."""
        with self._lock, self.conn:
            self.conn.execute(_UPSERT, self._row(record, counterparty_id, action, amount, feature_vector))

    def upsert_many(self, items: Iterable[tuple[CaseRecord, dict]]) -> int:
        """Bulk version: items = (record, kwargs-of-upsert_case) pairs."""
        rows = [self._row(r, **kw) for r, kw in items]
        with self._lock, self.conn:
            self.conn.executemany(_UPSERT, rows)
        return len(rows)

    def record_label(self, case_id: str, label: int, label_time: int, source: str, analyst_id: str,
                     raw_note: Optional[str] = None, authenticated: bool = False) -> None:
        if not authenticated:
            raise PermissionError("record_label requires an authenticated analyst call")
        if self.allowed_analysts is not None and analyst_id not in self.allowed_analysts:
            raise PermissionError(f"analyst_id {analyst_id!r} is not allowed to write labels")
        if label not in (0, 1) or isinstance(label, bool):
            raise ValueError("label must be 0 or 1")
        if source not in LABEL_SOURCES:
            raise ValueError(f"source must be one of {LABEL_SOURCES}")
        if not isinstance(label_time, int) or label_time < 0:
            raise ValueError("label_time must be a non-negative int")
        note = sanitize_analyst_note(raw_note)          # the raw note is never stored
        with self._lock, self.conn:
            cur = self.conn.execute("SELECT decision_time, label_time, record_json FROM cases WHERE case_id=?",
                                    (case_id,)).fetchone()
            if cur is None:
                raise KeyError(f"unknown case_id {case_id!r}")
            if label_time < cur["decision_time"]:
                raise ValueError("label_time cannot precede decision_time")
            self.conn.execute("INSERT INTO label_history (case_id, recorded_at_time, source, label, analyst_id,"
                              " sanitized_note) VALUES (?,?,?,?,?,?)",
                              (case_id, label_time, source, label, analyst_id, note))
            if cur["label_time"] is None or label_time >= cur["label_time"]:
                rec = CaseRecord.model_validate_json(cur["record_json"]).model_copy(
                    update={"analyst_label": label, "label_time": label_time})
                self.conn.execute("UPDATE cases SET analyst_label=?, label_time=?, record_json=? WHERE case_id=?",
                                  (label, label_time, rec.model_dump_json(), case_id))

    # ------------------------------------------------------------------ reads
    def get_labeled_rows_as_of(self, dataset: str, as_of_time: int) -> list[dict]:
        """STRICT anti-leakage query (see module docstring). Returns raw rows as dicts."""
        cur = self.conn.execute(
            "SELECT * FROM cases WHERE dataset = ? AND decision_time < ? AND label_time IS NOT NULL "
            "AND label_time <= ?", (dataset, int(as_of_time), int(as_of_time)))
        return [dict(r) for r in cur.fetchall()]

    def get_labeled_cases_as_of(self, dataset: str, as_of_time: int) -> list[CaseRecord]:
        return [CaseRecord.model_validate_json(r["record_json"])
                for r in self.get_labeled_rows_as_of(dataset, as_of_time)]

    def get_notes_as_of(self, case_ids: list[str], as_of_time: int) -> dict[str, str]:
        """Latest sanitised note per case recorded at or before as_of_time."""
        out: dict[str, str] = {}
        for cid in case_ids:
            r = self.conn.execute(
                "SELECT sanitized_note FROM label_history WHERE case_id=? AND recorded_at_time<=? "
                "AND sanitized_note IS NOT NULL ORDER BY recorded_at_time DESC, id DESC LIMIT 1",
                (cid, int(as_of_time))).fetchone()
            if r:
                out[cid] = r["sanitized_note"]
        return out

    def label_history(self, case_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM label_history WHERE case_id=? ORDER BY id", (case_id,))]
