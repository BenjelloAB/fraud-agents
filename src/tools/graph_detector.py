"""graph_detector: deterministic graph evidence tool (M4). No LLM, no free text, never raises:
failures come back as a typed ToolError. Reads precomputed per-snapshot tables, so serving is a
dictionary lookup that cannot see anything newer than the snapshot cutoff.
"""
from __future__ import annotations

from typing import Optional

from pydantic import ValidationError

from src.contracts.schemas import Case, GraphEvidence, ToolError
from src.graph.features import SnapshotTableStore, lookup_entity_graph_features
from src.graph.snapshots import get_snapshot_for_time, load_registry

_REGISTRY: Optional[dict] = None
_STORES: dict[str, SnapshotTableStore] = {}


def _err(kind: str, msg: str, retryable: bool = False) -> ToolError:
    return ToolError(tool="graph_detector", error_type=kind, message=msg[:300], retryable=retryable)


def graph_detector(case: Case, *, registry: Optional[dict] = None, tables=None) -> GraphEvidence | ToolError:
    """Graph evidence for `case` as of its snapshot. `registry`/`tables` are injectable for tests."""
    global _REGISTRY
    try:
        if registry is None:
            if _REGISTRY is None:
                _REGISTRY = load_registry()
            registry = _REGISTRY
        if tables is None:
            tables = _STORES.setdefault(case.dataset, SnapshotTableStore(case.dataset))
        snap = get_snapshot_for_time(case.dataset, case.event_time, registry)
        if case.snapshot_id and case.snapshot_id != snap["snapshot_id"]:
            return _err("snapshot_mismatch",
                        f"case.snapshot_id={case.snapshot_id} but event_time maps to {snap['snapshot_id']}")
        if snap["snapshot_id"] not in tables:
            return _err("snapshot_table_missing", f"no table for {snap['snapshot_id']}; run scripts/run_m4.py")
        f = lookup_entity_graph_features(case.dataset, case.entity_id, case.event_time, registry, tables,
                                         counterparty_id=case.counterparty_id)
        return GraphEvidence(
            entity_id=case.entity_id, entity_is_new=f["entity_is_new"],
            component_id=f["component_id"], component_size=f["component_size"],
            component_fraud_ratio=min(max(f["component_fraud_ratio"], 0.0), 1.0),
            community_id=f["community_id"], community_fraud_rate=min(max(f["community_fraud_rate"], 0.0), 1.0),
            hops_to_known_fraud=f["hops_to_known_fraud"],
            known_fraud_neighbors_1hop=f["known_fraud_neighbors_1hop"],
            known_fraud_neighbors_2hop=f["known_fraud_neighbors_2hop"],
            pagerank=max(f["pagerank"], 0.0), in_degree=f["in_degree"],
            embedding_similarity_to_fraud=min(max(f["embedding_similarity_to_fraud"], -1.0), 1.0),
            suspicious_pattern=f["suspicious_pattern"], snapshot_id=f["snapshot_id"],
            as_of_time=f["cutoff_time"])
    except ValidationError as e:                  # must precede ValueError (it is a subclass)
        return _err("contract_violation", str(e))
    except ValueError as e:                       # e.g. event_time before first snapshot
        return _err("no_snapshot", str(e))
    except (FileNotFoundError, KeyError) as e:
        return _err("artifact_missing", f"{type(e).__name__}: {e}")
    except Exception as e:                        # noqa: BLE001  (tool boundary: never raise)
        return _err("internal_error", f"{type(e).__name__}: {e}", retryable=True)


def format_graph_card(ev: GraphEvidence) -> dict:
    """Prompt-safe card: numbers, booleans and closed enums only (no entity ids, no free text)."""
    return {
        "entity_is_new": ev.entity_is_new,
        "component_size": ev.component_size,
        "component_fraud_ratio": round(ev.component_fraud_ratio, 3),
        "community_fraud_rate": round(ev.community_fraud_rate, 3),
        "hops_to_known_fraud": ev.hops_to_known_fraud,
        "known_fraud_neighbors_1hop": ev.known_fraud_neighbors_1hop,
        "known_fraud_neighbors_2hop": ev.known_fraud_neighbors_2hop,
        "pagerank": round(ev.pagerank, 4),
        "in_degree": ev.in_degree,
        "embedding_similarity_to_fraud": None if ev.embedding_similarity_to_fraud is None
        else round(ev.embedding_similarity_to_fraud, 3),
        "suspicious_pattern": ev.suspicious_pattern,
        "snapshot_id": ev.snapshot_id,
        "as_of_time": ev.as_of_time,
    }
