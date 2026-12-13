"""Isolated specialist evaluation (M6): run the 3 specialists over sampled TEST cases and compare each result with a
direct tool call. Deterministic tool-backed specialists must be (a) schema-valid and (b) exactly equal to the tool
output, so any difference means the wrapper altered something. No LLM is used (llm_calls = 0).

    python scripts/eval_specialists.py [--n 200] [--dataset both|ieee|paysim] [--seed 42] [--root .]

Reports validity, parity, ToolError breakdown (an unavailable artifact shows up as ToolErrors, never as silent
success) and latency. Writes reports/metrics/m6_specialists_isolated.json. Exit code 1 only if schema validity or
parity is below 100% (a ToolError that both paths return identically is valid and in parity).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from src.agents.guardrails_basic import CircuitBreaker
from src.agents.registry import resolve_tool
from src.agents.specialists import (run_behavior_specialist_ex, run_graph_specialist_ex, run_risk_specialist_ex)
from src.contracts.schemas import BehaviorEvidence, Case, GraphEvidence, RiskAssessment, ToolError

SPLIT_FILE = {"ieee": "ieee_cis_split.json", "paysim": "paysim_split.json"}
OUT_CLS = {"behavior_analyst": BehaviorEvidence, "graph_detector": GraphEvidence, "risk_evaluator": RiskAssessment}


# ------------------------------------------------------------------------------------------- sampling
def _parquet_names(path: Path) -> list[str]:
    import pyarrow.parquet as pq
    return pq.read_schema(path).names


def sample_cases(dataset: str, n: int, seed: int, root: Path) -> list[Case]:
    """n random cases from the TEST period (time >= test_start of the M1 split)."""
    split = json.loads((root / "data" / "splits" / SPLIT_FILE[dataset]).read_text())
    t0 = split["test_start"]
    rng = np.random.default_rng(seed)
    if dataset == "ieee":
        df = pd.read_parquet(root / "data" / "interim" / "ieee_cis_merged.parquet",
                             columns=["TransactionID", "TransactionDT", "TransactionAmt"])
        em = pd.read_parquet(root / "data" / "processed" / "ieee_cis" / "entity_map.parquet",
                             columns=["TransactionID", "entity_id"])
        df = df[df["TransactionDT"] >= t0].merge(em, on="TransactionID", how="left")
        df = df.iloc[np.sort(rng.choice(len(df), size=min(n, len(df)), replace=False))]
        return [Case(case_id=f"eval-ieee-{r.TransactionID}", dataset="ieee", transaction_id=str(int(r.TransactionID)),
                     entity_id=str(r.entity_id), amount=float(r.TransactionAmt), event_time=int(r.TransactionDT))
                for r in df.itertuples()]
    path = root / "data" / "interim" / "paysim" / "paysim.parquet"
    cols = ["step", "nameOrig", "nameDest", "amount"] + (["tx_id"] if "tx_id" in _parquet_names(path) else [])
    df = pd.read_parquet(path, columns=cols)
    if "tx_id" not in df.columns:
        df["tx_id"] = np.arange(len(df))                  # M2/M4 convention: tx_id = original row index
    df = df[df["step"] >= t0]
    df = df.iloc[np.sort(rng.choice(len(df), size=min(n, len(df)), replace=False))]
    return [Case(case_id=f"eval-paysim-{r.tx_id}", dataset="paysim", transaction_id=str(int(r.tx_id)),
                 entity_id=str(r.nameOrig), counterparty_id=str(r.nameDest), amount=float(r.amount),
                 event_time=int(r.step)) for r in df.itertuples()]


# ------------------------------------------------------------------------------------------ evaluation
def _valid(obj, cls) -> bool:
    for c in (cls, ToolError):
        if isinstance(obj, c):
            try:
                c.model_validate(obj.model_dump())
                return True
            except Exception:                               # noqa: BLE001
                return False
    return False


def _same(a, b) -> bool:
    return type(a) is type(b) and a.model_dump() == b.model_dump()


def _lat(xs: list[float]) -> dict:
    if not xs:
        return {"p50": None, "p95": None, "mean": None}
    return {"p50": float(np.percentile(xs, 50)), "p95": float(np.percentile(xs, 95)), "mean": float(np.mean(xs))}


class _Acc:
    def __init__(self, cls):
        self.cls, self.n, self.valid, self.same = cls, 0, 0, 0
        self.evidence, self.errors, self.mismatch = 0, Counter(), []
        self.t_direct, self.t_spec, self.extra = [], [], Counter()

    def add(self, case_id, direct, spec, t_direct, t_spec):
        self.n += 1
        self.valid += _valid(spec, self.cls)
        ok = _same(direct, spec)
        self.same += ok
        if not ok and len(self.mismatch) < 5:
            self.mismatch.append(case_id)
        if isinstance(spec, ToolError):
            self.errors[spec.error_type] += 1
        else:
            self.evidence += 1
        self.t_direct.append(t_direct)
        self.t_spec.append(t_spec)

    def report(self) -> dict:
        n = max(self.n, 1)
        return {"n": self.n, "n_evidence": self.evidence, "n_tool_error": self.n - self.evidence,
                "tool_error_types": dict(self.errors), "evidence_rate": self.evidence / n,
                "schema_valid_rate": self.valid / n, "parity_rate": self.same / n, "parity_mismatch_case_ids": self.mismatch,
                "latency_ms": {"direct_tool": _lat(self.t_direct), "specialist": _lat(self.t_spec)}, **dict(self.extra)}


def _timed(fn: Callable, *a, **k):
    t = time.perf_counter()
    out = fn(*a, **k)
    return out, (time.perf_counter() - t) * 1000


def evaluate(cases: list[Case], tools: dict[str, Callable], use_balances: bool = False) -> dict:
    """tools: {'behavior_analyst','graph_detector','risk_evaluator'} -> callables with the real tool signatures.
    A fresh CircuitBreaker per case keeps cases independent (a systematic outage must show its real error type)."""
    acc = {k: _Acc(c) for k, c in OUT_CLS.items()}
    risk_skipped, modes, actions = 0, Counter(), Counter()
    for c in cases:
        br = CircuitBreaker()
        d_b, td = _timed(tools["behavior_analyst"], c)
        s_b = run_behavior_specialist_ex(c, br, None, tool_fn=tools["behavior_analyst"])
        acc["behavior_analyst"].add(c.case_id, d_b, s_b.output, td, s_b.latency_ms)

        d_g, td = _timed(tools["graph_detector"], c)
        s_g = run_graph_specialist_ex(c, br, None, tool_fn=tools["graph_detector"])
        acc["graph_detector"].add(c.case_id, d_g, s_g.output, td, s_g.latency_ms)

        if isinstance(d_b, ToolError) or isinstance(s_b.output, ToolError):
            risk_skipped += 1                                # no behavior evidence -> nothing to evaluate
            continue
        g = None if isinstance(d_g, ToolError) else d_g      # same evidence goes to both paths
        d_r, td = _timed(tools["risk_evaluator"], c, d_b, g, use_balances=use_balances)
        s_r = run_risk_specialist_ex(c, d_b, g, br, None, tool_fn=tools["risk_evaluator"], use_balances=use_balances)
        acc["risk_evaluator"].add(c.case_id, d_r, s_r.output, td, s_r.latency_ms)
        if isinstance(s_r.output, RiskAssessment):
            modes[s_r.output.mode] += 1
            actions[s_r.output.cost_optimal_action] += 1
    out = {k: a.report() for k, a in acc.items()}
    out["risk_evaluator"].update(n_skipped_no_behavior_evidence=risk_skipped, mode_counts=dict(modes),
                                 cost_optimal_action_counts=dict(actions))
    return out


def _merge(per_ds: dict[str, dict]) -> dict:
    """Overall rates weighted by n (tool-error types summed)."""
    out = {}
    for k in OUT_CLS:
        rows = [d[k] for d in per_ds.values() if k in d]
        n = sum(r["n"] for r in rows)
        w = lambda key: (sum(r[key] * r["n"] for r in rows) / n) if n else None
        errs = Counter()
        for r in rows:
            errs.update(r["tool_error_types"])
        out[k] = {"n": n, "evidence_rate": w("evidence_rate"), "schema_valid_rate": w("schema_valid_rate"),
                  "parity_rate": w("parity_rate"), "tool_error_types": dict(errs)}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--dataset", choices=["both", "ieee", "paysim"], default="both")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="reports/metrics/m6_specialists_isolated.json")
    a = ap.parse_args(argv)
    root = Path(a.root)
    datasets = ["ieee", "paysim"] if a.dataset == "both" else [a.dataset]
    tools = {k: resolve_tool(k) for k in OUT_CLS}
    per_ds, notes = {}, []
    for i, ds in enumerate(datasets):
        n = a.n // len(datasets) + (a.n % len(datasets) if i == 0 else 0)
        try:
            cases = sample_cases(ds, n, a.seed, root)
        except Exception as e:                              # noqa: BLE001
            notes.append(f"{ds}: could not sample cases ({type(e).__name__}: {e})")
            continue
        print(f"[M6] {ds}: evaluating {len(cases)} test cases ...", flush=True)
        per_ds[ds] = {"n_cases": len(cases), **evaluate(cases, tools, use_balances=False)}
    overall = _merge(per_ds)
    acc = {"schema_valid_100pct": bool(overall) and all(v["schema_valid_rate"] == 1.0 for v in overall.values() if v["n"]),
           "parity_100pct": bool(overall) and all(v["parity_rate"] == 1.0 for v in overall.values() if v["n"]),
           "all_evidence_available": bool(overall) and all(v["evidence_rate"] == 1.0 for v in overall.values() if v["n"])}
    notes += ["Specialists are deterministic tool wrappers: parity = model_dump equality with a direct tool call "
              "made on the same inputs; schema validity counts typed ToolErrors as valid typed outputs.",
              "evidence_rate < 1 means the underlying tool returned ToolErrors (see tool_error_types) -- e.g. missing "
              "artifacts -- and is reported, not hidden.",
              "PaySim risk calls use use_balances=False (fusion_paysim_no_bal).",
              "No LLM used: include_llm_rationale=False (llm_calls=0)."]
    report = {"module": "M6", "n_requested": a.n, "seed": a.seed, "datasets": per_ds, "overall": overall,
              "acceptance": acc, "llm_calls": 0, "notes": notes}
    path = root / a.out
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"overall": overall, "acceptance": acc}, indent=2))
    return 0 if (acc["schema_valid_100pct"] and acc["parity_100pct"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
