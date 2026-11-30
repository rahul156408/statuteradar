"""The B2 baseline's machinery: cosine in, label out, and no arithmetic anywhere.

The interesting test here is the negative one: the label must not depend on the
profile. If a future refactor quietly starts reading retention to break a tie, B2
stops being a retrieval baseline and the comparison in `docs/results/retrieval.md`
silently stops meaning anything.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.eval.baseline import CandidatePair  # noqa: E402
from statuteradar.eval.retrieval import (  # noqa: E402
    Rule,
    auc,
    candidate_rules,
    cosine,
    findings_for,
    pair_labels,
)
from statuteradar.schemas import (
    FindingCategory,
    GoldenCase,
    Label,
    LawCode,
)  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def make_pair(a: str, b: str, key: str = "GDPR|DPDP_RULES") -> CandidatePair:
    return CandidatePair(
        key=key,
        law_a=LawCode.GDPR,
        citation_a="GDPR Art. 17(1)",
        chunk_a="gdpr:art_17_1",
        text_a=a,
        law_b=LawCode.DPDP_RULES,
        citation_b="DPDP Rules 2025, r. 8(3)",
        chunk_b="dpdp_rules:r_8_3",
        text_b=b,
    )


def golden(case_id: str, expected: list, split: str = "dev") -> GoldenCase:
    profile = {
        "profile_id": case_id,
        "created_at": "2026-11-30T09:00:00Z",
        "organisation": {
            "name": "Synthetic Labs",
            "sector": "software",
            "employee_band": "11-50",
            "establishment_countries": ["DE"],
        },
        "user_countries": ["DE"],
        "processing": [
            {"category": "contact", "purposes": ["support"], "includes_children": False}
        ],
        "retention": [{"category": "contact", "days": 180}],
    }
    return GoldenCase.model_validate(
        {
            "case_id": case_id,
            "split": split,
            "profile": profile,
            "expected": [
                {
                    "category": "erasure_vs_retention",
                    "label": label,
                    "law_a": "GDPR",
                    "provision_a": "GDPR Art. 17(1)",
                    "law_b": "DPDP_RULES",
                    "provision_b": "DPDP Rules 2025, r. 8(3)",
                    "rationale": "synthetic",
                    "must_detect": True,
                }
                for label in expected
            ],
            "annotators": ["annotator_a"],
            "adjudicated": False,
        }
    )


def test_cosine_is_symmetric_and_bounded():
    a = [1.0, 0.0, 0.0]
    b = [0.0, 1.0, 0.0]
    assert cosine(a, a) == pytest.approx(1.0)
    assert cosine(a, b) == pytest.approx(0.0)
    assert cosine(a, [1.0, 1.0, 0.0]) == pytest.approx(cosine([1.0, 1.0, 0.0], a))
    assert cosine([0.0, 0.0], [0.0, 0.0]) == 0.0


def test_mismatched_vectors_are_a_loud_error_not_a_silent_zero():
    with pytest.raises(ValueError):
        cosine([1.0, 2.0], [1.0, 2.0, 3.0])


def test_rule_labels_both_sides_of_the_threshold():
    high = Rule(0.7, conflict_when_high=True)
    assert high.label(0.9) is Label.CONFLICT
    assert high.label(0.2) is Label.COMPATIBLE
    inverted = Rule(0.7, conflict_when_high=False)
    assert inverted.label(0.9) is Label.COMPATIBLE
    assert inverted.label(0.2) is Label.CONFLICT


def test_a_finding_says_it_never_read_the_retention():
    pair = make_pair("controller shall erase personal data", "retain for 365 days")
    findings = findings_for([pair], {pair.key: 0.83}, Rule(0.7))
    assert len(findings) == 1
    finding = findings[0]
    assert finding.label is Label.CONFLICT
    assert finding.confidence == pytest.approx(0.83)
    assert "declared retention was never read" in finding.proof[0].statement


def test_one_finding_per_pair_and_none_when_there_are_no_pairs():
    pair_a = make_pair("a", "b", key="GDPR|DPDP_RULES")
    pair_b = make_pair("c", "d", key="GDPR|CCPA")
    scores = {pair_a.key: 0.9, pair_b.key: 0.1}
    findings = findings_for([pair_a, pair_b], scores, Rule(0.7))
    assert [f.label for f in findings] == [Label.CONFLICT, Label.COMPATIBLE]
    assert findings_for([], {}, Rule(0.7)) == []


def test_pair_labels_ignore_the_children_family():
    case = golden("case_one", ["CONFLICT"])
    case.expected[0].category = FindingCategory.CHILDREN_CONSENT
    assert pair_labels(case) == {}


def test_pair_labels_marks_contradictory_expectations_ambiguous():
    case = golden("case_two", ["CONFLICT", "COMPATIBLE"])
    labels = pair_labels(case)
    assert len(labels) == 1
    assert next(iter(labels.values())) is None


def test_auc_is_half_for_ties_and_one_for_a_perfect_separation():
    assert auc([0.9], [0.1]) == pytest.approx(1.0)
    assert auc([0.5], [0.5]) == pytest.approx(0.5)
    assert auc([0.1, 0.2], [0.8, 0.9]) == pytest.approx(0.0)
    assert auc([], [0.5]) is None


def test_candidate_rules_cover_both_sides_of_every_observed_score():
    rules = candidate_rules([0.5, 0.9])
    highs = [r for r in rules if r.conflict_when_high]
    lows = [r for r in rules if not r.conflict_when_high]
    assert len(highs) == len(lows) > 0
    # There is always a rule that makes everything conflict and one that makes
    # everything compatible, so "nothing could ever be right" is never the story.
    assert any(all(r.label(s) is Label.CONFLICT for s in (0.5, 0.9)) for r in highs)
    assert any(all(r.label(s) is Label.COMPATIBLE for s in (0.5, 0.9)) for r in lows)
