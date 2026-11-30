"""Metrics and fusion: the arithmetic the ablation report depends on.

These are pure functions, so they are tested exactly rather than approximately -
a metric that is quietly wrong turns a null result into a claimed improvement.
"""

from __future__ import annotations

import pytest

from statuteradar.retrieval import metrics
from statuteradar.retrieval.fusion import reciprocal_rank_fusion, ranks_of

GOLD = ["a", "b"]


def test_hit_and_recall_are_different_questions():
    ranked = ["x", "a", "y"]
    assert metrics.hit_at_k(ranked, GOLD, 5) == 1.0
    assert metrics.recall_at_k(ranked, GOLD, 5) == 0.5  # found a, not b


def test_rank_cut_off_is_respected():
    ranked = ["x", "y", "z", "a"]
    assert metrics.hit_at_k(ranked, GOLD, 3) == 0.0
    assert metrics.hit_at_k(ranked, GOLD, 4) == 1.0
    assert metrics.reciprocal_rank_at_k(ranked, GOLD, 3) == 0.0
    assert metrics.reciprocal_rank_at_k(ranked, GOLD, 4) == pytest.approx(0.25)


def test_mrr_uses_the_first_relevant_chunk_only():
    assert metrics.reciprocal_rank_at_k(["x", "b", "a"], GOLD, 10) == pytest.approx(0.5)


def test_ndcg_is_one_for_a_perfect_ranking():
    assert metrics.ndcg_at_k(["a", "b", "x"], GOLD, 10) == pytest.approx(1.0)


def test_ndcg_rewards_earlier_gold():
    early = metrics.ndcg_at_k(["a", "x", "b"], GOLD, 10)
    late = metrics.ndcg_at_k(["x", "y", "a", "b"], GOLD, 10)
    assert early > late


def test_empty_gold_is_zero_not_an_error():
    assert metrics.recall_at_k(["a"], [], 5) == 0.0
    assert metrics.ndcg_at_k(["a"], [], 5) == 0.0


def test_rrf_promotes_documents_that_both_lists_agree_on():
    dense = ["a", "b", "c"]
    lexical = ["c", "d", "a"]
    fused = [doc for doc, _ in reciprocal_rank_fusion([dense, lexical])]
    # "a" is 1st and 3rd, "c" is 3rd and 1st - they must beat the singletons.
    assert set(fused[:2]) == {"a", "c"}


def test_rrf_is_deterministic_on_ties():
    first = reciprocal_rank_fusion([["b", "a"], ["a", "b"]])
    second = reciprocal_rank_fusion([["b", "a"], ["a", "b"]])
    assert first == second
    assert [doc for doc, _ in first] == ["a", "b"]  # id breaks the tie


def test_rrf_scores_fall_with_rank():
    fused = reciprocal_rank_fusion([["a", "b", "c"]])
    scores = [score for _, score in fused]
    assert scores == sorted(scores, reverse=True)


def test_ranks_of_is_one_based():
    assert ranks_of(["a", "b"]) == {"a": 1, "b": 2}


def test_bootstrap_interval_brackets_the_mean():
    values = [1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0]
    low, high = metrics.bootstrap_ci(values, iterations=500)
    mean = metrics.mean(values)
    assert low <= mean <= high
