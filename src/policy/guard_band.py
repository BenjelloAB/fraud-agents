
from __future__ import annotations
from typing import Literal
from src.policy.cost_matrix import dataset_cfg

PROTECTION_RANK = {"APPROVE": 0, "CHALLENGE": 1, "HOLD": 2, "BLOCK": 3}


def is_within_guard_band(proposed_action: str, assessment, dataset: Literal["ieee", "paysim"],
                         allow_human_escalation: bool = True, cfg: dict | None = None) -> tuple[bool, str]:
    best = assessment.cost_optimal_action
    if proposed_action == best:
        return True, "matches_cost_optimal"
    if (allow_human_escalation and proposed_action in ("HOLD", "BLOCK")
            and PROTECTION_RANK[proposed_action] > PROTECTION_RANK[best]):
        return True, "human_escalation_permitted"
    c = dataset_cfg(dataset, cfg)
    costs = assessment.expected_cost_by_action
    c_prop, c_best = costs[proposed_action], costs[best]
    if c_prop <= c_best + max(c["guard_band_abs_margin"], c["guard_band_rel_margin"] * c_best):
        return True, "within_cost_margin"
    return False, f"outside_guard_band: proposed={proposed_action} cost={c_prop:.2f} vs optimal={best} cost={c_best:.2f}"
