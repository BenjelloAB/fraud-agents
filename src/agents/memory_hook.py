"""M8-Part2 : adaptateur qui branche retrieve_similar_cases dans le superviseur (memory_fn).

La carte retournée informe l'Arbiter (prudence, explication) ; is_within_guard_band reste
appliqué par le code de l'Arbiter et empêche toute action hors bande.
"""
from __future__ import annotations

from typing import Callable

from src.contracts.schemas import Case, SimilarCasesCard
from src.memory.retrieval import retrieve_similar_cases

VALID_MODES = ("feature_knn", "graph_neighborhood", "hybrid")


def make_memory_step_fn(store, retriever_mode: str = "hybrid", k: int = 3) -> Callable:
    """Retourne (case, behavior, graph) -> SimilarCasesCard. Ne lève jamais : carte vide en cas d'erreur."""
    if retriever_mode not in VALID_MODES:
        raise ValueError(f"retriever_mode must be one of {VALID_MODES}")

    def memory_step(case: Case, behavior=None, graph=None) -> SimilarCasesCard:
        as_of = int(case.event_time)       # seuls les cas étiquetés avec label_time <= as_of sont visibles
        try:
            return retrieve_similar_cases(case, as_of_time=as_of, store=store, behavior=behavior,
                                          graph=graph, k=k, mode=retriever_mode)
        except Exception:  # noqa: BLE001  (la mémoire est facultative : jamais bloquante)
            return SimilarCasesCard(as_of_time=as_of, retriever=retriever_mode, items=[])

    return memory_step
