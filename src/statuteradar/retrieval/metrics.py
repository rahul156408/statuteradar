"""Retrieval metrics, implemented so the definitions are auditable.

Relevance is binary: a chunk is either one of the gold provisions for the query
or it is not. With 25 queries and 1-3 gold chunks each, graded relevance would be
false precision.

* **Recall@k** - did at least one gold chunk appear in the top k? Reported as
  "hit rate at k" in the report, because with multiple gold chunks per query the
  more informative number is how often the retriever found *any* right answer.
  Both are computed; the report states which it quotes.
* **MRR@k** - 1 / rank of the first gold chunk, 0 if none in the top k.
* **nDCG@k** - binary-gain discounted cumulative gain over the ranked list,
  normalised by the ideal ordering. Rewards putting gold chunks early rather
  than merely somewhere in the window.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence


def hit_at_k(ranked: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    return 1.0 if any(doc in gold_set for doc in ranked[:k]) else 0.0


def recall_at_k(ranked: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    found = len(gold_set.intersection(ranked[:k]))
    return found / len(gold_set)


def reciprocal_rank_at_k(ranked: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    for position, doc in enumerate(ranked[:k], start=1):
        if doc in gold_set:
            return 1.0 / position
    return 0.0


def ndcg_at_k(ranked: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    dcg = 0.0
    for position, doc in enumerate(ranked[:k], start=1):
        if doc in gold_set:
            dcg += 1.0 / math.log2(position + 1)
    ideal = sum(
        1.0 / math.log2(position + 1)
        for position in range(1, min(len(gold_set), k) + 1)
    )
    return dcg / ideal if ideal else 0.0


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def bootstrap_ci(
    values: Sequence[float], *, iterations: int = 2000, seed: int = 13
) -> tuple[float, float]:
    """95% percentile bootstrap interval.

    With n=25 the interval is wide. Quoting one decimal place without an interval
    is how a small-sample retrieval table overstates itself.
    """
    import random

    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(iterations):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    low = means[int(0.025 * iterations)]
    high = means[int(0.975 * iterations) - 1]
    return (low, high)
