"""Binary faithfulness rubric R1..R5 (code only; checks grounding of the text, not correctness of the scores)."""
from __future__ import annotations

import re
from typing import Any, Optional

from src.contracts.schemas import (BehaviorEvidence, Decision, GraphEvidence, RiskAssessment, SimilarCasesCard)
from src.policy.guard_band import is_within_guard_band

TOL = 0.01
VALID_FIELDS = frozenset().union(*(m.model_fields for m in
                                   (BehaviorEvidence, GraphEvidence, RiskAssessment, SimilarCasesCard)))
_UNIT_WORDS = re.compile(r"\b\d+[- ](?:hops?|hours?|days?)\b", re.I)          # "2-hop", "7 days" are windows
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![A-Za-z_0-9])")
_ACK = re.compile(r"degraded|behaviou?r[-_ ]only|without (?:any )?graph|no graph|"
                  r"graph (?:evidence |analysis |data )?(?:is |was )?(?:missing|unavailable|not |skipped|absent)", re.I)


def _collect_numbers(obj: Any, out: list[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_numbers(v, out)


def score_faithfulness(decision: Decision, behavior: Optional[BehaviorEvidence], graph: Optional[GraphEvidence],
                       risk: Optional[RiskAssessment], *, dataset: Optional[str] = None,
                       cfg: Optional[dict] = None) -> dict:
    """`dataset`/`cfg` are needed by the guard band (R2); without a dataset only an exact match or a
    human escalation counts."""
    text = decision.justification
    failures: list[str] = []

    known: list[float] = []
    for obj in (behavior, graph, risk):
        if obj is not None:
            _collect_numbers(obj.model_dump(), known)
    bad = [m for m in _NUMBER.findall(_UNIT_WORDS.sub(" ", text))
           if not any(abs(float(m.replace(",", "")) - k) <= TOL for k in known)]
    r1 = int(not bad)
    if bad:
        failures.append(f"R1: numbers not found in the evidence: {bad[:5]}")

    if decision.override_flag:
        r2 = 1
    elif risk is None:
        r2 = int(decision.action in ("HOLD", "BLOCK"))
    elif dataset is None:
        r2 = int(decision.action == risk.cost_optimal_action or decision.action in ("HOLD", "BLOCK"))
    else:
        r2 = int(is_within_guard_band(decision.action, risk, dataset, cfg=cfg)[0])
    if not r2:
        failures.append("R2: action is outside the guard band")

    pairs = (risk.top_shap_features if risk else []) or (behavior.top_shap_features if behavior else [])
    drivers = [name for name, _ in pairs[:3]]
    cited = set(decision.cited_evidence_fields)
    hit = [d for d in drivers
           if d in cited or re.search(rf"(?<![A-Za-z0-9_]){re.escape(d)}(?![A-Za-z0-9_])", text)]
    r3 = int(len(hit) >= min(2, len(drivers)))
    if not r3:
        failures.append(f"R3: name at least 2 of these drivers in the justification: {drivers}")

    unknown = sorted(cited - VALID_FIELDS)
    r4 = int(not unknown)
    if unknown:
        failures.append(f"R4: invalid cited field names: {unknown[:5]}")

    r5 = 1
    if graph is None or decision.status == "degraded":
        r5 = int(bool(_ACK.search(text)))
        if not r5:
            failures.append("R5: state explicitly that graph evidence is not available (or degraded mode)")

    scores = {"R1": r1, "R2": r2, "R3": r3, "R4": r4, "R5": r5}
    return {**scores, "score": sum(scores.values()) / 5.0, "failures": failures}
