"""M5-Part2 runner: train/calibrate/evaluate the 3 fusion models, evaluate the deterministic cost policy on TEST,
run the cost-sensitivity grid, write metrics JSONs, figures and reports/tables/m5_policy_summary.md.

    python scripts/run_m5.py [--root .] [--variants ieee paysim_with_bal paysim_no_bal]
                             [--n-boot 500] [--n-boot-paysim 200] [--no-save]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.calibration import calibration_curve

from src.models.fusion import MODES, VARIANTS, VariantResult, dump_json, train_variant
from src.policy.cost_matrix import ACTIONS, costs_array, dataset_cfg, load_cost_config
from src.policy.sensitivity import run_cost_sensitivity_grid

LABEL = {"ieee": "IEEE-CIS", "paysim_with_bal": "PaySim with_balances (label-leaking)",
         "paysim_no_bal": "PaySim without_balances"}


# ------------------------------------------------------------------------------------------ policy
def evaluate_policy(y, p, amounts, dataset: str, cfg: dict | None = None) -> dict:
    """Deterministic expected-cost policy (argmin of expected cost; ties -> least restrictive) scored with REALIZED
    outcomes (label known): cost of the chosen action if fraud (p=1) / legit (p=0)."""
    c = dataset_cfg(dataset, cfg)
    y = np.asarray(y).astype(int)
    p = np.clip(np.asarray(p, float), 0, 1)
    a = np.asarray(amounts, float)
    n = len(y)
    best = costs_array(p, a, c).argmin(axis=1)
    outcome = np.where((y == 1)[:, None], costs_array(np.ones(n), a, c), costs_array(np.zeros(n), a, c))
    chosen = outcome[np.arange(n), best]
    fixed = {act: float(outcome[:, i].sum()) for i, act in enumerate(ACTIONS)}
    fraud, legit = y == 1, y == 0
    dist = np.bincount(best, minlength=4) / n
    return {
        "n": n, "n_fraud": int(fraud.sum()),
        "total_realized_cost": float(chosen.sum()), "realized_cost_per_txn": float(chosen.mean()),
        "total_expected_cost": float(costs_array(p, a, c)[np.arange(n), best].sum()),
        "always_action_total_cost": fixed,
        "best_fixed_action": min(fixed, key=fixed.get),
        "saving_vs_always_approve": float(fixed["APPROVE"] - chosen.sum()),
        "saving_vs_always_approve_pct": float(1 - chosen.sum() / fixed["APPROVE"]) if fixed["APPROVE"] else None,
        "oracle_total_cost": float(outcome.min(axis=1).sum()),
        "action_distribution": {act: float(d) for act, d in zip(ACTIONS, dist)},
        "fraud_not_approved_rate": float((best[fraud] > 0).mean()) if fraud.any() else None,
        "fraud_held_or_blocked_rate": float((best[fraud] >= 2).mean()) if fraud.any() else None,
        "legit_friction_rate": float((best[legit] > 0).mean()) if legit.any() else None,
        "legit_blocked_rate": float((best[legit] == 3).mean()) if legit.any() else None,
    }


def sensitivity(y, p, amounts, dataset: str) -> dict:
    rows = run_cost_sensitivity_grid(y, p, amounts, dataset)
    base = dataset_cfg(dataset)
    y = np.asarray(y).astype(float)
    a = np.asarray(amounts, float)
    n = len(y)
    for r in rows:                                       # always-APPROVE under the same perturbed cell
        c = dict(base)
        c["block_friction_cost"] *= r["block_friction_x"]
        c["chargeback_fee"] *= r["chargeback_x"]
        c["challenge_catch_rate"] = r["challenge_catch_rate"]
        r["always_approve_realized_cost"] = float(costs_array(y, a, c)[:, 0].sum())
    realized = np.array([r["total_realized_cost"] for r in rows]) / n
    beats = [r["total_realized_cost"] <= r["always_approve_realized_cost"] for r in rows]
    ref = next(r for r in rows if r["block_friction_x"] == 1.0 and r["chargeback_x"] == 1.0
               and r["challenge_catch_rate"] == base["challenge_catch_rate"])
    return {"grid": rows, "realized_cost_per_txn": {"min": float(realized.min()), "median": float(np.median(realized)),
                                                    "max": float(realized.max())},
            "beats_always_approve_in_all_cells": bool(all(beats)), "cells_beating_always_approve": int(sum(beats)),
            "n_cells": len(rows), "reference_cell": ref}


# ----------------------------------------------------------------------------------------- figures
def fig_reliability(results: list[VariantResult], path: Path) -> None:
    fig, axes = plt.subplots(1, len(results), figsize=(5.2 * len(results), 4.6), squeeze=False)
    for ax, r in zip(axes[0], results):
        for mode, ls in zip(MODES, ("-", "--")):
            d = r.test[mode]
            if d["y"].sum() == 0:
                continue
            frac, mean = calibration_curve(d["y"], d["p"], n_bins=10, strategy="quantile")
            ax.plot(mean, frac, ls, marker="o", ms=3, label=mode)
        lo = max(1e-5, min(ax.get_xlim()[0], 1e-3))
        ax.plot([lo, 1], [lo, 1], color="grey", lw=0.8, label="perfect")
        ax.set_xscale("log"); ax.set_yscale("log")
        ax.set_xlabel("mean predicted p (test, calibrated)"); ax.set_ylabel("observed fraud rate")
        ax.set_title(LABEL[r.tag], fontsize=9); ax.legend(fontsize=8)
    fig.suptitle("M5 fusion reliability on TEST (quantile bins, log axes)", fontsize=10)
    fig.tight_layout(); path.parent.mkdir(parents=True, exist_ok=True); fig.savefig(path, dpi=130); plt.close(fig)


def fig_sensitivity(sens: dict[str, dict], path: Path) -> None:
    tags = list(sens)
    fig, axes = plt.subplots(2, len(tags), figsize=(5 * len(tags), 7.2), squeeze=False)
    bfs, cbs = (0.5, 1.0, 2.0), (0.5, 1.0, 2.0)
    for j, tag in enumerate(tags):
        rows = [r for r in sens[tag]["full"]["grid"] if r["challenge_catch_rate"] == 0.75]
        n = sens[tag]["n"]
        for i, (key, title, fmt) in enumerate((("cost", "realized cost / txn", "{:.3f}"), ("blk", "BLOCK+HOLD share", "{:.2%}"))):
            m = np.zeros((3, 3))
            for r in rows:
                u, v = bfs.index(r["block_friction_x"]), cbs.index(r["chargeback_x"])
                m[u, v] = r["total_realized_cost"] / n if key == "cost" else r["action_distribution"]["BLOCK"] + r["action_distribution"]["HOLD"]
            ax = axes[i, j]
            im = ax.imshow(m, cmap="viridis_r" if key == "cost" else "magma_r")
            for u in range(3):
                for v in range(3):
                    ax.text(v, u, fmt.format(m[u, v]), ha="center", va="center", color="w", fontsize=8)
            ax.set_xticks(range(3), [f"x{c}" for c in cbs]); ax.set_yticks(range(3), [f"x{b}" for b in bfs])
            ax.set_xlabel("chargeback fee multiplier"); ax.set_ylabel("block friction multiplier")
            ax.set_title(f"{LABEL[tag]}\n{title} (full mode, catch=0.75)", fontsize=8)
            fig.colorbar(im, ax=ax, fraction=0.046)
    fig.suptitle("M5 cost-sensitivity grid on TEST (hypothetical cost constants)", fontsize=10)
    fig.tight_layout(); path.parent.mkdir(parents=True, exist_ok=True); fig.savefig(path, dpi=130); plt.close(fig)


# ------------------------------------------------------------------------------------------- tables
def _f(x, nd=4):
    return "n/a" if x is None else f"{x:.{nd}f}"


def write_summary(results: list[VariantResult], policy: dict, sens: dict, path: Path) -> None:
    L = ["# M5 policy + fusion summary (TEST)", "",
         f"Cost matrix: `configs/cost_matrix.yaml` (version {load_cost_config().get('version')}) -- every constant is a HYPOTHESIS "
         "(see sensitivity). Thresholds/calibrators fitted on val only; test scored once per mode.", "",
         "## Fusion model quality", "",
         "| variant | mode | pr_auc | 95% CI (block bootstrap) | recall@p90 | recall@1%FPR | brier | A1 ref delta pr_auc |",
         "|---|---|---|---|---|---|---|---|"]
    for r in results:
        for m in MODES:
            t = r.report["test"][m]
            ci = r.report["test_bootstrap_ci95_pr_auc"][m]
            d = (r.report["lift_vs_a1_reference"] or {}).get(m, {}).get("delta_pr_auc")
            L.append(f"| {LABEL[r.tag]} | {m} | {_f(t['pr_auc'])} | {('['+_f(ci[0])+', '+_f(ci[1])+']') if ci else 'n/a'} | "
                     f"{_f(t['recall_at_90_precision'])} | {_f(t['recall_at_1pct_fpr'])} | {_f(t['brier'], 5)} | {_f(d)} |")
    L += ["", "## Deterministic expected-cost policy (reference for Ablation A5)", "",
          "| variant | mode | realized cost / txn | always-APPROVE / txn | saving vs APPROVE | oracle / txn | fraud held/blocked | legit friction | APPROVE | CHALLENGE | HOLD | BLOCK |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        for m in MODES:
            q, n = policy[r.tag][m], policy[r.tag][m]["n"]
            ad = q["action_distribution"]
            L.append(f"| {LABEL[r.tag]} | {m} | {_f(q['realized_cost_per_txn'])} | {_f(q['always_action_total_cost']['APPROVE']/n)} | "
                     f"{_f(q['saving_vs_always_approve_pct'], 3)} | {_f(q['oracle_total_cost']/n)} | {_f(q['fraud_held_or_blocked_rate'], 3)} | "
                     f"{_f(q['legit_friction_rate'], 4)} | " + " | ".join(f"{ad[a]:.4f}" for a in ACTIONS) + " |")
    L += ["", "## Sensitivity (27 cells: block friction x0.5/1/2, chargeback x0.5/1/2, challenge catch 0.5/0.75/0.95)", "",
          "| variant | mode | cost/txn min | median | max | beats always-APPROVE in all cells |", "|---|---|---|---|---|---|"]
    for r in results:
        for m in MODES:
            s = sens[r.tag][m]
            rc = s["realized_cost_per_txn"]
            L.append(f"| {LABEL[r.tag]} | {m} | {_f(rc['min'])} | {_f(rc['median'])} | {_f(rc['max'])} | {s['beats_always_approve_in_all_cells']} ({s['cells_beating_always_approve']}/{s['n_cells']}) |")
    L += ["", "## Caveats", "",
          "- PaySim is synthetic; `with_balances` leaks the label through balance identities. Never read PaySim numbers as real-world performance.",
          "- Costs are hypothetical constants, not measured losses; realized cost uses the same matrix with the true label.",
          "- Fusion is trained with 30% graph masking (train only). `behavior_only` is scored by masking graph columns on val/test.",
          "- A1 deltas are reference only: A1 used `g_account_lifetime` and no masking, so it is not an exact counterpart.",
          "- If a features table was missing at run time the per-variant JSON `notes` says so."]
    for r in results:
        for n in r.report["notes"]:
            if "MISSING" in n:
                L.append(f"- **{LABEL[r.tag]}**: {n}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    ap.add_argument("--n-boot", type=int, default=500)
    ap.add_argument("--n-boot-paysim", type=int, default=200)
    ap.add_argument("--mask-frac", type=float, default=0.30)
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    results, policy, sens = [], {}, {}
    for tag in a.variants:
        print(f"[M5] training {tag} ...", flush=True)
        res = train_variant(tag, root, mask_frac=a.mask_frac, save=not a.no_save,
                            n_boot=a.n_boot if res_is_ieee(tag) else a.n_boot_paysim)
        ds = res.dataset
        policy[tag] = {m: evaluate_policy(res.test[m]["y"], res.test[m]["p"], res.test[m]["amount"], ds) for m in MODES}
        sens[tag] = {m: sensitivity(res.test[m]["y"], res.test[m]["p"], res.test[m]["amount"], ds) for m in MODES}
        sens[tag]["n"] = len(res.test["full"]["y"])
        res.report["policy_test"] = policy[tag]
        res.report["sensitivity_test"] = {m: {k: v for k, v in sens[tag][m].items() if k != "grid"} for m in MODES}
        res.report["sensitivity_grid_full"] = sens[tag]["full"]["grid"]
        res.report["sensitivity_grid_behavior_only"] = sens[tag]["behavior_only"]["grid"]
        dump_json(res.report, root / "reports" / "metrics" / f"{VARIANTS[tag]['report']}.json")
        results.append(res)
    fig_reliability(results, root / "reports" / "figures" / "m5_reliability_fusion.png")
    fig_sensitivity(sens, root / "reports" / "figures" / "m5_sensitivity_grid.png")
    write_summary(results, policy, sens, root / "reports" / "tables" / "m5_policy_summary.md")
    print_handoff(results, policy)
    return 0


def res_is_ieee(tag: str) -> bool:
    return VARIANTS[tag]["dataset"] == "ieee"


def print_handoff(results: list[VariantResult], policy: dict) -> None:
    print("\n=== M5 HAND-OFF (test) ===")
    print("risk_evaluator(case: Case, behavior: BehaviorEvidence, graph: GraphEvidence | None = None, "
          "use_balances: bool = False) -> RiskAssessment | ToolError ; format_risk_card(assessment) -> dict")
    for r in results:
        for m in MODES:
            t, q = r.report["test"][m], policy[r.tag][m]
            print(f"{r.tag:16s} {m:13s} pr_auc={t['pr_auc']:.4f} r@p90={t['recall_at_90_precision']:.4f} "
                  f"brier={t['brier']:.5f} | policy cost/txn={q['realized_cost_per_txn']:.4f} "
                  f"vs approve={q['always_action_total_cost']['APPROVE']/q['n']:.4f} "
                  f"saving={q['saving_vs_always_approve_pct']:.1%} dist={ {k: round(v, 4) for k, v in q['action_distribution'].items()} }")


if __name__ == "__main__":
    raise SystemExit(main())
