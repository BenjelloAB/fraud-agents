"""M1 driver: python scripts/run_m1.py [--ieee-only|--paysim-only] [--n-boot N] [--skip-notebooks]"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import precision_recall_curve

from src.config import load_global
from src.data import loaders, splits, uid
from src.eval.metrics import compute_classification_metrics, metrics_at_threshold
from src.models import baseline as bl

MARK_A, MARK_B = "<!-- M1:AUTOGEN:START -->", "<!-- M1:AUTOGEN:END -->"


def jdump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def fill_autogen(path: Path, body: str):
    """Replace the block between the AUTOGEN markers in an ADR with run-time numbers."""
    txt = path.read_text(encoding="utf-8")
    a, b = txt.index(MARK_A) + len(MARK_A), txt.index(MARK_B)
    path.write_text(txt[:a] + "\n" + body.strip() + "\n" + txt[b:], encoding="utf-8")


def fmt(x, nd=4):
    return "n/a" if x is None else f"{x:.{nd}f}"


# ------------------------------------------------------------------ figures
def fig_pr_and_reliability(results: dict, out: Path):
    fig, axes = plt.subplots(1, len(results), figsize=(5 * len(results), 4), squeeze=False)
    for ax, (k, r) in zip(axes[0], results.items()):
        pr, rc, _ = precision_recall_curve(r["y_test"], r["p_test"])
        ax.plot(rc, pr)
        ax.axhline(r["y_test"].mean(), ls="--", c="grey", lw=1)
        ax.set(title=f"{k}\nPR-AUC={r['metrics']['test']['pr_auc']:.3f} (test)", xlabel="recall", ylabel="precision")
    fig.tight_layout(); (out / "m1_pr_curves.png").parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "m1_pr_curves.png", dpi=130); plt.close(fig)

    fig, axes = plt.subplots(1, len(results), figsize=(5 * len(results), 4), squeeze=False)
    for ax, (k, r) in zip(axes[0], results.items()):
        fp, mp = calibration_curve(r["y_test"], r["p_test"], n_bins=10, strategy="quantile")
        ax.plot(mp, fp, "o-", label="calibrated"); lim = max(mp.max(), fp.max()) * 1.05
        ax.plot([0, lim], [0, lim], "--", c="grey")
        ax.set(title=f"{k}\nBrier={r['metrics']['test']['brier']:.4f} ({r['metrics']['calibration']['method']})",
               xlabel="mean predicted", ylabel="observed fraud rate")
    fig.tight_layout(); fig.savefig(out / "m1_reliability.png", dpi=130); plt.close(fig)


def fig_eda(ieee: pd.DataFrame | None, ps: pd.DataFrame | None, out: Path):
    fig, ax = plt.subplots(2, 3, figsize=(16, 8))
    if ieee is not None:
        d = ieee.assign(day=ieee["TransactionDT"] // 86400)
        d.groupby("day")["isFraud"].mean().plot(ax=ax[0, 0], title="IEEE: daily fraud rate")
        for v, c in ((0, "tab:blue"), (1, "tab:red")):
            ax[0, 1].hist(np.log1p(d.loc[d.isFraud == v, "TransactionAmt"]), bins=50, alpha=.5, density=True, color=c)
        ax[0, 1].set_title("IEEE: log1p(amount), legit vs fraud")
        d.groupby("ProductCD")["isFraud"].mean().plot.bar(ax=ax[0, 2], title="IEEE: fraud rate by ProductCD")
    if ps is not None:
        ps.groupby("type")["isFraud"].sum().plot.bar(ax=ax[1, 0], title="PaySim: fraud count by type")
        ps.assign(day=(ps["step"] - 1) // 24).groupby("day")["isFraud"].mean().plot(ax=ax[1, 1], title="PaySim: daily fraud rate")
        for v, c in ((0, "tab:blue"), (1, "tab:red")):
            ax[1, 2].hist(np.log1p(ps.loc[ps.isFraud == v, "amount"]), bins=50, alpha=.5, density=True, color=c)
        ax[1, 2].set_title("PaySim: log1p(amount), legit vs fraud")
    fig.tight_layout(); fig.savefig(out / "m1_eda_overview.png", dpi=110); plt.close(fig)


# ------------------------------------------------------------------ summary table
def summary_table(root: Path):
    rows = [("IEEE-CIS (real)", "m1_baseline_ieee.json"),
            ("PaySim WITH balances (leaky)", "m1_baseline_paysim_with_balances.json"),
            ("PaySim WITHOUT balances", "m1_baseline_paysim_without_balances.json")]
    head = ("| model | PR-AUC [95% CI] | recall@P90 | recall@1%FPR | alert rate | FPR legit | exp. cost | Brier | ROC-AUC | new-entity PR-AUC | val alerts @P90 (TP) |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|\n")
    lines = []
    for label, f in rows:
        p = root / "reports/metrics" / f
        if not p.exists():
            continue
        full = json.loads(p.read_text()); t = full["test"]; th = full["val"]["thresholds"]
        ci = t["bootstrap_ci_95"]["pr_auc"]
        ne = t["new_entities_only"].get("pr_auc")
        lines.append(f"| {label} | {fmt(t['pr_auc'])} [{ci[0]:.3f}, {ci[1]:.3f}] | {fmt(t['recall_at_90_precision'])} | "
                     f"{fmt(t['recall_at_1pct_fpr'])} | {fmt(t['alert_rate'])} | {fmt(t['fpr_legit'],5)} | "
                     f"{t['expected_cost']:.0f} | {fmt(t['brier'],5)} | {fmt(t['roc_auc'])} | {fmt(ne)} | "
                     f"{th['val_alerts_at_p90']} ({th['val_tp_at_p90']}){'' if th['p90_met_on_val'] else ' NOT MET'} |")
    note = ("\nThresholds (P90, FPR 1%, min-cost) and calibrators are fitted on VAL only and applied once to TEST. "
            "Cost = FN: amount + 15, FP: 5 (DRAFT assumption; replaced by configs/cost_matrix.yaml in M5). "
            "recall@P90 is only meaningful when the last column shows a large number of val alerts: precision >= 0.90 on a handful of alerts is noise. "
            "PaySim is synthetic and its balance columns leak the label: never quote PaySim numbers as real-world performance.\n")
    flag = root / "reports/metrics/m1_paysim_isflaggedfraud_rule.json"
    extra = ""
    if flag.exists():
        f = json.loads(flag.read_text())
        extra = (f"\nTrivial `isFlaggedFraud` rule on PaySim test: recall={fmt(f['recall'])}, precision={fmt(f['precision'])}, "
                 f"alert rate={fmt(f['alert_rate'],6)}.\n")
    out = root / "reports/tables/m1_baseline_summary.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("# M1 baseline summary (TEST set)\n\n" + head + "\n".join(lines) + "\n" + note + extra, encoding="utf-8")


# ------------------------------------------------------------------ notebooks
def build_notebooks(root: Path):
    import nbformat as nbf
    nb_dir = root / "notebooks"; nb_dir.mkdir(exist_ok=True)
    setup = ("import sys, json, pathlib\nROOT = pathlib.Path.cwd()\n"
             "ROOT = ROOT if (ROOT/'src').exists() else ROOT.parent\nsys.path.insert(0, str(ROOT))\n"
             "import numpy as np, pandas as pd, matplotlib.pyplot as plt\nfrom src.config import load_global\n"
             "from src.data import loaders, uid, splits\ncfg = load_global()")
    ieee = [
        ("md", "# M1 - EDA: IEEE-CIS\nReal e-commerce data. `TransactionDT` is relative seconds (never a calendar date)."),
        ("code", setup),
        ("code", "df = loaders.load_ieee_merged(cfg)\nprint(df.shape, 'fraud rate', df.isFraud.mean().round(5), 'identity coverage', df.has_identity.mean().round(3))"),
        ("code", "df['day_idx'] = df.TransactionDT // 86400\ndf['hour'] = (df.TransactionDT // 3600) % 24\nfig, ax = plt.subplots(1, 2, figsize=(12, 3.5))\ndf.groupby('day_idx').isFraud.mean().plot(ax=ax[0], title='daily fraud rate')\ndf.groupby('hour').isFraud.mean().plot.bar(ax=ax[1], title='fraud rate by hour-of-day (relative clock)')\nplt.show()"),
        ("code", "print(df.groupby('has_identity').isFraud.agg(['mean', 'size']))\nprint(df.groupby('ProductCD').isFraud.agg(['mean', 'size']))"),
        ("md", "## Entity proxy (`uid`, D-04)"),
        ("code", "emap = pd.read_parquet(ROOT / cfg.paths['processed'] / 'ieee_cis' / 'entity_map.parquet')\nprint(emap.shape, emap.is_singleton_entity.mean().round(3))\ndiag = uid.entity_diagnostics(df, emap.entity_id)\nprint(json.dumps(diag, indent=2))"),
        ("md", "## Time split"),
        ("code", "spec = splits.load_split(ROOT / cfg.paths['splits'] / 'ieee_cis_split.json')\nprint(json.dumps({k: spec[k] for k in ('val_start','test_start','row_counts','fraud_counts','fraud_rates','train_rows_label_unknown_at_val_start')}, indent=2))"),
    ]
    ps = [
        ("md", "# M1 - EDA: PaySim\n**Synthetic** mobile-money data. Balance columns leak the label; every result is reported with and without them."),
        ("code", setup),
        ("code", "df = loaders.load_paysim(cfg)\nprint(df.shape, 'fraud rate', df.isFraud.mean().round(6))\nprint(loaders.paysim_checks(df))"),
        ("code", "print(df.groupby('type').isFraud.agg(['sum', 'mean', 'size']))\nprint('isFlaggedFraud=1:', int(df.isFlaggedFraud.sum()), ' of which fraud:', int(df.loc[df.isFlaggedFraud == 1, 'isFraud'].sum()))"),
        ("code", "print(json.dumps(loaders.paysim_balance_leakage(df), indent=2))"),
        ("code", "df.assign(day=(df.step - 1) // 24).groupby('day').isFraud.agg(['sum', 'mean']).plot(subplots=True, figsize=(10, 5))\nplt.show()"),
        ("code", "spec = splits.load_split(ROOT / cfg.paths['splits'] / 'paysim_split.json')\nprint(json.dumps({k: spec[k] for k in ('val_start','test_start','row_counts','fraud_counts','fraud_rates')}, indent=2))"),
    ]
    for fname, cells in (("01_eda_ieee.ipynb", ieee), ("02_eda_paysim.ipynb", ps)):
        nb = nbf.v4.new_notebook()
        nb.cells = [nbf.v4.new_markdown_cell(c) if k == "md" else nbf.v4.new_code_cell(c) for k, c in cells]
        nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
        nbf.write(nb, nb_dir / fname)


# ------------------------------------------------------------------ pipeline
def run_ieee(cfg, args, results):
    print("[IEEE] merge + uid ..."); sys.stdout.flush()
    df = loaders.build_ieee_merged(cfg, write=True)
    emap = uid.build_entity_map(df)
    ep = ROOT / cfg.paths["processed"] / "ieee_cis" / "entity_map.parquet"
    ep.parent.mkdir(parents=True, exist_ok=True); emap.to_parquet(ep, index=False)
    diag = uid.entity_diagnostics(df, emap["entity_id"])
    df["entity_id"] = emap["entity_id"].to_numpy()

    order = splits.chronological_order(df["TransactionDT"].to_numpy(), df["TransactionID"].to_numpy())
    df = df.iloc[order].reset_index(drop=True)
    spec = splits.make_split_spec("ieee_cis", df, "TransactionDT", "isFraud", cfg.split,
                                  cfg.label_delay.ieee_cis_seconds, "seconds (relative, NOT calendar)")
    splits.write_split(spec, ROOT / cfg.paths["splits"] / "ieee_cis_split.json")
    df = bl.add_time_cols_ieee(df)
    feats = bl.ieee_feature_cols(df)
    print(f"[IEEE] baseline: {len(feats)} features"); sys.stdout.flush()
    r = bl.run_baseline(name="baseline_ieee", df=df, features=feats, spec=spec, seed=cfg.seed,
                        time_col="TransactionDT", label_col="isFraud", amount_col="TransactionAmt",
                        entity_col="entity_id", out_dir=ROOT / "models/baseline_ieee", n_boot=args.n_boot,
                        extra_meta={"entity_diagnostics": diag})
    jdump(r["metrics"], ROOT / "reports/metrics/m1_baseline_ieee.json")
    results["IEEE-CIS"] = r
    return df, spec, diag


def run_paysim(cfg, args, results):
    print("[PaySim] load ..."); sys.stdout.flush()
    df = loaders.load_paysim(cfg)
    checks = loaders.paysim_checks(df)
    leak = loaders.paysim_balance_leakage(df)
    order = splits.chronological_order(df["step"].to_numpy())
    df = df.iloc[order].reset_index(drop=True)
    spec = splits.make_split_spec("paysim", df, "step", "isFraud", cfg.split, cfg.label_delay.paysim_steps, "steps (1 step = 1 hour)")
    splits.write_split(spec, ROOT / cfg.paths["splits"] / "paysim_split.json")
    df = bl.add_paysim_balance_deltas(bl.add_time_cols_paysim(df))

    for mode, wb, fname in (("with_bal", True, "with_balances"), ("no_bal", False, "without_balances")):
        print(f"[PaySim] baseline {mode} ..."); sys.stdout.flush()
        r = bl.run_baseline(name=f"baseline_paysim_{mode}", df=df, features=bl.paysim_feature_cols(wb), spec=spec,
                            seed=cfg.seed, time_col="step", label_col="isFraud", amount_col="amount",
                            entity_col="nameOrig", out_dir=ROOT / f"models/baseline_paysim_{mode}",
                            n_boot=min(args.n_boot, 200),
                            extra_meta={"paysim_mode": fname, "balance_leakage_standalone": leak, "paysim_checks": checks,
                                        "caveat": "SYNTHETIC data; balance columns leak labels; not real-world performance"})
        jdump(r["metrics"], ROOT / f"reports/metrics/m1_baseline_paysim_{fname}.json")
        results[f"PaySim {fname}"] = r

    lab = splits.assign_split(df["step"].to_numpy(), spec["val_start"], spec["test_start"])
    te = df[lab == "test"]
    flag = metrics_at_threshold(te["isFraud"].to_numpy(), te["isFlaggedFraud"].to_numpy(dtype=float), te["amount"].to_numpy(), 0.5)
    flag["note"] = "trivial isFlaggedFraud rule on test (no fitting)"
    jdump(flag, ROOT / "reports/metrics/m1_paysim_isflaggedfraud_rule.json")
    return df, spec, checks, leak


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--ieee-only", action="store_true")
    g.add_argument("--paysim-only", action="store_true")
    ap.add_argument("--n-boot", type=int, default=500)
    ap.add_argument("--skip-notebooks", action="store_true")
    args = ap.parse_args()
    cfg = load_global()
    results: dict = {}
    ieee_df = ps_df = ieee_spec = ps_spec = diag = checks = leak = None
    if not args.paysim_only:
        ieee_df, ieee_spec, diag = run_ieee(cfg, args, results)
    if not args.ieee_only:
        ps_df, ps_spec, checks, leak = run_paysim(cfg, args, results)

    figs = ROOT / "reports/figures"
    fig_pr_and_reliability(results, figs)
    fig_eda(ieee_df, ps_df, figs)
    summary_table(ROOT)

    # ---- ADRs: fill run-time numbers into the AUTOGEN blocks
    spec_rows = "\n".join(f"| {s['dataset']} | {s['val_start']} | {s['test_start']} | {s['row_counts']} | {s['fraud_counts']} | "
                          f"{s['train_rows_label_unknown_at_val_start']} |" for s in (ieee_spec, ps_spec) if s)
    fill_autogen(ROOT / "docs/decisions/001-label-delay.md",
                 "| dataset | val_start | test_start | rows (train/val/test) | fraud (train/val/test) | train rows whose label is not yet known at val_start |\n|---|---|---|---|---|---|\n" + spec_rows)
    if diag:
        fill_autogen(ROOT / "docs/decisions/003-uid-proxy.md", "```json\n" + json.dumps(diag, indent=2) + "\n```")
    if not args.skip_notebooks:
        build_notebooks(ROOT)

    # ---- hand-off summary
    print("\n=========== M1 HAND-OFF ===========")
    cols_out = {}
    if ieee_df is not None:
        cols_out["ieee_cis_merged.parquet"] = list(pd.read_parquet(ROOT / cfg.paths["interim"] / "ieee_cis_merged.parquet").columns)
        cols_out["entity_map.parquet"] = list(pd.read_parquet(ROOT / cfg.paths["processed"] / "ieee_cis/entity_map.parquet").columns)
        cols_out["baseline_ieee_features"] = json.loads((ROOT / "models/baseline_ieee/meta.json").read_text())["features"]
        print(f"ieee_cis_merged.parquet: {len(cols_out['ieee_cis_merged.parquet'])} cols (full list -> reports/metrics/m1_columns.json)")
        print("entity_map.parquet cols:", cols_out["entity_map.parquet"])
    if ps_df is not None:
        cols_out["paysim_features"] = {m: json.loads((ROOT / f"models/baseline_paysim_{m}/meta.json").read_text())["features"] for m in ("with_bal", "no_bal")}
    jdump(cols_out, ROOT / "reports/metrics/m1_columns.json")
    for s in (ieee_spec, ps_spec):
        if s:
            print(f"split {s['dataset']}: val_start={s['val_start']} test_start={s['test_start']} rows={s['row_counts']} fraud={s['fraud_counts']}")
    for k, r in results.items():
        t = r["metrics"]["test"]
        print(f"{k:32s} pr_auc={t['pr_auc']:.4f} recall@P90={fmt(t['recall_at_90_precision'])} brier={t['brier']:.5f} "
              f"| P90 on val: met={r['metrics']['val']['thresholds']['p90_met_on_val']}, "
              f"alerts={r['metrics']['val']['thresholds']['val_alerts_at_p90']}")
        if r["metrics"]["val"]["thresholds"]["val_tp_at_p90"] < 30:
            print(f"  WARNING: {k}: thr_p90 rests on <30 val true positives; recall@P90 is unreliable")


if __name__ == "__main__":
    main()
