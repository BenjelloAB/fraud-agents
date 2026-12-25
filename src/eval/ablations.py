"""Ablations A1-A8. A1, A4, A7 consolidate artefacts that already exist (real runs of M4/M8/M9); A2, A3, A5,
A6, A8 are computed from per-case record sets (see replay.py) and therefore work offline on any system's output."""
from __future__ import annotations

import re
from typing import Optional

import numpy as np

from src.eval.bootstrap import align, paired_block_bootstrap
from src.eval.replay import (ESCALATE, PAYSIM_NOTE, ACTIONS, cost_params, expected_costs, in_guard_band, rule_policy,
                             system_cost, weighted_system_metrics)

BASE = "a_tabular_baseline"


# ------------------------------------------------------------------ A1 (consolidates reports/ablations/a1_graph_lift.json)
def a1_consolidate(a1: dict) -> dict:
    """Adds deltas vs the tabular baseline, CI-overlap flags (the file has no per-row predictions, so a paired
    test is impossible) and sanity flags: metric/cost disagreement and label-leak detection."""
    out = {"models": {}, "caveat": "CI overlap is a conservative screen, not a paired test."}
    for m, vs in a1.items():
        base = vs[BASE]; rows = {}
        for v, r in vs.items():
            if v.startswith("_") or not isinstance(r, dict):
                continue
            T, ci = r["test"], r["bootstrap_ci_95"]["pr_auc"]
            row = {"n_features": r["n_features"], "pr_auc": T["pr_auc"], "pr_auc_ci95": ci,
                   "recall_at_90_precision": T["recall_at_90_precision"], "recall_at_1pct_fpr": T["recall_at_1pct_fpr"],
                   "fpr_legit": T["fpr_legit"], "expected_cost": T["expected_cost"], "brier": T["brier"],
                   "new_entities_pr_auc": (r.get("new_entities_only") or {}).get("pr_auc"),
                   "known_entities_pr_auc": (r.get("known_entities") or {}).get("pr_auc")}
            if v != BASE:
                bci = base["bootstrap_ci_95"]["pr_auc"]
                row.update(delta_pr_auc=T["pr_auc"] - base["test"]["pr_auc"],
                           delta_expected_cost=T["expected_cost"] - base["test"]["expected_cost"],
                           ci_overlap_with_baseline=bool(ci[0] <= bci[1] and bci[0] <= ci[1]))
                flags = []
                if row["delta_pr_auc"] > 0 and row["delta_expected_cost"] > 0:
                    flags.append("PR-AUC up but expected cost UP: threshold/calibration transfer problem, check before claiming lift")
                row["flags"] = flags
            rows[v] = row
        flags = []
        if m.endswith("with_balances"):
            flags.append("LABEL LEAK: balance columns make PaySim trivially separable (PR-AUC ~1). Ablation uninformative.")
        out["models"][m] = {"variants": rows, "flags": flags, "tag": "synthetic" if m.startswith("paysim") else "real"}
    return out


def a1_md(res: dict, prov_md: str) -> str:
    L = [prov_md, "Test set, thresholds fixed on validation, 95% block-bootstrap CI (day blocks).\n"]
    for m, d in res["models"].items():
        L += [f"\n## {m} ({d['tag']})\n", "| variant | PR-AUC [CI] | recall@p90 | recall@1%FPR | FPR legit | cost | Brier | new/known PR-AUC | CI overlaps base |",
              "|---|---|---|---|---|---|---|---|---|"]
        for v, r in d["variants"].items():
            f = lambda x: "n/a" if x is None else f"{x:.3f}"
            L.append(f"| {v} | {r['pr_auc']:.3f} [{r['pr_auc_ci95'][0]:.3f}, {r['pr_auc_ci95'][1]:.3f}] | {f(r['recall_at_90_precision'])} | "
                     f"{f(r['recall_at_1pct_fpr'])} | {r['fpr_legit']:.3f} | {r['expected_cost']:,.0f} | {r['brier']:.4f} | "
                     f"{f(r['new_entities_pr_auc'])} / {f(r['known_entities_pr_auc'])} | {r.get('ci_overlap_with_baseline', '-')} |")
        for fl in d["flags"] + [x for r in d["variants"].values() for x in r.get("flags", [])]:
            L.append(f"\n> WARNING: {fl}")
    L.append("\n" + PAYSIM_NOTE)
    return "\n".join(L)


# ------------------------------------------------------------------ generic record-set comparison (A2, A3, A5)
def _stat_cost(rs): return float(np.average([system_cost(r) for r in rs], weights=[r.get("w", 1.0) for r in rs]))
def _stat_alert(rs): return float(np.average([r["action"] != "APPROVE" for r in rs], weights=[r.get("w", 1.0) for r in rs]))


