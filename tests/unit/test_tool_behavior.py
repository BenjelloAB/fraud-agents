import pandas as pd
from src.contracts.schemas import BehaviorEvidence, Case
from src.features.behavioral import compute_behavioral_features
from src.tools.behavior_analyst import behavior_analyst, format_behavior_card

STUB = lambda feat, raw: {"behavior_prob": 0.2, "anomaly_score": 0.1, "top_shap": [("velocity_24h", 0.3)]}


def hist():
    return pd.DataFrame([dict(TransactionID=k, entity_id="E1", TransactionDT=k * 4000, TransactionAmt=20.0 + 3 * k,
                              DeviceInfo="dev1" if k % 2 else "dev2", P_emaildomain="gmail.com", addr1=300.0) for k in range(1, 9)])


def case(tid, t, amt):
    return Case(case_id=f"c{tid}", dataset="ieee", transaction_id=str(tid), entity_id="E1", amount=amt, event_time=t,
                normalized_categoricals={"DeviceInfo": "dev1", "P_emaildomain": "gmail.com", "addr1": 300.0})


def precomputed(h):
    f = compute_behavioral_features(h, "ieee")
    f["behavior_prob"], f["anomaly_score"] = 0.2, 0.1
    f["shap1_name"], f["shap1_val"] = "velocity_24h", 0.3
    for i in (2, 3):
        f[f"shap{i}_name"], f[f"shap{i}_val"] = None, float("nan")
    f.index = h["TransactionID"]
    return f


def test_replay_equals_live():
    h = hist()
    row = h[h.TransactionID == 6].iloc[0]
    c = case(6, int(row.TransactionDT), float(row.TransactionAmt))
    r = behavior_analyst(c, "replay", features_df=precomputed(h))      # features calculées avec des lignes futures présentes
    l = behavior_analyst(c, "live", history_df=h, predictor=STUB)
    assert isinstance(r, BehaviorEvidence) and r.model_dump() == l.model_dump()
    assert "free_text" not in str(format_behavior_card(r))


def test_first_tx_flags():
    h = hist(); c = case(1, 4000, 23.0)
    ev = behavior_analyst(c, "live", history_df=h, predictor=STUB)
    assert not ev.has_history and ev.data_quality_flags == ["no_prior_history"] and ev.amount_zscore is None
    assert ev.new_device and ev.new_email and ev.new_address


def test_error_not_raised():
    assert behavior_analyst(case(1, 10, 1.0), "live", history_df=None).__class__.__name__ == "ToolError"