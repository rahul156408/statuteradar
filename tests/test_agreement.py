"""Phase 4 add-on - the agreement metric's own tests.

Kappa is easy to compute wrongly in ways that flatter the result: counting an
abstention as agreement, reporting 1.0 for a constant label, or letting the
case-level metric inherit a missing cell. Each test below pins one of those.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.eval.agreement import (  # noqa: E402
    CONFLICT,
    NO_CONFLICT,
    cohen_kappa,
    compare,
)


def test_perfect_agreement_is_one():
    pairs = [("CONFLICT", "CONFLICT")] * 5 + [("COMPATIBLE", "COMPATIBLE")] * 5
    kappa = cohen_kappa(pairs, name="item")
    assert kappa.n == 10 and kappa.agreed == 10
    assert kappa.observed == 1.0 and kappa.value == 1.0


def test_the_arithmetic_matches_a_hand_computed_table():
    """10 both-conflict, 4 A-only, 2 B-only, 4 both-compatible.

    p_observed = 14/20 = 0.70; p_expected = 0.70*0.60 + 0.30*0.40 = 0.54;
    kappa = (0.70 - 0.54) / (1 - 0.54) = 0.3478.
    """

    pairs = (
        [("CONFLICT", "CONFLICT")] * 10
        + [("CONFLICT", "COMPATIBLE")] * 4
        + [("COMPATIBLE", "CONFLICT")] * 2
        + [("COMPATIBLE", "COMPATIBLE")] * 4
    )
    kappa = cohen_kappa(pairs, name="item")
    assert (kappa.n, kappa.agreed) == (20, 14)
    assert kappa.observed == 0.70 and kappa.expected == 0.54
    assert kappa.value == pytest.approx(0.3478, abs=1e-4)


def test_the_confusion_matrix_keeps_direction():
    pairs = [("CONFLICT", "COMPATIBLE")] * 3 + [("COMPATIBLE", "CONFLICT")]
    kappa = cohen_kappa(pairs, name="item")
    assert kappa.matrix["CONFLICT"]["COMPATIBLE"] == 3
    assert kappa.matrix["COMPATIBLE"]["CONFLICT"] == 1
    assert kappa.totals_a == {"CONFLICT": 3, "COMPATIBLE": 1, "INDEPENDENT": 0}


def test_a_constant_label_is_unmeasured_not_perfect():
    """Both files say COMPATIBLE everywhere: 100% observed agreement and zero
    information. Reporting 1.0 would present a constant as reliability."""

    kappa = cohen_kappa([("COMPATIBLE", "COMPATIBLE")] * 6, name="item")
    assert kappa.n == 6 and kappa.observed == 1.0
    assert kappa.value is None
    assert "no variance" in kappa.reason


def test_unsure_is_removed_from_the_arithmetic_and_counted():
    pairs = [
        ("CONFLICT", "CONFLICT"),
        ("COMPATIBLE", "COMPATIBLE"),
        ("CONFLICT", "UNSURE"),
    ]
    kappa = cohen_kappa(pairs, name="item")
    assert kappa.n == 2 and kappa.excluded == 1
    assert kappa.totals_b == {"CONFLICT": 1, "COMPATIBLE": 1, "INDEPENDENT": 0}


def test_an_empty_comparison_is_unmeasured():
    kappa = cohen_kappa([], name="item")
    assert kappa.n == 0 and kappa.value is None
    assert "no comparable items" in kappa.reason


def test_an_unknown_label_is_refused():
    with pytest.raises(ValueError, match="unknown label"):
        cohen_kappa([("CONFLICT", "MAYBE")], name="item")


def _a(item_id: str, case_id: str, label: str, comparable: bool = True) -> dict:
    return {
        "annotator": "annotator_a",
        "item_id": item_id,
        "case_id": case_id,
        "alias": "Case 01",
        "category": "erasure_vs_retention",
        "data_category": "contact",
        "provision_a": "GDPR Art. 17(1)(a)",
        "provision_b": "DPDP Rules 2025, r. 8(3)",
        "label": label,
        "comparable": comparable,
    }


def _b(item_id: str, label: str, notes: str = "") -> dict:
    return {
        "annotator": "annotator_b",
        "item_id": item_id,
        "alias": "Case 01",
        "label": label,
        "notes": notes,
    }


def test_the_join_is_on_item_id_and_reports_a_foreign_id():
    a = [_a("i1", "case_x", "CONFLICT")]
    b = [_b("i1", "CONFLICT"), _b("i9", "CONFLICT")]
    report = compare(a, b, annotators=("annotator_a", "annotator_b"))
    assert report.coverage.matched == 1
    assert report.coverage.only_b == ["i9"]
    assert report.items.n == 1


def test_a_row_that_cannot_be_keyed_to_a_cell_is_excluded_once():
    """The multi-category case: annotator A's verdict has no data category, so
    it is neither comparable nor 'missing from B'."""

    a = [
        _a("i1", "case_x", "CONFLICT"),
        _a("i2", "case_x", "COMPATIBLE"),
        _a("i3", "case_multi", "CONFLICT", comparable=False),
    ]
    b = [_b("i1", "CONFLICT"), _b("i2", "COMPATIBLE")]
    report = compare(a, b, annotators=("annotator_a", "annotator_b"))
    assert report.coverage.not_comparable == ["i3"]
    assert report.coverage.only_a == []
    assert report.items.n == 2


def test_the_case_metric_uses_cases_not_cells():
    """Two cells, one disagreement, but the case still 'has a conflict' in both
    files - which is the coarser question the demo asks."""

    a = [
        _a("i1", "case_x", "CONFLICT"),
        _a("i2", "case_x", "COMPATIBLE"),
        _a("i3", "case_y", "COMPATIBLE"),
    ]
    b = [_b("i1", "CONFLICT"), _b("i2", "CONFLICT"), _b("i3", "COMPATIBLE")]
    report = compare(a, b, annotators=("annotator_a", "annotator_b"))
    assert report.items.n == 3 and report.items.agreed == 2
    assert report.cases.n == 2 and report.cases.value == 1.0
    assert [row["item_id"] for row in report.disagreements] == ["i2"]


def test_a_case_with_an_abstention_is_dropped_from_the_case_metric():
    a = [_a("i1", "case_x", "CONFLICT"), _a("i2", "case_x", "COMPATIBLE")]
    b = [_b("i1", "CONFLICT"), _b("i2", "UNSURE")]
    report = compare(a, b, annotators=("annotator_a", "annotator_b"))
    assert report.items.n == 1
    assert report.cases.n == 0
    assert "no comparable items" in report.cases.reason


def test_the_binary_metric_is_named_as_such():
    a = [_a("i1", "case_x", "COMPATIBLE")]
    b = [_b("i1", "COMPATIBLE")]
    report = compare(a, b, annotators=("annotator_a", "annotator_b"))
    assert report.cases.labels == (CONFLICT, NO_CONFLICT)
    assert report.cases.value is None, "one case, one class: unmeasured"


def test_one_file_labelling_the_same_item_twice_is_refused():
    a = [_a("i1", "case_x", "CONFLICT"), _a("i1", "case_x", "CONFLICT")]
    with pytest.raises(ValueError, match="twice"):
        compare(a, [_b("i1", "CONFLICT")], annotators=("annotator_a", "annotator_b"))