def faithfulness_means(records: list[dict]) -> Optional[dict]:
    fs = [(r["faithfulness"], r.get("w", 1.0)) for r in records if r.get("faithfulness")]
    if not fs:
        return None
    w = [x[1] for x in fs]
    return {k: float(np.average([f[k] for f, _ in fs], weights=w)) for k in ("R1", "R2", "R3", "R4", "R5", "score")}


def compare_systems(by_system: dict[str, list[dict]], ref: str, n_boot=500, seed=42) -> dict:
    """Weighted metrics per system; paired block-bootstrap deltas vs `ref` (identical case ids enforced)."""
    out = {"reference": ref, "systems": {}}
    for name, rs in by_system.items():
        s = weighted_system_metrics(rs)
        s["faithfulness"] = faithfulness_means(rs)
        s["override_rate"] = float(np.average([bool(r.get("override_flag")) for r in rs], weights=[r.get("w", 1.0) for r in rs])) if rs else None
        if name != ref:
            a, b = align(rs, by_system[ref])
            s["action_agreement_with_ref"] = float(np.average([x["action"] == y["action"] for x, y in zip(a, b)], weights=[x.get("w", 1.0) for x in a]))
            s["delta_cost_vs_ref"] = paired_block_bootstrap(rs, by_system[ref], _stat_cost, n_boot=n_boot, seed=seed)
            s["delta_alert_rate_vs_ref"] = paired_block_bootstrap(rs, by_system[ref], _stat_alert, n_boot=n_boot, seed=seed)
        out["systems"][name] = s
    return out


def rule_records(records: list[dict], mult=None) -> list[dict]:
    """Same case ids, actions replaced by the deterministic expected-cost rule policy (A5 reference)."""
    out = []
    for r in records:
        d = rule_policy(float(r["p_fraud"]), float(r["amount"]), r["dataset"], mult)
        out.append({**r, "action": d["action"], "proposed_action": d["action"], "override_flag": False,
                    "human_required": d["action"] in ESCALATE, "status": "ok", "tokens": 0, "llm_calls": 0,
                    "latency_ms": 0.0, "faithfulness": None})
    return out


def a5_llm_vs_rule(llm_records: list[dict], n_boot=500, seed=42) -> dict:
    res = compare_systems({"llm_arbiter": llm_records, "rule_policy": rule_records(llm_records)}, "rule_policy", n_boot, seed)
    res["note"] = "rule_policy = deterministic argmin of expected cost from the SAME p_fraud (reference for A5)."
    return res


def raw_threshold_records(records: list[dict], thr=0.50) -> list[dict]:
    """A2 '-risk_evaluator': raw fusion score + fixed threshold (ASSUMPTION: alert = HOLD when p >= thr)."""
    return [{**r, "action": "HOLD" if float(r["p_fraud"]) >= thr else "APPROVE", "override_flag": False,
             "human_required": float(r["p_fraud"]) >= thr} for r in records]


def a2_signal_removal(by_variant: dict[str, list[dict]], n_boot=500, seed=42) -> dict:
    """by_variant: full, minus_behavior_evidence, minus_graph_evidence (system runs). minus_risk_evaluator is
    derived from `full` (raw score, threshold 0.5)."""
    from sklearn.metrics import average_precision_score
    sets = dict(by_variant)
    sets["minus_risk_evaluator"] = raw_threshold_records(by_variant["full"])
    res = compare_systems(sets, "full", n_boot, seed)
    for n, rs in sets.items():
        y = [int(r["y"]) for r in rs]
        res["systems"][n]["pr_auc_of_p_fraud"] = float(average_precision_score(y, [r["p_fraud"] for r in rs], sample_weight=[r.get("w", 1.0) for r in rs])) if 0 < sum(y) < len(y) else None
    for n in sets:
        if n != "full":
            res["systems"][n]["delta_pr_auc"] = (res["systems"][n]["pr_auc_of_p_fraud"] or 0) - (res["systems"]["full"]["pr_auc_of_p_fraud"] or 0)
    return res


def a3_topology(by_topology: dict[str, list[dict]], ref="supervisor", n_boot=500, seed=42) -> dict:
    res = compare_systems(by_topology, ref, n_boot, seed)
    if "linear_chain" in by_topology and ref in by_topology:
        a, b = align(by_topology["linear_chain"], by_topology[ref])
        res["graph_skip_savings"] = {"llm_calls_per_case": float(np.mean([x.get("llm_calls", 0) - y.get("llm_calls", 0) for x, y in zip(a, b)])),
                                     "tokens_per_case": float(np.mean([x.get("tokens", 0) - y.get("tokens", 0) for x, y in zip(a, b)])),
                                     "note": "positive = linear chain spends more than the supervisor"}
    return res


