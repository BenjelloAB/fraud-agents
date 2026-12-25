"""Replay harness core (M10): provenance, stratified inverse-probability sampling (D-19), weighted
(Horvitz-Thompson / Hajek) system metrics, resumable JSONL replay, LLM-mode resolution.

Per-case record schema used by every system-level function (extra keys are ignored):
  case_id, dataset, tag ("ieee" | "paysim_with_balances" | "paysim_without_balances"), y, amount, day,
  p_fraud, action, proposed_action (pre-guard-band, optional), cost_optimal_action, override_flag,
  human_required, status ("ok"|"degraded"|"pending_human"|"error"), tokens, llm_calls, latency_ms,
  backtracks, faithfulness {R1..R5, score}, w (= 1/pi), seg {ProductCD, DeviceType, ...}.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
import subprocess
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = ("APPROVE", "CHALLENGE", "HOLD", "BLOCK")
ESCALATE = ("HOLD", "BLOCK")


# ------------------------------------------------------------------ provenance
def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=5, check=True).stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def provenance(seed: int = 42, model_version: str = "fusion_v1", prompt_version: Optional[str] = None) -> dict:
    """Keys every M10 output must embed (rule 1)."""
    cm = yaml.safe_load((ROOT / "configs/cost_matrix.yaml").read_text())
    ag = yaml.safe_load((ROOT / "configs/agents.yaml").read_text())
    return {"git_commit": _git_commit(), "model_version": model_version,
            "prompt_version": prompt_version or str(ag.get("version", "v1")),
            "cost_matrix_version": str(cm.get("version", "v1")), "seed": int(seed)}


def stamp(obj: dict, prov: dict) -> dict:
    return {**prov, **obj}


def md_header(title: str, prov: dict, synthetic_note: Optional[str] = None) -> str:
    h = f"# {title}\n\n`" + "` `".join(f"{k}={v}" for k, v in prov.items()) + "`\n"
    return h + (f"\n> {synthetic_note}\n" if synthetic_note else "") + "\n"


PAYSIM_NOTE = "PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance."


# ------------------------------------------------------------------ cost model (mirrors configs/cost_matrix.yaml)
@lru_cache(maxsize=4)
def cost_params(dataset: str) -> dict:
    """ASSUMPTIONS from configs/cost_matrix.yaml. dataset in {'ieee','paysim'}."""
    return yaml.safe_load((ROOT / "configs/cost_matrix.yaml").read_text())[dataset]


def realised_cost(action: str, y: int, amount: float, P: dict, mult: Optional[dict] = None) -> float:
    """E[cost | action, true label] under the yaml assumptions. If this diverges from
    src/policy/cost_matrix.py, `crosscheck_policy` reports it. `mult` scales named parameters (A8)."""
    P = {**P, **{k: P[k] * v for k, v in (mult or {}).items()}}
    loss = amount * P["fn_amount_multiplier"] + P["chargeback_fee"]
    if action == "APPROVE":
        return loss if y else 0.0
    if action == "CHALLENGE":
        base = P["challenge_fixed_cost"]
        return base + ((1 - P["challenge_catch_rate"]) * loss if y
                       else P["challenge_abandon_rate"] * P["challenge_abandon_loss_pct"] * amount)
    pre = "hold" if action == "HOLD" else "block"
    return P[f"{pre}_review_cost"] + ((1 - P[f"{pre}_catch_rate"]) * loss if y else P[f"{pre}_friction_cost"])


def expected_costs(p: float, amount: float, P: dict, mult: Optional[dict] = None) -> dict:
    return {a: p * realised_cost(a, 1, amount, P, mult) + (1 - p) * realised_cost(a, 0, amount, P, mult)
            for a in ACTIONS}


def rule_policy(p: float, amount: float, dataset: str, mult: Optional[dict] = None) -> dict:
    """Deterministic expected-cost rule (A5 reference): argmin, ties -> least severe action."""
    c = expected_costs(p, amount, cost_params(dataset), mult)
    order = sorted(ACTIONS, key=lambda a: (c[a], ACTIONS.index(a)))
    return {"action": order[0], "expected_costs": c, "margin": c[order[1]] - c[order[0]]}


def in_guard_band(action: str, costs: dict, P: dict) -> bool:
    """Golden Rule 9: escalation (HOLD/BLOCK) always permitted; otherwise within
    max(rel_margin * best, abs_margin) of the cost-optimal action."""
    if action in ESCALATE:
        return True
    best = min(costs.values())
    return costs[action] <= best + max(P["guard_band_rel_margin"] * best, P["guard_band_abs_margin"])


def crosscheck_policy(samples=((0.01, 50.0), (0.2, 500.0), (0.9, 2000.0)), dataset="ieee") -> dict:
    """Compare this module's expected costs with src.policy.cost_matrix (if importable)."""
    try:
        from src.policy.cost_matrix import compute_expected_costs
    except Exception as e:  # noqa: BLE001
        return {"status": "skipped", "reason": f"{type(e).__name__}: {e}"[:120]}
    worst = 0.0
    for p, a in samples:
        ref, mine = compute_expected_costs(p, a, dataset), expected_costs(p, a, cost_params(dataset))
        ref = ref.get("expected_cost_by_action", ref)
        worst = max(worst, max(abs(ref[k] - mine[k]) for k in ACTIONS))
    return {"status": "ok", "max_abs_diff": worst, "consistent": worst < 1e-6}


