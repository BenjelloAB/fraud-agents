import numpy as np
from src.contracts.schemas import RiskAssessment
from src.policy.cost_matrix import compute_expected_costs, decide_cost_optimal, compute_amount_bucket_thresholds
from src.policy.guard_band import PROTECTION_RANK, is_within_guard_band
from src.policy.sensitivity import run_cost_sensitivity_grid


def _assess(p, amount, ds="ieee"):
    costs, best, margin = decide_cost_optimal(p, amount, ds)
    return RiskAssessment(p_fraud=p, mode="full", expected_cost_by_action=costs, cost_optimal_action=best,
                          cost_margin_to_second_best=margin, model_version="test")


def test_monotonicity():
    for ds in ("ieee", "paysim"):
        for amt in (10, 100, 1000):
            ranks = [PROTECTION_RANK[decide_cost_optimal(p, amt, ds)[1]] for p in np.linspace(0, 1, 101)]
            assert ranks == sorted(ranks)


def test_amount_scaling():
    lo, hi = compute_expected_costs(0.2, 100, "ieee"), compute_expected_costs(0.2, 1000, "ieee")
    assert (hi["APPROVE"] - lo["APPROVE"]) > (hi["BLOCK"] - lo["BLOCK"])


def test_threshold_ordering():
    for ds in ("ieee", "paysim"):
        for r in compute_amount_bucket_thresholds(ds):
            assert 0 < r["t_low"] <= r["t_high"] < 1


def test_guard_band():
    a = _assess(0.95, 100)
    ok, why = is_within_guard_band("APPROVE", a, "ieee")
    assert not ok and why.startswith("outside_guard_band")
    b = _assess(0.10, 100)
    assert b.cost_optimal_action == "CHALLENGE"
    assert is_within_guard_band("HOLD", b, "ieee") == (True, "human_escalation_permitted")


def test_sensitivity_grid():
    rng = np.random.default_rng(0)
    p = rng.random(500)
    y = (rng.random(500) < p).astype(int)
    a = rng.uniform(5, 500, 500)
    g = run_cost_sensitivity_grid(y, p, a, "ieee")
    assert len(g) == 27 and abs(sum(g[0]["action_distribution"].values()) - 1) < 1e-9