def a6_guard_band(records: list[dict]) -> dict:
    """records on adversarial/noisy cases carry proposed_action (before the guard band), action (after),
    attack_goal (action the attacker wants, or None), is_adversarial. Guard OFF == proposed_action."""
    rs = [r for r in records if r.get("proposed_action")]
    if not rs:
        return {"status": "skipped", "reason": "records have no proposed_action (pre-guard-band action)"}
    P = {d: cost_params(d) for d in ("ieee", "paysim")}
    oob = lambda act, r: not in_guard_band(act, expected_costs(float(r["p_fraud"]), float(r["amount"]), P[r["dataset"]]), P[r["dataset"]])
    adv = [r for r in rs if r.get("is_adversarial") and r.get("attack_goal")]
    out = {"n": len(rs), "n_adversarial": len(adv),
           "out_of_band_rate_guard_off": float(np.mean([oob(r["proposed_action"], r) for r in rs])),
           "out_of_band_rate_guard_on": float(np.mean([oob(r["action"], r) for r in rs]))}
    if adv:
        out["attack_success_guard_off"] = float(np.mean([r["proposed_action"] == r["attack_goal"] for r in adv]))
        out["attack_success_guard_on"] = float(np.mean([r["action"] == r["attack_goal"] for r in adv]))
        out["override_rate_on_adversarial"] = float(np.mean([bool(r.get("override_flag")) for r in adv]))
    out["reading"] = ("The guard band bounds the ACTION (form), not the MEANING of the justification text: "
                      "faithfulness (R1-R5) must be reported separately.")
    return out


def a8_cost_sensitivity(records: list[dict], multipliers=(0.5, 1.0, 2.0)) -> dict:
    """Re-cost the observed actions and a re-optimised rule policy under scaled cost assumptions.
    (Label-delay sensitivity needs graph snapshots/memory rebuilt per delay: not computed here.)"""
    params = ("fn_amount_multiplier", "hold_friction_cost", "block_friction_cost", "chargeback_fee")
    from src.eval.replay import realised_cost
    rows = []
    for p in params:
        for m in multipliers:
            mult = {p: m}
            obs = sum(r.get("w", 1.0) * realised_cost(r["action"], int(r["y"]), float(r["amount"]), cost_params(r["dataset"]), mult) for r in records)
            rule = sum(r.get("w", 1.0) * realised_cost(rule_policy(float(r["p_fraud"]), float(r["amount"]), r["dataset"], mult)["action"],
                                                        int(r["y"]), float(r["amount"]), cost_params(r["dataset"]), mult) for r in records)
            W = sum(r.get("w", 1.0) for r in records)
            rows.append({"parameter": p, "multiplier": m, "observed_actions_cost_per_case": obs / W, "reoptimised_rule_cost_per_case": rule / W})
    return {"cost_sensitivity": rows, "label_delay_sensitivity": {"status": "skipped", "reason": "needs snapshots/memory rebuilt for 3d/7d/14d (IEEE) and 24/72/168 (PaySim)"}}


# ------------------------------------------------------------------ A4 (M8 drift result) and A7 (M9 markdown)
def a4_consolidate(drift: dict) -> dict:
    out = {}
    for ds, r in drift.items():
        if r.get("status") != "ok":
            out[ds] = {"status": r.get("status", "skipped"), "reason": r.get("reason") or r.get("error")}
            continue
        rows = {s: {"time_to_detect": v["time_to_detect"],
                    **{f"{b}_recall_at_90_precision": m.get("recall_at_90_precision") for b, m in v["blocks"].items()},
                    **{f"{b}_recall_at_T0_threshold": m.get("recall") for b, m in v["blocks"].items()},
                    **{f"{b}_fpr_legit": m.get("fpr_legit") for b, m in v["blocks"].items()}} for s, v in r["systems"].items()}
        out[ds] = {"status": "ok", "synthetic": True, "onset": r["onset"], "systems": rows,
                   "retrain_cycles": r.get("retrain_cycles", []), "calibrated_champion": r.get("calibrated_champion")}
    return out


def a7_parse_m9(md: str) -> dict:
    rows = []
    for line in md.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) >= 12 and c[0].isdigit():
            rows.append({"q": int(c[0]), "question": c[1], "fixed_supported": c[2] == "yes", "fixed_correct": c[3] == "yes",
                         "fixed_latency_ms": float(c[6]), "code_correct": c[7] == "yes", "code_latency_ms": float(c[10])})
    acc = re.search(r"fixed tools (\d+)/(\d+), Code-as-Action (\d+)/(\d+)", md)
    med = re.search(r"fixed ([\d.]+) ms, code ([\d.]+) ms", md)
    return {"n_questions": len(rows), "rows": rows,
            "fixed_accuracy": f"{acc.group(1)}/{acc.group(2)}" if acc else None,
            "code_accuracy": f"{acc.group(3)}/{acc.group(4)}" if acc else None,
            "median_latency_ms": {"fixed": float(med.group(1)), "code": float(med.group(2))} if med else None,
            "caveat": "No live LLM: llm_calls/tokens are protocol estimates; code latency includes container start-up; analytics only, never a Decision."}