# ------------------------------------------------------------------ stratified IPW sampling (D-19)
def stratified_sample(df: pd.DataFrame, *, y_col="y", amount_col="amount", score_col: Optional[str] = None,
                      gray: Optional[tuple] = None, n_fraud=300, n_gray=300, n_legit=400, n_amount_bins=4,
                      seed=42) -> pd.DataFrame:
    """Strata: fraud (all up to n_fraud) | gray (legit with score in `gray`, up to n_gray) | legit split in
    amount quantile bins (proportional allocation of n_legit). Adds `stratum`, `pi`, `w=1/pi`."""
    rng = np.random.default_rng(seed)
    d = df.copy()
    d["stratum"] = "legit"
    d.loc[d[y_col] == 1, "stratum"] = "fraud"
    if score_col is not None and gray is not None:
        m = (d[y_col] == 0) & d[score_col].between(gray[0], gray[1])
        d.loc[m, "stratum"] = "gray"
    rest = d["stratum"] == "legit"
    if rest.any():
        bins = pd.qcut(d.loc[rest, amount_col].rank(method="first"), min(n_amount_bins, int(rest.sum())), labels=False)
        d.loc[rest, "stratum"] = "legit_b" + bins.astype(int).astype(str)
    size = d["stratum"].value_counts()
    alloc = {"fraud": min(n_fraud, size.get("fraud", 0)), "gray": min(n_gray, size.get("gray", 0))}
    lb = [s for s in size.index if s.startswith("legit_b")]
    tot = sum(size[s] for s in lb)
    if tot:
        raw = {s: n_legit * size[s] / tot for s in lb}
        base = {s: max(1, int(raw[s])) for s in lb}
        left = n_legit - sum(base.values())
        for s in sorted(lb, key=lambda s: raw[s] - int(raw[s]), reverse=True):
            if left <= 0:
                break
            base[s] += 1; left -= 1
        alloc.update({s: min(base[s], size[s]) for s in lb})
    picks = []
    for s, n in alloc.items():
        if n and s in size.index:
            idx = d.index[d["stratum"] == s].to_numpy()
            picks.append(rng.choice(idx, int(n), replace=False))
    out = d.loc[np.sort(np.concatenate(picks))].copy() if picks else d.iloc[:0].copy()
    out["pi"] = out["stratum"].map({s: alloc[s] / size[s] for s in alloc if s in size.index})
    out["w"] = 1.0 / out["pi"]
    return out


# ------------------------------------------------------------------ weighted system metrics (Hajek ratio)
def _w(r): return float(r.get("w", 1.0))


def system_cost(r: dict) -> float:
    return realised_cost(r["action"], int(r["y"]), float(r["amount"]), cost_params(r["dataset"]))


