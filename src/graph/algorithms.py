"""Graph algorithms per snapshot (M4): WCC, Louvain, PageRank, FastRP, guilt-by-association,
deterministic pattern rules. Dual backend:
  * backend="networkx" (default): scipy + networkx, runs anywhere (Colab/CI), deterministic.
  * backend="gds": same graphs pushed to Neo4j GDS via gds.graph.construct (UNTESTED here:
    no Neo4j was available when this was written; run parity before trusting it).
Labels never enter FastRP; similarity uses the centroid of known-fraud entities of the SAME snapshot.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Optional

import numpy as np
import pandas as pd
import scipy.sparse as sp
import scipy.sparse.csgraph as csg

from src.graph.projections import SnapshotGraph, _pattern

TABLE_COLS = ["component_id", "component_size", "component_fraud_ratio", "community_id",
              "community_fraud_rate", "pagerank", "in_degree", "account_lifetime",
              "embedding_similarity_to_fraud", "known_fraud_neighbors_1hop",
              "known_fraud_neighbors_2hop", "hops_to_known_fraud", "suspicious_pattern"]


@dataclass
class M4Params:
    caps: dict = field(default_factory=lambda: {"device": 100, "email": 500, "addr": 200})
    ring_min_entities: int = 3
    ring_min_fraud_ratio: float = 0.25
    chain_max_delay_steps: int = 24
    chain_min_amount_ratio: float = 0.70
    hub_min_in_degree: int = 15
    fastrp_dim: int = 64
    fastrp_weights: tuple = (0.0, 1.0, 0.7, 0.4)
    gds_concurrency: int = 2
    # optional graph.yaml section `m4:` (not in the 3A file; defaults are ASSUMPTIONS)
    louvain_min_component: int = 3        # smaller components: community := component
    louvain_max_nodes: int = 400_000      # above this Louvain is skipped (community := component)
    fastrp_min_component: int = 3         # smaller components: similarity := 0.0
    pagerank_damping: float = 0.85
    seed: int = 42


def load_m4_params(graph_cfg: Optional[dict] = None, seed: int = 42) -> M4Params:
    if graph_cfg is None:
        from src.graph.schema import load_graph_config
        graph_cfg = load_graph_config()
    caps_yaml = graph_cfg["ieee_cis"]["supernode_max_degree"]
    h, g, o = graph_cfg["heuristics"], graph_cfg["gds"], graph_cfg.get("m4", {})
    return M4Params(
        caps={"device": caps_yaml["Device"], "email": caps_yaml["EmailDomain"], "addr": caps_yaml["Address"]},
        ring_min_entities=h["shared_device_ring"]["min_entities"],
        ring_min_fraud_ratio=h["shared_device_ring"]["min_known_fraud_ratio"],
        chain_max_delay_steps=h["mule_chain"]["max_delay_steps"],
        chain_min_amount_ratio=h["mule_chain"]["min_amount_ratio"],
        hub_min_in_degree=h["hub"]["min_in_degree"], fastrp_dim=g["fastrp_dim"],
        fastrp_weights=tuple(g["fastrp_iteration_weights"]), gds_concurrency=g["concurrency"],
        seed=seed, **{k: v for k, v in o.items() if k in M4Params.__dataclass_fields__})


# ------------------------------------------------------------------ NetworkX/scipy backend
def wcc(und: sp.csr_matrix) -> np.ndarray:
    return csg.connected_components(und, directed=False)[1]


def pagerank(adj: sp.csr_matrix, damping=0.85, tol=1e-7, max_iter=60) -> np.ndarray:
    """Power iteration; dangling mass redistributed uniformly. Scaled by n (mean score = 1) so
    values are comparable between snapshots of different size."""
    n = adj.shape[0]
    if n == 0:
        return np.zeros(0)
    out = np.asarray(adj.sum(axis=1)).ravel()
    inv = np.divide(1.0, out, out=np.zeros(n), where=out > 0)
    PT = (sp.diags(inv) @ adj).T.tocsr()
    dang = out == 0
    r = np.full(n, 1.0 / n)
    for _ in range(max_iter):
        new = damping * (PT @ r + r[dang].sum() / n) + (1 - damping) / n
        done = np.abs(new - r).sum() < tol
        r = new
        if done:
            break
    return r * n


def louvain(und: sp.csr_matrix, comp: np.ndarray, p: M4Params):
    """Louvain on components with >= louvain_min_component nodes. Returns (labels, modularity, skipped).
    Nodes of smaller components get community = their component (a trivially exact partition)."""
    import networkx as nx
    n = und.shape[0]
    csize = np.bincount(comp) if n else np.zeros(0, int)
    elig = np.flatnonzero(csize[comp] >= p.louvain_min_component) if n else np.array([], int)
    labels = comp.astype(np.int64).copy()
    if elig.size == 0:
        return labels, None, False
    if elig.size > p.louvain_max_nodes:
        return labels, None, True
    sub = sp.triu(und[elig][:, elig], k=1).tocoo()
    G = nx.Graph()
    G.add_nodes_from(range(elig.size))
    G.add_edges_from(zip(sub.row.tolist(), sub.col.tolist()))
    parts = nx.community.louvain_communities(G, seed=p.seed)
    mod = float(nx.community.modularity(G, parts))
    sub_lab = np.empty(elig.size, np.int64)
    for k, s in enumerate(sorted(parts, key=lambda s: min(s))):
        sub_lab[list(s)] = k
    labels = comp.astype(np.int64) + len(parts)          # disjoint id space for small components
    labels[elig] = sub_lab
    return labels, mod, False


def _l2(E):
    nrm = np.linalg.norm(E, axis=1, keepdims=True)
    nrm[nrm == 0] = 1.0
    return E / nrm


def fastrp_numpy(und: sp.csr_matrix, dim: int, weights, seed: int) -> np.ndarray:
    """Label-free FastRP (Gaussian random init, GDS-style: iteration i weight = weights[i-1])."""
    n = und.shape[0]
    rng = np.random.default_rng(seed)
    E = rng.standard_normal((n, dim), dtype=np.float32)
    deg = np.asarray(und.sum(axis=1)).ravel()
    inv = np.divide(1.0, deg, out=np.zeros(n), where=deg > 0).astype(np.float32)
    P = (sp.diags(inv) @ und.astype(np.float32)).tocsr()
    acc = np.zeros((n, dim), np.float32)
    for w in weights:
        E = P @ E
        if w:
            acc += np.float32(w) * _l2(E)
    return _l2(acc)


def centroid_similarity(emb: np.ndarray, fraud: np.ndarray) -> np.ndarray:
    """Cosine similarity to the centroid of known-fraud embeddings of the same snapshot (0.0 if none)."""
    if emb.shape[0] == 0 or not fraud.any():
        return np.zeros(emb.shape[0])
    c = emb[fraud].mean(axis=0)
    nc = np.linalg.norm(c)
    if nc == 0:
        return np.zeros(emb.shape[0])
    return np.clip(_l2(emb) @ (c / nc), -1.0, 1.0)


def embedding_similarity(sg: SnapshotGraph, comp: np.ndarray, p: M4Params, emb_fn=None) -> np.ndarray:
    n_ent = sg.n_entity
    csize = np.bincount(comp) if len(comp) else np.zeros(0, int)
    idx = np.flatnonzero(csize[comp] >= p.fastrp_min_component)
    sims = np.zeros(n_ent)
    if idx.size == 0:
        return sims
    sub = sg.und[idx][:, idx]
    emb = (emb_fn or (lambda u: fastrp_numpy(u, p.fastrp_dim, p.fastrp_weights, p.seed)))(sub)
    is_ent = idx < n_ent
    ent_pos = idx[is_ent]
    fraud = sg.known_fraud[ent_pos]
    sims[ent_pos] = centroid_similarity(emb[is_ent], fraud)
    return sims


def _drop_self(M: sp.spmatrix, fidx: np.ndarray) -> sp.csr_matrix:
    c = sp.coo_matrix(M)
    keep = c.row != fidx[c.col]
    return _pattern(sp.coo_matrix((c.data[keep], (c.row[keep], c.col[keep])), shape=c.shape))


def guilt_by_association(A: sp.csr_matrix, fraud: np.ndarray):
    """Entity-level neighbours (A: 0/1, zero diagonal). Returns (k1, k2, hops):
    k1 = distinct known-fraud entities at distance 1; k2 = distinct within <= 2 hops (cumulative);
    hops = shortest distance (1..3) to a known-fraud entity other than self, NaN if none within 3."""
    n = A.shape[0]
    k1, k2 = np.zeros(n, np.int64), np.zeros(n, np.int64)
    hops = np.full(n, np.nan)
    fidx = np.flatnonzero(fraud)
    if n == 0 or fidx.size == 0:
        return k1, k2, hops
    Af = A[:, fidx].tocsr()
    A2f = _drop_self(A @ Af, fidx)
    A3f = _drop_self(A @ (A @ Af), fidx)
    lvl2 = _pattern(Af + A2f)
    k1 = np.diff(Af.indptr).astype(np.int64)
    k2 = np.diff(lvl2.indptr).astype(np.int64)
    h1, h2, h3 = (np.diff(m.indptr) > 0 for m in (Af, A2f, A3f))
    hops[h3] = 3
    hops[h2] = 2
    hops[h1] = 1
    return k1, k2, hops


def assign_patterns(sg: SnapshotGraph, comp_size, comp_ratio, in_deg, p: M4Params) -> np.ndarray:
    pat = np.full(sg.n_entity, "none", dtype=object)
    pat[in_deg >= p.hub_min_in_degree] = "hub"
    if sg.dataset == "ieee":
        pat[(comp_size >= p.ring_min_entities) & (comp_ratio >= p.ring_min_fraud_ratio)] = "shared_device_ring"
    else:
        pat[sg.chain_flag] = "mule_chain"
    return pat


# ------------------------------------------------------------------ GDS backend (untested)
def _gds_arrays(sg: SnapshotGraph, p: M4Params, gds):
    """Push the snapshot to GDS via gds.graph.construct and read WCC/Louvain/PageRank/FastRP back."""
    n = sg.und.shape[0]
    nodes = pd.DataFrame({"nodeId": np.arange(n)})
    u = sg.und.tocoo()
    und_rel = pd.DataFrame({"sourceNodeId": u.row, "targetNodeId": u.col})   # both directions present
    G = gds.graph.construct(f"m4_{sg.dataset}_{sg.cutoff}", nodes, und_rel)
    try:
        comp = gds.wcc.stream(G).sort_values("nodeId")["componentId"].to_numpy()
        comm = gds.louvain.stream(G).sort_values("nodeId")["communityId"].to_numpy()
        if sg.directed is not None:
            d = sg.directed.tocoo()
            Gd = gds.graph.construct(f"m4d_{sg.cutoff}", nodes, pd.DataFrame({"sourceNodeId": d.row, "targetNodeId": d.col}))
            pr = gds.pageRank.stream(Gd).sort_values("nodeId")["score"].to_numpy(); Gd.drop()
        else:
            pr = gds.pageRank.stream(G).sort_values("nodeId")["score"].to_numpy()
        emb = np.vstack(gds.fastRP.stream(G, embeddingDimension=p.fastrp_dim,
                                          iterationWeights=list(p.fastrp_weights), randomSeed=p.seed,
                                          concurrency=1).sort_values("nodeId")["embedding"].to_numpy())
    finally:
        G.drop()
    return comp, comm, pr, emb.astype(np.float32)


# ------------------------------------------------------------------ per-snapshot table
def compute_snapshot_table(sg: SnapshotGraph, snapshot_id: str, p: M4Params,
                           backend: str = "networkx", gds=None) -> tuple[pd.DataFrame, dict]:
    n_ent = sg.n_entity
    N = sg.und.shape[0]
    if backend == "gds":
        comp, comm, pr_all, emb_all = _gds_arrays(sg, p, gds)
        mod, skipped = None, False
        emb_fn = None
    else:
        comp = wcc(sg.und) if N else np.zeros(0, int)
        comm, mod, skipped = louvain(sg.und, comp, p) if N else (np.zeros(0, np.int64), None, False)
        pr_all = pagerank(sg.directed if sg.directed is not None else sg.und, p.pagerank_damping)
    fraud = sg.known_fraud
    ncomp = (comp.max() + 1) if N else 0
    ent_comp, ent_comm = comp[:n_ent], comm[:n_ent]
    comp_size = np.bincount(ent_comp, minlength=ncomp)[ent_comp] if n_ent else np.zeros(0, int)
    comp_fraud = np.bincount(ent_comp, weights=fraud, minlength=ncomp)[ent_comp] if n_ent else np.zeros(0)
    ncomm = (comm.max() + 1) if N else 0
    comm_size = np.bincount(ent_comm, minlength=ncomm)[ent_comm] if n_ent else np.zeros(0, int)
    comm_fraud = np.bincount(ent_comm, weights=fraud, minlength=ncomm)[ent_comm] if n_ent else np.zeros(0)
    ratio = comp_fraud / np.maximum(comp_size, 1)
    if backend == "gds":
        sims = np.zeros(n_ent)
        csize = np.bincount(comp)
        ok = np.flatnonzero((csize[comp] >= p.fastrp_min_component) & (np.arange(N) < n_ent))
        if ok.size:
            sims[ok] = centroid_similarity(emb_all[ok], fraud[ok])
    else:
        sims = embedding_similarity(sg, comp, p)
    k1, k2, hops = guilt_by_association(sg.entity_adj, fraud)
    pat = assign_patterns(sg, comp_size, ratio, sg.in_degree, p)
    sid = snapshot_id
    tab = pd.DataFrame({
        "component_id": np.char.add(f"{sid}_C", ent_comp.astype(str)).astype(object),
        "component_size": comp_size.astype(np.int64), "component_fraud_ratio": ratio,
        "community_id": np.char.add(f"{sid}_M", ent_comm.astype(str)).astype(object),
        "community_fraud_rate": comm_fraud / np.maximum(comm_size, 1),
        "pagerank": pr_all[:n_ent], "in_degree": sg.in_degree,
        "account_lifetime": (sg.cutoff - sg.first_seen).astype(float),
        "embedding_similarity_to_fraud": sims, "known_fraud_neighbors_1hop": k1,
        "known_fraud_neighbors_2hop": k2, "hops_to_known_fraud": hops, "suspicious_pattern": pat},
        index=pd.Index(sg.node_ids[:n_ent], name="entity_id"))[TABLE_COLS]
    meta = {"snapshot_id": sid, "cutoff_time": sg.cutoff, "n_entities": int(n_ent), "n_nodes": int(N),
            "n_known_fraud": int(fraud.sum()), "n_components": int(ncomp), "modularity": mod,
            "louvain_skipped": bool(skipped), "backend": backend,
            "pattern_counts": pd.Series(pat).value_counts().to_dict(), **sg.meta}
    return tab, meta


def iter_snapshot_tables(projector, registry_ds: dict, dataset_key: str, p: M4Params,
                         backend: str = "networkx", gds=None) -> Iterator[tuple[dict, pd.DataFrame, dict]]:
    """Yield (snapshot_dict, table, meta) for every snapshot in the registry entry."""
    for snap in registry_ds["snapshots"]:
        sg = projector.snapshot(snap["cutoff_time"])
        tab, meta = compute_snapshot_table(sg, snap["snapshot_id"], p, backend, gds)
        yield snap, tab, meta
