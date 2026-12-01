"""Phase 4 - integrity checks on the golden dataset artefact.

These do not test the engine. They stop a case being committed with a duplicate
id, a missing split, a silent case that nobody explained, or an expectation for a
rule the engine does not implement - which would silently become an eval failure
that is really an annotation bug.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.schemas import (  # noqa: E402
    FindingCategory,
    GoldenCase,
    Label,
)

GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden" / "cases.jsonl"
PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"

# The two rules in reason/engine.py. Nothing else can be detected today, so an
# expectation in any other category would be unscoreable rather than wrong.
ENGINE_CATEGORIES = {
    FindingCategory.ERASURE_VS_RETENTION,
    FindingCategory.CHILDREN_CONSENT,
}


def load_cases() -> list[GoldenCase]:
    lines = [
        line for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    return [GoldenCase.model_validate(json.loads(line)) for line in lines]


def test_cases_parse_and_ids_are_unique():
    cases = load_cases()
    assert cases, "the golden dataset is empty"
    ids = [case.case_id for case in cases]
    assert len(ids) == len(set(ids)), f"duplicate case_id in {ids}"


def test_both_splits_exist():
    splits = {case.split for case in load_cases()}
    assert splits == {"dev", "test"}, splits


def test_expectations_stay_inside_the_engine():
    for case in load_cases():
        for expected in case.expected:
            assert (
                expected.category in ENGINE_CATEGORIES
            ), f"{case.case_id}: {expected.category.value} has no rule in the engine"


def test_silent_cases_say_why():
    for case in load_cases():
        if not case.expected:
            assert (
                case.notes
            ), f"{case.case_id}: an empty expectation needs a written reason"


def test_conflict_and_compatible_expectations_are_both_present():
    labels = {expected.label for case in load_cases() for expected in case.expected}
    assert Label.CONFLICT in labels
    assert Label.COMPATIBLE in labels


def test_kappa_is_only_recorded_with_two_annotators():
    for case in load_cases():
        if case.cohen_kappa is not None:
            assert len(case.annotators) >= 2, case.case_id


def test_every_expectation_cites_a_chunk_in_the_corpus():
    """An expectation quoting a provision that is not in the corpus cannot be
    scored, and a typo in a citation looks exactly like a missed finding."""
    citations = set()
    for path in PROCESSED.glob("*.chunks.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                citations.add(json.loads(line)["citation"])
    assert citations, "no chunk files found in data/processed"
    for case in load_cases():
        for expected in case.expected:
            for provision in (expected.provision_a, expected.provision_b):
                assert (
                    provision in citations
                ), f"{case.case_id}: {provision!r} is not a citation in the corpus"


def test_the_committed_labels_cover_every_finding_the_engine_makes():
    """A guard, not a trophy: if the engine starts reporting on an axis no case
    labels, or stops matching a label it has, this fails before the number in
    `docs/results/eval.md` can go stale.

    The 2026-12-01 adjudication added the DPDP Act s. 12(1) axis precisely because
    those findings were scored as false positives on unlabelled ground. Annotation
    coverage is a property of this file, so it is checked here rather than trusted.
    """
    from statuteradar.eval import score_cases
    from statuteradar.io_jsonl import read_models
    from statuteradar.schemas import Predicate

    predicates = read_models(PROCESSED / "predicates.jsonl", Predicate)
    result = score_cases(load_cases(), predicates)

    assert result.overall.unlabelled == 0, (
        "engine findings on an axis no case labels: "
        f"{[item for case in result.cases for item in case.unlabelled]}"
    )
    assert result.overall.spurious == 0
    assert result.overall.missed == 0
    assert result.overall.duplicates == 0
    assert result.overall.exact_cases == result.overall.cases
