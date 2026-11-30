"""Reciprocal rank fusion.

Analogy: two librarians each hand you a ranked list. You do not compare their
scores - they are not on the same scale, and a cosine similarity of 0.62 says
nothing about a BM25 score of 14.3. You compare their *positions*: first place
from either list is strong evidence, fifth place is weak. RRF does exactly that.

    score(d) = sum over lists of 1 / (k + rank(d))

with k = 60 from Cormack et al. (2009). k damps the difference between the top
few ranks; that is the whole hyperparameter, and it is reported rather than
tuned on the test queries.
"""

from __future__ import annotations

DEFAULT_K = 60


def reciprocal_rank_fusion(
    rankings: list[list[str]], *, k: int = DEFAULT_K
) -> list[tuple[str, float]]:
    """Fuse ranked id lists into one ranking, best first.

    Ties break on the id so the output is deterministic - a retrieval experiment
    that reorders ties run to run cannot be reproduced.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + position)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def ranks_of(ranking: list[str]) -> dict[str, int]:
    """id -> 1-based rank, for metrics and for explaining a fusion."""
    return {doc_id: position for position, doc_id in enumerate(ranking, start=1)}
