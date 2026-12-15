"""txn-store MCP server: read-only, time-filtered transaction history.

Tool (LLM decides): get_entity_history -> only rows with time < as_of_time, numeric
fields only (no free text ever leaves this server). Resources: case://{case_id}
(read-only SQLite, host decides). Prompts: /explain_case.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Callable

import pandas as pd

from . import MCPServerBase

ROOT = Path(__file__).resolve().parents[3]
PAYSIM_PATH = ROOT / "data" / "interim" / "paysim" / "paysim.parquet"
IEEE_PATH = ROOT / "data" / "interim" / "ieee_cis_merged.parquet"
IEEE_MAP = ROOT / "data" / "processed" / "ieee_cis" / "entity_map.parquet"
CASES_DB = ROOT / "data" / "memory" / "cases.sqlite"
MAX_LIMIT = 200


def _default_loader(dataset: str) -> pd.DataFrame:
    """Returns columns: entity_id, event_time, amount (numeric only)."""
    if dataset == "paysim":
        d = pd.read_parquet(PAYSIM_PATH, columns=["nameOrig", "step", "amount"])
        return d.rename(columns={"nameOrig": "entity_id", "step": "event_time"}).astype({"entity_id": str})
    d = pd.read_parquet(IEEE_PATH, columns=["TransactionID", "TransactionDT", "TransactionAmt"])
    m = pd.read_parquet(IEEE_MAP, columns=["TransactionID", "entity_id"])
    d = d.merge(m, on="TransactionID").rename(columns={"TransactionDT": "event_time", "TransactionAmt": "amount"})
    return d[["entity_id", "event_time", "amount"]]


class TxnServer(MCPServerBase):
    name = "txn-store-server"

    def __init__(self, loader: Callable[[str], pd.DataFrame] | None = None, cases_db: Path | None = None) -> None:
        super().__init__()
        self._loader, self._cache = loader or _default_loader, {}
        self._db = cases_db or CASES_DB
        self.add_tool(
            "get_entity_history",
            "Return aggregate and recent transaction history (event_time, amount) of one entity/account "
            "using ONLY transactions strictly before as_of_time. Read-only, numeric fields only, limit<=200.",
            {"type": "object",
             "properties": {"dataset": {"type": "string", "enum": ["ieee", "paysim"]},
                            "entity_id": {"type": "string"}, "as_of_time": {"type": "integer"},
                            "limit": {"type": "integer"}},
             "required": ["dataset", "entity_id", "as_of_time"]}, self._history)
        self.add_resource_template("case://", self._case)
        self.add_prompt("explain_case", "Explain a case from its evidence cards", ["case_id"],
                        "Explain case {case_id} using only its typed evidence cards. Cite field names.")

    def _history(self, dataset: str, entity_id: str, as_of_time: int, limit: int = 50) -> dict:
        if not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be within 1..{MAX_LIMIT}")
        if dataset not in self._cache:
            self._cache[dataset] = self._loader(dataset)
        d = self._cache[dataset]
        h = d[(d["entity_id"].astype(str) == entity_id) & (d["event_time"] < as_of_time)].sort_values("event_time")
        recent = h.tail(limit)
        return {"entity_id": entity_id, "as_of_time": as_of_time, "n_prior_tx": int(len(h)),
                "amount_sum": float(h["amount"].sum()) if len(h) else 0.0,
                "amount_max": float(h["amount"].max()) if len(h) else None,
                "recent": [{"event_time": int(t), "amount": float(a)} for t, a in zip(recent["event_time"], recent["amount"])]}

    def _case(self, case_id: str) -> str:
        con = sqlite3.connect(f"file:{self._db.as_posix()}?mode=ro", uri=True)   # read-only
        try:
            row = con.execute("SELECT record_json FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        finally:
            con.close()
        if row is None:
            raise KeyError(case_id)
        return row[0]


if __name__ == "__main__":
    TxnServer().serve_stdio()
