"""risk_evaluator tool (M5-Part2): calibrated fusion probability -> deterministic cost-optimal action.

Feature lookup (offline replay): base (M1) + behavioral (M2) columns are fetched by `case.transaction_id` from a
`FeatureStore` built with the SAME loaders as training (`src.models.fusion.load_base_frame / load_behavior_table`),
so train and serve share one code path. They are NOT rebuilt from the Evidence objects. Graph columns come from the
`GraphEvidence` passed in (mapping below); `graph=None` -> all graph columns NaN + graph_available=0, which is exactly
the state the model was trained on for masked rows.

Evidence -> feature mapping (g_account_lifetime is NOT used; GraphEvidence has no such field):
  entity_is_new->g_entity_is_new(0/1), component_size, component_fraud_ratio, community_fraud_rate,
  known_fraud_neighbors_1hop/2hop, hops_to_known_fraud (None->NaN), pagerank, in_degree,
  embedding_similarity_to_fraud (None->0.0 = M4's neutral fill), suspicious_pattern (fixed categories).
component_id / community_id are never features.
PaySim: graph rows exist only for TRANSFER / CASH_OUT; for other types graph columns stay NaN and graph_available=0
even if a GraphEvidence is supplied (mode is still reported as "full" because evidence was provided).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pydantic import ValidationError

from src.contracts.schemas import ACTIONS, BehaviorEvidence, Case, GraphEvidence, RiskAssessment, ToolError
from src.models.fusion import (FAMILIES, GRAPH_AVAIL, GRAPH_COLS, PAYSIM_GRAPH_TYPES, ROOT, VARIANTS, FusionBundle,
                               assemble_store_frame, family_sums, load_bundle, top_k)
from src.policy.cost_matrix import decide_cost_optimal, load_cost_config

TOOL = "risk_evaluator"
TOP_K = 5


# ------------------------------------------------------------------------------------- feature store
class FeatureStore:
    """Deterministic row lookup of base + behavioral features by transaction id."""

    def __init__(self, dataset: str, root: Path = ROOT, frame: pd.DataFrame | None = None):
        self.dataset = dataset
        self.root = Path(root)
        self._frame = frame

    @property
    def frame(self) -> pd.DataFrame:
        if self._frame is None:                      # lazy, cached per store
            self._frame = assemble_store_frame(self.dataset, self.root)
        return self._frame

    def row(self, transaction_id: str) -> pd.DataFrame:
        idx = self.frame.index
        key: Any = transaction_id
        if pd.api.types.is_integer_dtype(idx):
            try:
                key = int(transaction_id)
            except (TypeError, ValueError):
                raise KeyError(transaction_id)
        if key not in idx:
            raise KeyError(transaction_id)
        return self.frame.loc[[key]]


class Runtime:
    """Holds loaded model bundles and feature stores (injectable for tests / replay)."""

    def __init__(self, root: Path = ROOT, bundles: dict[str, FusionBundle] | None = None,
                 stores: dict[str, FeatureStore] | None = None):
        self.root = Path(root)
        self._bundles = dict(bundles or {})
        self._stores = dict(stores or {})

    def bundle(self, tag: str) -> FusionBundle:
        if tag not in self._bundles:
            self._bundles[tag] = load_bundle(self.root / "models" / VARIANTS[tag]["dir"])
        return self._bundles[tag]

    def store(self, dataset: str) -> FeatureStore:
        if dataset not in self._stores:
            self._stores[dataset] = FeatureStore(dataset, self.root)
        return self._stores[dataset]


_DEFAULT: Runtime | None = None


def get_runtime() -> Runtime:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = Runtime(ROOT)
    return _DEFAULT


def set_runtime(rt: Runtime | None) -> None:
    global _DEFAULT
    _DEFAULT = rt


def variant_tag(dataset: str, use_balances: bool) -> str:
    if dataset == "ieee":
        return "ieee"
    return "paysim_with_bal" if use_balances else "paysim_no_bal"


# ------------------------------------------------------------------------------ evidence -> features
def graph_evidence_to_features(g: GraphEvidence) -> dict[str, Any]:
    h = g.hops_to_known_fraud
    e = g.embedding_similarity_to_fraud
    feats = {
        "g_entity_is_new": int(g.entity_is_new),
        "g_component_size": g.component_size,
        "g_component_fraud_ratio": g.component_fraud_ratio,
        "g_community_fraud_rate": g.community_fraud_rate,
        "g_known_fraud_neighbors_1hop": g.known_fraud_neighbors_1hop,
        "g_known_fraud_neighbors_2hop": g.known_fraud_neighbors_2hop,
        "g_hops_to_known_fraud": np.nan if h is None else float(h),
        "g_pagerank": g.pagerank,
        "g_in_degree": g.in_degree,
        "g_embedding_similarity_to_fraud": 0.0 if e is None else float(e),
        "g_suspicious_pattern": g.suspicious_pattern,
    }
    assert set(feats) == set(GRAPH_COLS), "graph mapping out of sync with GRAPH_COLS"
    return feats


def assemble_row(base_row: pd.DataFrame, bundle: FusionBundle, graph: GraphEvidence | None,
                 use_graph: bool) -> pd.DataFrame:
    """One model-input row: base+behavior from the store, graph from evidence (or masked)."""
    row = base_row.reindex(columns=bundle.cols).copy()
    for c in GRAPH_COLS:
        row[c] = np.nan
    row[GRAPH_AVAIL] = 0
    if use_graph and graph is not None:
        for c, v in graph_evidence_to_features(graph).items():
            row[c] = v
        row[GRAPH_AVAIL] = 1
    return row


# ------------------------------------------------------------------------------------------- tool
def _err(error_type: str, message: str, retryable: bool = False) -> ToolError:
    return ToolError(tool=TOOL, error_type=error_type, message=message, retryable=retryable)


def risk_evaluator(case: Case, behavior: BehaviorEvidence, graph: GraphEvidence | None = None,
                   use_balances: bool = False, *, runtime: Runtime | None = None) -> RiskAssessment | ToolError:
    """Calibrated p_fraud + deterministic cost-optimal action. Never raises: failures come back as ToolError."""
    try:
        if behavior.entity_id != case.entity_id:
            return _err("validation_error", "behavior.entity_id does not match case.entity_id")
        if behavior.as_of_time > case.event_time:
            return _err("temporal_leak", "behavior evidence is newer than the case event_time")
        if graph is not None:
            if graph.entity_id != case.entity_id:
                return _err("validation_error", "graph.entity_id does not match case.entity_id")
            if graph.as_of_time > case.event_time:
                return _err("temporal_leak", "graph evidence is newer than the case event_time")

        rt = runtime or get_runtime()
        tag = variant_tag(case.dataset, use_balances)
        mode = "full" if graph is not None else "behavior_only"
        try:
            bundle = rt.bundle(tag)
        except (FileNotFoundError, OSError) as e:
            return _err("model_unavailable", f"fusion model '{tag}' not found: {e}")
        try:
            base_row = rt.store(case.dataset).row(case.transaction_id)
        except KeyError:
            return _err("feature_lookup_miss", f"transaction_id {case.transaction_id!r} not in feature store")

        use_graph = graph is not None
        if case.dataset == "paysim" and use_graph:
            t = base_row["type"].iloc[0] if "type" in base_row.columns else (base_row.get("_type", pd.Series([None])).iloc[0])
            use_graph = t in PAYSIM_GRAPH_TYPES

        X = bundle.build_X(assemble_row(base_row, bundle, graph, use_graph))
        p = float(np.clip(bundle.calibrated(X, mode)[0], 0.0, 1.0))
        if not np.isfinite(p):
            return _err("model_error", "non-finite probability")
        contrib = bundle.contribs(X)
        fam = family_sums(contrib, bundle.cols, bundle.families)
        costs, best, margin = decide_cost_optimal(p, case.amount, case.dataset)
        return RiskAssessment(
            p_fraud=p, mode=mode, expected_cost_by_action=costs, cost_optimal_action=best,
            cost_margin_to_second_best=margin, top_shap_features=top_k(contrib[0], bundle.cols, TOP_K),
            shap_by_family={f: float(fam[f][0]) for f in FAMILIES}, model_version=bundle.model_version,
            cost_matrix_version=str(load_cost_config().get("version", "v1")))
    except ValidationError as e:
        return _err("validation_error", str(e)[:300])
    except Exception as e:                                            # tool contract: never raise
        return _err("internal_error", f"{type(e).__name__}: {e}"[:300])


def format_risk_card(assessment: RiskAssessment) -> dict:
    """Deterministic, JSON-safe summary for the Arbiter (pure function of the assessment)."""
    costs = assessment.expected_cost_by_action
    ranking = sorted(ACTIONS, key=lambda a: (costs[a], ACTIONS.index(a)))
    return {
        "p_fraud": round(assessment.p_fraud, 4),
        "mode": assessment.mode,
        "graph_used": assessment.mode == "full",
        "cost_optimal_action": assessment.cost_optimal_action,
        "second_best_action": ranking[1],
        "cost_margin_to_second_best": round(assessment.cost_margin_to_second_best, 2),
        "expected_cost_by_action": {a: round(costs[a], 2) for a in ACTIONS},
        "action_ranking": ranking,
        "top_shap_features": [{"feature": f, "shap": round(v, 4)} for f, v in assessment.top_shap_features],
        "shap_by_family": {f: round(assessment.shap_by_family.get(f, 0.0), 4) for f in FAMILIES},
        "model_version": assessment.model_version,
        "cost_matrix_version": assessment.cost_matrix_version,
    }