def weighted_system_metrics(records: list[dict], usd_per_1m_tokens: float = 0.0, n_population: Optional[int] = None) -> dict:
    """Weighted estimates extrapolated to the full stream the sample was drawn from."""
    rs = [r for r in records if r.get("status") != "error"]
    if not rs:
        return {"n": 0}
    w = np.array([_w(r) for r in rs]); y = np.array([int(r["y"]) for r in rs])
    alert = np.array([r["action"] != "APPROVE" for r in rs]); cost = np.array([system_cost(r) for r in rs])
    tok = np.array([float(r.get("tokens", 0)) for r in rs]); llm = np.array([float(r.get("llm_calls", 0)) for r in rs])
    lat = np.array([float(r.get("latency_ms", 0.0)) for r in rs])
    W = w.sum()
    leg = y == 0
    return {"n": len(rs), "n_errors": len(records) - len(rs), "estimated_population": float(n_population or W),
            "weighted_expected_cost_per_case": float((w * cost).sum() / W),
            "weighted_expected_cost_total": float((w * cost).sum()),
            "weighted_alert_rate": float((w * alert).sum() / W),
            "weighted_fpr_legit": float((w[leg] * alert[leg]).sum() / w[leg].sum()) if leg.any() else None,
            "weighted_recall": float((w[y == 1] * alert[y == 1]).sum() / w[y == 1].sum()) if (y == 1).any() else None,
            "weighted_tokens_per_1k_cases": float((w * tok).sum() / W * 1000),
            "weighted_llm_calls_per_case": float((w * llm).sum() / W),
            "weighted_llm_cost_per_1k_cases": float((w * tok).sum() / W * 1000 * usd_per_1m_tokens / 1e6),
            "latency_ms_p50": float(np.percentile(lat, 50)), "latency_ms_p95": float(np.percentile(lat, 95)),
            "degraded_rate": float(np.average([r.get("status") == "degraded" for r in rs], weights=w)),
            "human_escalation_rate": float(np.average([bool(r.get("human_required")) or r["action"] in ESCALATE
                                                       for r in rs], weights=w)),
            "backtrack_rate": float(np.average([float(r.get("backtracks", 0)) > 0 for r in rs], weights=w))}


# ------------------------------------------------------------------ resumable replay
def read_jsonl(path) -> list[dict]:
    p = Path(path)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def replay(cases: Iterable[dict], system_fn: Callable[[dict], dict], out_path, *, resume: bool = True) -> list[dict]:
    """Run `system_fn(case)` per case, appending one JSON line per case. Re-running skips finished case_ids
    (crash/quota safe). A raising system yields a record with status='error' instead of aborting."""
    out = Path(out_path); out.parent.mkdir(parents=True, exist_ok=True)
    done = {r["case_id"] for r in read_jsonl(out)} if resume else set()
    if not resume and out.exists():
        out.unlink()
    with out.open("a", encoding="utf-8") as f:
        for c in cases:
            if c["case_id"] in done:
                continue
            try:
                rec = {**c, **system_fn(c)}
            except Exception as e:  # noqa: BLE001
                rec = {**c, "status": "error", "error": f"{type(e).__name__}: {str(e)[:160]}", "action": "HOLD"}
            f.write(json.dumps(rec, default=float) + "\n"); f.flush()
    return read_jsonl(out)


def resolve_llm_mode(arg: Optional[str] = None, env=None) -> dict:
    """fake (default w/o key) | cached | live (default with OPENAI_API_KEY; 3 seeds at temperature 0)."""
    env = os.environ if env is None else env
    mode = arg or ("live" if env.get("OPENAI_API_KEY") else "fake")
    if mode not in ("fake", "cached", "live"):
        raise ValueError("llm mode must be fake|cached|live")
    if mode == "live" and not env.get("OPENAI_API_KEY"):
        raise RuntimeError("--llm-mode live needs OPENAI_API_KEY in .env")
    return {"mode": mode, "seeds": 3 if mode == "live" else 1, "temperature": 0.0}


def llm_variance(by_seed: dict[int, list[dict]]) -> dict:
    """Residual LLM variance: share of cases whose final action differs across seeds."""
    maps = [{r["case_id"]: r["action"] for r in rs} for rs in by_seed.values()]
    ids = set.intersection(*[set(m) for m in maps]) if maps else set()
    dis = [len({m[i] for m in maps}) > 1 for i in ids]
    return {"n_cases": len(ids), "n_seeds": len(maps), "action_disagreement_rate": float(np.mean(dis)) if dis else None}
