"""Phase 6 - the scorer's own tests.

These are the tests that decide whether a later number means anything. Each one
pins a way a scoring harness can lie: counting a missing predicate as a reasoning
failure, counting a duplicate as a true positive, letting a wrong label pass as a
match, or crediting an expectation to the wrong citation pair.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.eval import blocked_reasons, score_case, score_cases  # noqa: E402
from statuteradar.reason import analyse  # noqa: E402
from statuteradar.schemas import (  # noqa: E402
    Action,
    DataCategory,
    GoldenCase,
    Label,
    LawCode,
    NumericConstraint,
    Predicate,
)

TODAY = date(2026, 11, 30)

PROFILE = {
    "profile_id": "test_scorer",
    "created_at": "2026-11-30T10:00:00Z",
    "organisation": {
        "name": "Aarogya Health Technologies Pvt Ltd",
        "sector": "digital_health",
        "employee_band": "51-250",
        "establishment_countries": ["IN", "IE"],
    },
    "user_countries": ["IN", "DE", "US"],
    "processing": [
        {"category": "health", "purposes": ["service"], "includes_children": False}
    ],
    "storage": [{"category": "health", "country": "IN", "system": "primary"}],
    "retention": [{"category": "health", "days": 180, "reason": "policy"}],
    "transfers": [],
    "children": {
        "processes_children_data": False,
        "youngest_subject_age": None,
        "age_assurance": "none",
        "parental_consent": "none",
    },
}


def predicate(
    *,
    chunk_id: str,
    law: LawCode,
    action: Action,
    citation: str,
    numeric: NumericConstraint | None = None,
    category: DataCategory = DataCategory.ANY,
) -> Predicate:
    return Predicate.model_validate(
        {
            "predicate_id": f"{chunk_id}__p1",
            "chunk_id": chunk_id,
            "citation": citation,
            "law": law,
            "modality": "MUST",
            "actor": "controller" if law is LawCode.GDPR else "data_fiduciary",
            "action": action,
            "data_category": category,
            "object_text": "personal data",
            "exceptions": [],
            "numeric": numeric.model_dump() if numeric else None,
            "evidence": {
                "quote": "the personal data are no longer necessary",
                "char_start": 0,
                "char_end": 38,
            },
            "extraction": {
                "model": "qwen2.5:3b",
                "prompt_version": "v1.1",
                "temperature": 0.0,
                "created_at": "2026-11-30T00:00:00Z",
                "cached": False,
            },
            "confidence": 0.9,
            "human_reviewed": True,
        }
    )


def erase(
    chunk_id: str = "gdpr:art_17_1_a", citation: str = "GDPR Art. 17(1)(a)"
) -> Predicate:
    return predicate(
        chunk_id=chunk_id, law=LawCode.GDPR, action=Action.ERASE, citation=citation
    )


def floor(
    value: float = 365, quantity: str = "retention_days", op: str = ">="
) -> Predicate:
    return predicate(
        chunk_id="dpdp_rules:r_8_3",
        law=LawCode.DPDP_RULES,
        action=Action.RETAIN,
        citation="DPDP Rules 2025, r. 8(3)",
        numeric=NumericConstraint(quantity=quantity, op=op, value=value, unit="days"),
    )


def case(
    expected: list[dict], split: str = "dev", case_id: str = "case_scorer"
) -> GoldenCase:
    return GoldenCase.model_validate(
        {
            "case_id": case_id,
            "split": split,
            "profile": PROFILE,
            "expected": expected,
            "annotators": ["annotator_a", "annotator_b"],
            "adjudicated": True,
            "notes": "synthetic case for scorer tests",
        }
    )


def erasure_expectation(
    label: str = "CONFLICT", provision_a: str = "GDPR Art. 17(1)(a)"
) -> dict:
    return {
        "category": "erasure_vs_retention",
        "label": label,
        "law_a": "GDPR",
        "provision_a": provision_a,
        "law_b": "DPDP_RULES",
        "provision_b": "DPDP Rules 2025, r. 8(3)",
        "rationale": "180 day horizon against a 365 day floor",
    }


# --------------------------------------------------------------------------- #
def test_a_perfect_case_scores_one():
    scored = score_case(case([erasure_expectation()]), [erase(), floor()], today=TODAY)
    assert scored.matched == 1
    assert scored.citation_exact == 1
    assert scored.missed == [] and scored.spurious == [] and scored.duplicates == 0
    assert scored.verdict_exact


def test_missing_predicate_is_blocked_not_merely_wrong():
    """A floor nobody extracted is an extraction gap; reporting it as a wrong
    verdict would blame the engine for an input it never saw."""
    scored = score_case(case([erasure_expectation()]), [erase()], today=TODAY)
    assert scored.matched == 0 and len(scored.missed) == 1
    assert scored.blocked and "not extracted" in scored.blocked[0]


def test_wrong_numeric_quantity_is_blocked_with_the_reason():
    """r. 6(1)(e) came back as response_days=365 during v1.1 extraction, which
    the engine correctly ignores as a floor."""
    scored = score_case(
        case([erasure_expectation()]),
        [erase(), floor(quantity="response_days")],
        today=TODAY,
    )
    assert scored.matched == 0
    assert any("response_days" in reason for reason in scored.blocked)


def test_a_wrong_label_is_a_miss_and_not_a_match():
    scored = score_case(
        case([erasure_expectation("COMPATIBLE")]), [erase(), floor()], today=TODAY
    )
    assert scored.matched == 0
    assert len(scored.missed) == 1
    assert (
        len(scored.wrong_label) == 1 and "engine said CONFLICT" in scored.wrong_label[0]
    )
    assert scored.spurious == []


def test_duplicates_are_counted_separately_from_spurious():
    """The engine now dedups one axis, so this feeds the scorer a report that
    still contains a duplicate: it must be a duplicate, never a second match and
    never a lie."""
    golden = case([erasure_expectation()])
    report = analyse(golden.profile, [erase(), floor()], today=TODAY)
    doubled = report.model_copy(
        update={
            "findings": [
                report.findings[0],
                report.findings[0].model_copy(update={"finding_id": "f_erasure_dup"}),
            ]
        }
    )
    scored = score_case(golden, [erase(), floor()], report=doubled, today=TODAY)
    assert scored.matched == 1
    assert scored.duplicates == 1 and scored.spurious == []
    assert not scored.verdict_exact


def test_a_finding_on_a_pair_nobody_labelled_is_not_free_and_not_a_lie():
    """A CCPA finding the case never enumerates is neither a match nor an error:
    it is the unmeasured part of the dataset."""
    other = predicate(
        chunk_id="ccpa:s_1798_105_a",
        law=LawCode.CCPA,
        action=Action.ERASE,
        citation="CCPA s. 1798.105(a)",
    )
    scored = score_case(
        case([erasure_expectation()]), [erase(), other, floor()], today=TODAY
    )
    assert scored.matched == 1
    assert len(scored.unlabelled) == 1 and scored.spurious == []
    assert scored.fp == 1, "it still costs precision in the strict number"


def test_a_second_wrong_finding_on_a_labelled_pair_is_spurious():
    """The pair is labelled and the verdict is wrong twice: the first is the
    wrong label, the second is a finding nobody asked for."""
    scored = score_case(
        case([erasure_expectation("COMPATIBLE")]),
        [erase(), floor()],
        today=TODAY,
    )
    assert (
        scored.wrong_label and scored.spurious == []
    ), "one finding is consumed as the wrong label"
    report = analyse(
        case([erasure_expectation("COMPATIBLE")]).profile,
        [erase(), floor()],
        today=TODAY,
    )
    doubled = report.model_copy(
        update={
            "findings": [
                report.findings[0],
                report.findings[0].model_copy(update={"finding_id": "f_erasure_extra"}),
            ]
        }
    )
    scored_two = score_case(
        case([erasure_expectation("COMPATIBLE")]),
        [erase(), floor()],
        report=doubled,
        today=TODAY,
    )
    assert len(scored_two.wrong_label) == 1 and len(scored_two.spurious) == 1


def test_citation_error_is_not_a_verdict_error():
    """Right laws, right label, wrong sub-provision: the verdict is credited and
    the citation rate drops, so the two defects stay visible apart."""
    scored = score_case(
        case([erasure_expectation(provision_a="GDPR Art. 17(1)(b)")]),
        [erase(), floor()],
        today=TODAY,
    )
    assert scored.matched == 1
    assert scored.citation_exact == 0


def test_silent_case_with_no_findings_is_exact():
    scored = score_case(case([], case_id="case_silent"), [erase()], today=TODAY)
    assert scored.expected == 0 and scored.found == 0
    assert scored.verdict_exact and scored.label == "silent"


def test_silent_case_with_a_finding_is_not_exact():
    """A case that expects silence has no labelled pair, so any finding is on an
    unlabelled axis - and still counts against it, because silence was the label."""
    scored = score_case(
        case([], case_id="case_silent"), [erase(), floor()], today=TODAY
    )
    assert scored.found == 1
    assert not scored.verdict_exact
    assert scored.unlabelled and scored.fp == 1


def test_split_aggregation_keeps_splits_apart():
    cases = [
        case([erasure_expectation()], split="dev", case_id="case_aa"),
        case([erasure_expectation()], split="test", case_id="case_bb"),
    ]
    result = score_cases(cases, [erase(), floor()], today=TODAY)
    assert result.splits["dev"].cases == 1 and result.splits["test"].cases == 1
    assert result.overall.matched == 2
    assert result.overall.recall == 1.0 and result.overall.precision_strict == 1.0


def test_recall_is_none_when_there_is_nothing_to_find():
    result = score_cases([case([], case_id="case_silent")], [erase()], today=TODAY)
    assert result.overall.recall is None, "0/0 must be reported as unmeasured, not as 0"
    assert result.overall.silent_correct == 1


def test_blocked_reasons_name_only_the_expectations_that_need_them():
    reasons = blocked_reasons(case([erasure_expectation()]), [erase()])
    assert reasons == [
        "DPDP Rules 2025, r. 8(3): no predicate in the input (not extracted)"
    ]


def test_findings_on_an_unlabelled_law_pair_are_counted_apart():
    """The India axis (DPDP Act erasure right vs DPDP Rules floor) is a real
    conflict no case enumerates. It must not be free, and it must not be called
    an engine error either."""
    india_erase = predicate(
        chunk_id="dpdp_act:s_12_1",
        law=LawCode.DPDP_ACT,
        action=Action.ERASE,
        citation="DPDP Act 2023, s. 12(1)",
    )
    scored = score_case(
        case([erasure_expectation()]), [erase(), india_erase, floor()], today=TODAY
    )
    assert scored.matched == 1
    assert len(scored.unlabelled) == 1 and scored.spurious == []
    assert (
        scored.verdict_exact is False
    ), "an extra finding on any axis is not an exact case"
