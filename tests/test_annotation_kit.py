"""Phase 4 add-on - the blind kit's tests.

The kit's only real failure mode is a leak: one field carried over from
`cases.jsonl` and the second annotator is no longer blind. These tests read the
generated kit and assert that the verdict, the rationale, the case notes and the
answer-flavoured case ids are absent, while the facts and the quoted provisions
are intact.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.annotation import (  # noqa: E402
    UNCOMPARABLE_MULTI,
    item_id_for,
    reference_items,
    references_from_corpus,
    sheet_cases,
)
from statuteradar.schemas import GoldenCase  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "golden" / "cases.jsonl"
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"


def cases() -> list[GoldenCase]:
    return [
        GoldenCase.model_validate(json.loads(line))
        for line in CASES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sheet() -> list[dict]:
    return sheet_cases(cases(), references_from_corpus(CHUNKS))


def test_the_worksheet_covers_every_labelable_case_and_every_axis():
    """Two cases expect silence, so they have no cell - showing them would invite
    an annotator to invent a verdict for a case whose answer is 'nothing'."""

    rows = sheet()
    assert len(rows) == 15
    assert sum(len(row["items"]) for row in rows) == 31
    assert all(row["items"] for row in rows)
    aliases = [row["alias"] for row in rows]
    assert len(set(aliases)) == 15 and aliases == sorted(aliases)


def test_no_verdict_rationale_or_case_identity_survives():
    blob = json.dumps(sheet(), ensure_ascii=False)
    for token in (
        "CONFLICT",
        "COMPATIBLE",
        "INDEPENDENT",
        "rationale",
        "must_detect",
        "annotator_a",
    ):
        assert token not in blob, f"{token} leaked into the worksheet"
    for case in cases():
        assert case.case_id not in blob, f"{case.case_id} leaked into the worksheet"
        for expected in case.expected:
            assert expected.rationale not in blob


def test_the_provisions_are_quoted_verbatim_from_the_corpus():
    corpus = references_from_corpus(CHUNKS)
    for row in sheet():
        assert row["provisions"], "a case with items but no provision text"
        for citation, entry in row["provisions"].items():
            assert entry["text"] == corpus[citation]["text"]
            assert entry["law"] == corpus[citation]["law"]


def test_every_erasure_cell_states_its_own_horizon():
    """The horizon is the number the annotator has to intersect, so it cannot be
    left to the case header when a case declares two of them."""

    rows = {row["alias"]: row for row in sheet()}
    for row in rows.values():
        for item in row["items"]:
            if item["category"] == "erasure_vs_retention":
                assert item["horizon_days"] is not None
                assert item["data_category"] is not None
                assert str(item["horizon_days"]) in item["question"]


def test_annotator_a_keeps_one_row_per_committed_expectation():
    items = reference_items(cases())
    assert len(items) == 31
    assert [item.reference_label for item in items].count("CONFLICT") == 10
    assert sum(1 for item in items if item.comparable) == 27
    for case in cases():
        assert len([i for i in items if i.case_id == case.case_id]) == len(
            case.expected
        )


def test_the_multi_category_case_is_marked_not_comparable_not_guessed():
    """Its two verdicts sit on one law pair and ExpectedFinding has no
    data_category, so keying them to the worksheet's two cells would be a guess."""

    items = [
        i for i in reference_items(cases()) if i.case_id == "case_multi_category_mixed"
    ]
    assert len(items) == 4
    assert not any(item.comparable for item in items)
    assert all(item.note == UNCOMPARABLE_MULTI for item in items)
    assert len({item.item_id for item in items}) == 4


def test_item_ids_are_stable_and_unique():
    first = [item.item_id for item in reference_items(cases())]
    second = [item.item_id for item in reference_items(cases())]
    assert first == second
    assert len(set(first)) == len(first)


def test_an_item_id_changes_with_the_cell_it_identifies():
    base = item_id_for("case_x", "erasure_vs_retention", "contact", "A", "B")
    assert base != item_id_for("case_x", "erasure_vs_retention", "health", "A", "B")
    assert base != item_id_for("case_x", "children_consent", "contact", "A", "B")
    assert base.startswith("i_") and len(base) == 14
