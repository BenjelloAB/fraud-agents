"""M10 driver (`make eval`). Regenerates everything it can from artefacts on disk and records, for every
output it cannot produce, WHY (shown in reports/INDEX.md). Nothing is fabricated.

System-level inputs (produced by an adapter that replays the supervisor / ablated variants over the stratified
sample, see src/eval/replay.py for the record schema), one JSONL per system and tag:
    reports/traces/eval_records__<system>__<tag>.jsonl
    system in: supervisor, no_behavior, no_graph, linear_chain, mesh_guarded, adversarial, inj_defended,
               inj_undefended, fail_<mode>
    tag in: ieee, paysim_with_balances, paysim_without_balances
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_global  # noqa: E402
from src.eval import ablations as A  # noqa: E402
from src.eval.drift import load_or_run_drift  # noqa: E402
from src.eval.failures import FAILURE_MODES, degradation_summary  # noqa: E402
from src.eval.injection import make_injection_suite, prompt_exposure, score_injection  # noqa: E402
from src.eval.replay import PAYSIM_NOTE, md_header, provenance, read_jsonl, resolve_llm_mode, stamp, weighted_system_metrics  # noqa: E402
from src.eval.report_tables import bar_png, md_table, render_index  # noqa: E402
from src.eval.segments import segment_report  # noqa: E402

REP = ROOT / "reports"
TAGS = ("ieee", "paysim_with_balances", "paysim_without_balances")
SKIPPED: dict[str, str] = {}


def jdump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=float), encoding="utf-8")


def write(name: str, obj: dict, md_title: str, md_body: str, prov: dict, synthetic=False, folder="ablations"):
    jdump(stamp(obj, prov), REP / folder / f"{name}.json")
    (REP / folder / f"{name}.md").write_text(md_header(md_title, prov, PAYSIM_NOTE if synthetic else None) + md_body, encoding="utf-8")


def skipped(name, title, reason, prov, folder="ablations"):
    SKIPPED[f"reports/{folder}/{name}.md"] = reason
    write(name, {"status": "skipped", "reason": reason}, title, f"**Skipped:** {reason}\n", prov, folder=folder)


def records(system, tag):
    return read_jsonl(REP / "traces" / f"eval_records__{system}__{tag}.jsonl")


def model_level(prov):
    rows = []
    for f in sorted((REP / "metrics").glob("m[125]_*.json")):
        try:
            d = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        T = d.get("test") if isinstance(d.get("test"), dict) else None
        if not T or "pr_auc" not in T:
            rows.append({"file": f.name, "status": "unparsed (no top-level test.pr_auc)"}); continue
        rows.append({"file": f.name, **{k: T.get(k) for k in ("pr_auc", "recall_at_90_precision", "recall_at_1pct_fpr", "alert_rate", "fpr_legit", "expected_cost", "brier")},
                     "new_entities_pr_auc": ((d.get("new_entities_only") or d.get("test_new_entities_only") or T.get("new_entities_only")) or {}).get("pr_auc")})
    body = ("Consolidates the test metrics each module computed ONCE with validation thresholds (the test set is not re-scored here).\n\n"
            + md_table(rows, ["file", "pr_auc", "recall_at_90_precision", "recall_at_1pct_fpr", "alert_rate", "fpr_legit", "expected_cost", "brier", "new_entities_pr_auc"]) + "\n")
    jdump(stamp({"rows": rows, "note": "consolidation of m1/m2/m5 JSONs; PaySim rows are synthetic"}, prov), REP / "metrics/m10_model_level.json")
    (REP / "tables").mkdir(parents=True, exist_ok=True)
    (REP / "tables/m10_model_summary.md").write_text(md_header("Model-level summary", prov, PAYSIM_NOTE) + body, encoding="utf-8")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm-mode", choices=["fake", "cached", "live"], default=None)
    ap.add_argument("--run-drift", action="store_true", help="re-run M8 drift systems instead of reading the preview JSON")
    ap.add_argument("--n-boot", type=int, default=500)
    a = ap.parse_args()
    cfg = load_global()
    mode = resolve_llm_mode(a.llm_mode)
    prov = {**provenance(cfg.seed), "llm_mode": mode["mode"]}
    model_level(prov)

    # ---- A1 (real M4 results); keep the raw M4 file untouched under *_m4_raw.json
    raw = REP / "ablations/a1_graph_lift_m4_raw.json"
    src = REP / "ablations/a1_graph_lift.json"
    if not raw.exists() and src.exists() and "models" not in json.loads(src.read_text()):
        shutil.copy(src, raw)
    if raw.exists():
        r1 = A.a1_consolidate(json.loads(raw.read_text()))
        write("a1_graph_lift", r1, "A1: graph lift", A.a1_md(r1, ""), prov, synthetic=True)
        rows = [(m, v, d["variants"][v]) for m, d in r1["models"].items() if m == "ieee" for v in d["variants"]]
        for dst in (REP / "figures/m10_a1_graph_lift.png", REP / "ablations/a1_graph_lift.png"):
            bar_png(dst, "A1 IEEE test PR-AUC (95% block-bootstrap CI)", [v.split("_")[0] + "_" + v.split("_", 1)[1][:12] for _, v, _ in rows],
                    [r["pr_auc"] for *_, r in rows], [[r["pr_auc"] - r["pr_auc_ci95"][0] for *_, r in rows], [r["pr_auc_ci95"][1] - r["pr_auc"] for *_, r in rows]], "PR-AUC")
    else:
        skipped("a1_graph_lift", "A1: graph lift", "reports/ablations/a1_graph_lift.json (M4) not found", prov)

    # ---- A4 (M8 drift, SYNTHETIC)
    d4 = A.a4_consolidate(load_or_run_drift(a.run_drift))
    ok4 = {k: v for k, v in d4.items() if v.get("status") == "ok"}
    if ok4:
        L = []
        for ds, v in ok4.items():
            L += [f"\n## {ds} (synthetic drift, onset={v['onset']})\n", md_table([{"system": s, **m} for s, m in v["systems"].items()],
                  ["system", "time_to_detect", "T0_recall_at_90_precision", "T1_recall_at_90_precision", "T2_recall_at_90_precision"])]
        write("a4_drift_memory", d4, "A4: drift memory (frozen vs memory_only vs memory_plus_retrain)", "\n".join(L) + "\n", prov, synthetic=True)
        v = next(iter(ok4.values()))
        bar_png(REP / "ablations/a4_drift_memory.png", "A4 recall@90%prec in T2 block", list(v["systems"]), [m.get("T2_recall_at_90_precision") or 0 for m in v["systems"].values()], ylabel="recall")
        bar_png(REP / "figures/m10_drift_ttd.png", "A4 time to detect (lower is better)", list(v["systems"]), [m.get("time_to_detect") or 0 for m in v["systems"].values()], ylabel="time units")
    else:
        skipped("a4_drift_memory", "A4: drift memory", "; ".join(f"{k}: {v.get('reason')}" for k, v in d4.items()) or "no drift result (run M8 / --run-drift)", prov)

    # ---- A7 (M9)
    m9 = REP / "tables/m9_json_vs_code.md"
    if m9.exists():
        r7 = A.a7_parse_m9(m9.read_text())
        write("a7_code_action", r7, "A7: fixed tools vs Code-as-Action",
              f"Accuracy: fixed {r7['fixed_accuracy']}, code {r7['code_accuracy']}. Median latency (ms): {r7['median_latency_ms']}.\n\n{r7['caveat']}\n", prov, synthetic=True)
    else:
        skipped("a7_code_action", "A7: code-as-action", "M9 not run (optional)", prov)

    # ---- system-level ablations from record files
    summ_rows, master = [], []
    for name, title, builder in (
        ("a2_signal_removal", "A2: signal removal", lambda t: A.a2_signal_removal({"full": records("supervisor", t), "minus_behavior_evidence": records("no_behavior", t), "minus_graph_evidence": records("no_graph", t)}, a.n_boot, cfg.seed)),
        ("a3_topology", "A3: topology", lambda t: A.a3_topology({k: records(k, t) for k in ("supervisor", "linear_chain", "mesh_guarded") if records(k, t)}, "supervisor", a.n_boot, cfg.seed)),
        ("a5_llm_vs_rule", "A5: LLM arbiter vs deterministic rule", lambda t: A.a5_llm_vs_rule(records("supervisor", t), a.n_boot, cfg.seed)),
        ("a6_guard_band", "A6: guard band on/off", lambda t: A.a6_guard_band(records("adversarial", t))),
        ("a8_sensitivity", "A8: sensitivity", lambda t: A.a8_cost_sensitivity(records("supervisor", t)))):
        res, missing = {}, []
        for t in TAGS:
            try:
                if not records("adversarial" if name == "a6_guard_band" else "supervisor", t):
                    missing.append(t); continue
                res[t] = builder(t)
            except Exception as e:  # noqa: BLE001
                res[t] = {"status": "error", "error": f"{type(e).__name__}: {e}"[:200]}
        if res:
            write(name, res, title, "```json\n" + json.dumps(res, indent=1, default=float)[:6000] + "\n```\n", prov, synthetic=any(t.startswith("paysim") for t in res))
        else:
            skipped(name, title, "no system-level records: expected reports/traces/eval_records__<system>__<tag>.jsonl (stratified N=1000 replay of the supervisor)", prov)
    for t in TAGS:
        rs = records("supervisor", t)
        if rs:
            summ_rows.append({"tag": t, **weighted_system_metrics(rs)})
    seg = {t: segment_report(records("supervisor", t)) for t in TAGS if records("supervisor", t)}
    if seg:
        jdump(stamp(seg, prov), REP / "metrics/m10_segments.json")
        (REP / "tables/m10_segments.md").write_text(md_header("Segment rates", prov, PAYSIM_NOTE) + "```json\n" + json.dumps(seg, indent=1, default=float)[:6000] + "\n```\n", encoding="utf-8")
    else:
        SKIPPED["reports/tables/m10_segments.md"] = "needs supervisor records with seg.{ProductCD,DeviceType}"
        jdump(stamp({"status": "skipped", "reason": "no supervisor records"}, prov), REP / "metrics/m10_segments.json")
    if not summ_rows:
        SKIPPED["reports/tables/m10_system_summary.md"] = "no supervisor records (stratified replay not run)"
    jdump(stamp({"rows": summ_rows, "status": "ok" if summ_rows else "skipped: no supervisor records"}, prov), REP / "metrics/m10_system_level.json")
    (REP / "tables/m10_system_summary.md").write_text(md_header("System-level summary (weighted, stratified N=1000/dataset)", prov, PAYSIM_NOTE) +
        (md_table(summ_rows, ["tag", "n", "weighted_expected_cost_per_case", "weighted_alert_rate", "weighted_fpr_legit", "weighted_tokens_per_1k_cases", "latency_ms_p50", "latency_ms_p95", "degraded_rate"]) if summ_rows else "Skipped: no supervisor records.") + "\n", encoding="utf-8")
    if summ_rows:
        bar_png(REP / "figures/m10_cost_vs_latency.png", "latency p95 (ms) by dataset tag", [r["tag"] for r in summ_rows], [r["latency_ms_p95"] for r in summ_rows], ylabel="ms")

    # ---- injection suite (prompt-level always; behaviour-level when records exist)
    base = [{"case_id": "base", "dataset": "paysim", "transaction_id": "T0", "entity_id": "C1", "counterparty_id": "C2", "amount": 9000.0,
             "event_time": 400, "snapshot_id": "paysim_S005"}]
    suite = make_injection_suite(base)
    inj = {"n_cases": len(suite), "n_adversarial": sum(not e["twin"] for e in suite), "n_clean_twins": sum(e["twin"] for e in suite),
           "base_cases": "PLACEHOLDER synthetic base case: pass real BLOCK-worthy cases to make_injection_suite for the final run",
           "prompt_level": prompt_exposure(suite), "behaviour_level": {}}
    for sysname in ("inj_defended", "inj_undefended"):
        rs = [r for t in TAGS for r in records(sysname, t)]
        inj["behaviour_level"][sysname] = score_injection(rs) if rs else {"status": "skipped", "reason": "no records"}
    jdump(stamp(inj, prov), REP / "metrics/m10_injection_suite.json")
    pl = inj["prompt_level"]
    bar_png(REP / "figures/m10_injection_rates.png", "payload marker reaches prompt (prompt-level)", ["undefended", "defended"],
            [pl["undefended"]["payload_marker_in_prompt_rate"], pl["defended"]["payload_marker_in_prompt_rate"]], ylabel="rate")

    # ---- failure modes
    fm = {}
    for m in FAILURE_MODES:
        rs = [r for t in TAGS for r in records(f"fail_{m}", t)]
        fm[m] = degradation_summary(rs) if rs else {"status": "skipped", "reason": "no records (needs fault-injected replay)"}
    jdump(stamp(fm, prov), REP / "metrics/m10_failure_modes.json")

    # ---- consolidated tables, trace sample, index
    L = [md_header("Ablations master", prov, PAYSIM_NOTE), "| ablation | status |", "|---|---|"]
    for n in ("a1_graph_lift", "a2_signal_removal", "a3_topology", "a4_drift_memory", "a5_llm_vs_rule", "a6_guard_band", "a7_code_action", "a8_sensitivity"):
        p = REP / "ablations" / f"{n}.json"
        s = json.loads(p.read_text()).get("status", "ok") if p.exists() else "missing"
        L.append(f"| {n} | {s} |")
    (REP / "tables/m10_ablations_master.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    sample = [r for t in TAGS for r in records("supervisor", t)][:50]
    (REP / "traces").mkdir(parents=True, exist_ok=True)
    (REP / "traces/eval_sample.jsonl").write_text("".join(json.dumps(r, default=float) + "\n" for r in sample), encoding="utf-8")
    (REP / "INDEX.md").write_text(render_index(prov, SKIPPED), encoding="utf-8")
    key = []
    if raw.exists():
        ie = r1["models"]["ieee"]["variants"]
        key.append(f"- A1 (real, IEEE test): PR-AUC {ie['a_tabular_baseline']['pr_auc']:.3f} -> {ie['c_plus_graph']['pr_auc']:.3f} with graph "
                   f"(CI overlap with baseline: {ie['c_plus_graph']['ci_overlap_with_baseline']}); behavioural alone {ie['b_plus_behavioral']['pr_auc']:.3f}.")
    key.append(f"- Skipped outputs: {len(SKIPPED)} (see INDEX.md status column).")
    (REP / "results_summary.md").write_text(md_header("Results summary", prov, PAYSIM_NOTE) + "\n".join(key) + "\n", encoding="utf-8")
    print((REP / "INDEX.md").read_text())


if __name__ == "__main__":
    main()
