"""Tests for the B1 baseline helpers - no model calls, only the plumbing.

The baseline only means something if it is scored by the same rules as the engine
and if a skipped answer stays a miss. These tests pin both.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.eval.baseline import (  # noqa: E402
    CandidatePair,
    build_user_prompt,
    candidate_pairs,
    findings_from_answer,
)
from statuteradar.schemas import GoldenCase, Label, LawCode  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load_case(index: int = 0) -> GoldenCase:
    lines = [
        line
        for line in (ROOT / "data" / "golden" / "cases.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    return GoldenCase.model_validate(json.loads(lines[index]))


def pair() -> CandidatePair:
    return CandidatePair(
        key="GDPR|DPDP_RULES",
        law_a=LawCode.GDPR,
        citation_a="GDPR Art. 17(1)(a)",
        chunk_a="gdpr:art_17_1_a",
        text_a="the personal data are no longer necessary in relation to the purposes",
        law_b=LawCode.DPDP_RULES,
        citation_b="DPDP Rules 2025, r. 8(3)",
        chunk_b="dpdp_rules:r_8_3",
        text_b="shall retain such personal data for a minimum period of one year",
    )


def test_prompt_lists_every_pair_key_and_the_declared_retention():
    case = load_case()
    prompt = build_user_prompt(case, [pair()])
    assert "GDPR|DPDP_RULES" in prompt
    assert "exactly 1 pairs" in prompt
    assert "days" in prompt  # the profile's own numbers are in the prompt
    assert "r. 8(3)" in prompt


def test_a_label_becomes_a_finding_on_the_pair_it_names():
    case = load_case()
    findings, problems = findings_from_answer(
        {
            "judgements": [
                {"pair": "GDPR|DPDP_RULES", "label": "CONFLICT", "reason": "180 < 365"}
            ]
        },
        [pair()],
        case,
    )
    assert problems == []
    assert len(findings) == 1
    assert findings[0].label is Label.CONFLICT
    assert {p.law for p in findings[0].provisions} == {LawCode.GDPR, LawCode.DPDP_RULES}
    assert findings[0].proof[0].kind == "verdict"
    assert "no interval" in findings[0].proof[0].statement


def test_a_skipped_pair_produces_no_finding_and_is_reported():
    """An unanswered pair must not become a verdict; silence is scored as a miss."""
    case = load_case()
    findings, problems = findings_from_answer(
        {
            "judgements": [
                {"pair": "GDPR|OTHER", "label": "CONFLICT", "reason": "invented"}
            ]
        },
        [pair()],
        case,
    )
    assert findings == []
    assert any("unknown pair" in problem for problem in problems)


def test_invalid_labels_are_rejected_not_coerced():
    case = load_case()
    findings, problems = findings_from_answer(
        {"judgements": [{"pair": "GDPR|DPDP_RULES", "label": "MAYBE", "reason": "?"}]},
        [pair()],
        case,
    )
    assert findings == []
    assert any("no valid label" in problem for problem in problems)


def test_candidate_pairs_pair_each_law_combination_once():
    case = load_case()
    predicates = []
    from statuteradar.io_jsonl import read_models
    from statuteradar.schemas import Predicate

    from statuteradar.config import PROCESSED_DIR

    predicates = read_models(PROCESSED_DIR / "predicates.jsonl", Predicate)
    chunks = {
        "gdpr:art_17_1_a": "x",
        "dpdp_rules:r_8_3": "y",
        "dpdp_act:s_12_1": "z",
    }
    available = [p for p in predicates if p.chunk_id in chunks]
    pairs = candidate_pairs(case, available, chunks)
    keys = [p.key for p in pairs]
    assert len(keys) == len(
        set(keys)
    ), "one question per law pair, not one per provision"
