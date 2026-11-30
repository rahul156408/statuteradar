"""Phase 6 - evaluation: scoring the engine, not the model."""

from statuteradar.eval.scorer import (
    CaseScore,
    EvalResult,
    SplitScore,
    blocked_reasons,
    score_case,
    score_cases,
)

__all__ = [
    "CaseScore",
    "EvalResult",
    "SplitScore",
    "blocked_reasons",
    "score_case",
    "score_cases",
]
