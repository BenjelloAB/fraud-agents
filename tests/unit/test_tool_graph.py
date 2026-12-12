"""graph_detector / format_graph_card contract tests (PaySim patterns, errors, prompt safety)."""
import pandas as pd

from src.contracts.schemas import Case, GraphEvidence, ToolError
from src.graph.algorithms import M4Params, iter_snapshot_tables
from src.graph.features import SnapshotTableStore
from src.graph.projections import PaySimProjector, prepare_paysim_edges
from src.tools.graph_detector import format_graph_card, graph_detector

P = M4Params(fastrp_dim=16)


def reg_paysim(n=4, cad=72):
    snaps = [{"snapshot_id": f"paysim_S{k:03d}", "cutoff_time": k * cad, "valid_from": k * cad,
              "valid_to": (k + 1) * cad} for k in range(n)]
    return {"paysim": {"cadence": cad, "label_delay": 72, "start": 0, "t_min": 0, "t_max": n * cad, "snapshots": snaps}}


def raw(rows):  # (type, orig, dest, step, amount, fraud)
    return pd.DataFrame([{"step": s, "type": t, "amount": a, "nameOrig": o, "nameDest": d, "isFraud": f}
                         for t, o, d, s, a, f in rows])


def build(rows, reg):
    proj = PaySimProjector(prepare_paysim_edges(raw(rows), 72), 24, 0.70)
    tabs = {s["snapshot_id"]: t for s, t, _ in iter_snapshot_tables(proj, reg["paysim"], "paysim", P)}
    return SnapshotTableStore("paysim", root="/nonexistent", preload=tabs)


def pcase(acc, t, cp=None, snap=None):
    return Case(case_id="c", dataset="paysim", transaction_id="t", entity_id=acc, counterparty_id=cp,
                amount=5.0, event_time=t, snapshot_id=snap)


def test_mule_chain_detected_only_after_cashout_before_cutoff():
    reg = reg_paysim()
    rows = [("TRANSFER", "S", "M", 10, 1000.0, 0), ("CASH_OUT", "M", "D", 15, 900.0, 0),     # chain, ratio .9
            ("TRANSFER", "S2", "M2", 10, 1000.0, 0), ("CASH_OUT", "M2", "D2", 50, 900.0, 0),  # too slow (40 > 24)
            ("TRANSFER", "S3", "M3", 10, 1000.0, 0), ("CASH_OUT", "M3", "D3", 12, 500.0, 0),  # ratio .5
            ("TRANSFER", "S4", "M4", 60, 1000.0, 0), ("CASH_OUT", "M4", "D4", 80, 900.0, 0)]  # cash-out at 80
    store = build(rows, reg)
    assert graph_detector(pcase("M", 100), registry=reg, tables=store).suspicious_pattern == "mule_chain"
    assert graph_detector(pcase("M2", 100), registry=reg, tables=store).suspicious_pattern == "none"
    assert graph_detector(pcase("M3", 100), registry=reg, tables=store).suspicious_pattern == "none"
    # M4: cash-out at step 80 is after cutoff 72 for t=100 (S001) but before cutoff 144 for t=150 (S002)
    assert graph_detector(pcase("M4", 100), registry=reg, tables=store).suspicious_pattern != "mule_chain"
    assert graph_detector(pcase("M4", 150), registry=reg, tables=store).suspicious_pattern == "mule_chain"


def test_hub_known_fraud_counterparty_and_new_account():
    reg = reg_paysim()
    rows = [("TRANSFER", f"S{i}", "HUB", 5 + i % 3, 10.0, 0) for i in range(15)]
    rows += [("TRANSFER", "V", "MULE", 6, 500.0, 1)]                       # fraud edge, label at 78 (<= 144)
    store = build(rows, reg)
    ev = graph_detector(pcase("HUB", 100), registry=reg, tables=store)
    assert ev.suspicious_pattern == "hub" and ev.in_degree == 15
    ev_early = graph_detector(pcase("MULE", 100), registry=reg, tables=store)  # S001 cutoff 72: label 78 not yet known
    assert ev_early.known_fraud_neighbors_1hop == 0
    ev_late = graph_detector(pcase("V", 150, cp="S1"), registry=reg, tables=store)  # S002 cutoff 144
    assert ev_late.entity_is_new is False and ev_late.component_size >= 2
    new = graph_detector(pcase("GHOST", 150), registry=reg, tables=store)
    assert new.entity_is_new and new.suspicious_pattern == "none"


def test_errors_are_typed_never_raised():
    reg = reg_paysim()
    store = build([("TRANSFER", "A", "B", 5, 1.0, 0)], reg)
    e = graph_detector(pcase("A", 100, snap="paysim_S003"), registry=reg, tables=store)
    assert isinstance(e, ToolError) and e.error_type == "snapshot_mismatch" and not e.retryable
    reg2 = reg_paysim(); reg2["paysim"]["start"] = 50
    e2 = graph_detector(pcase("A", 10), registry=reg2, tables=store)
    assert isinstance(e2, ToolError) and e2.error_type == "no_snapshot"
    empty = SnapshotTableStore("paysim", root="/nonexistent")
    e3 = graph_detector(pcase("A", 100), registry=reg, tables=empty)
    assert isinstance(e3, ToolError) and e3.error_type == "snapshot_table_missing"


def test_card_is_prompt_safe():
    reg = reg_paysim()
    store = build([("TRANSFER", "A", "B", 5, 1.0, 0)], reg)
    ev = graph_detector(pcase("A", 100), registry=reg, tables=store)
    assert isinstance(ev, GraphEvidence) and ev.as_of_time == 72
    card = format_graph_card(ev)
    assert "entity_id" not in card and "component_id" not in card
    for k, v in card.items():
        assert v is None or isinstance(v, (bool, int, float)) or k in ("suspicious_pattern", "snapshot_id"), k
    assert card["suspicious_pattern"] in ("none", "hub", "shared_device_ring", "mule_chain")
