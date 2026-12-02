"""Phase 4 add-on - Cohen's kappa over two label files.

The statistic is textbook: kappa = (p_observed - p_expected) / (1 - p_expected)
over a confusion matrix of two annotators' labels on the same items. What needs
saying is what each number here does *not* mean:

* **N is printed with every value.** These are 29 cells and 16 cases, so the
  interval around any kappa is wide. A single value is not a reliability claim.
* **UNSURE is not a label.** Cells either annotator marked UNSURE are removed
  before the arithmetic and counted separately, so "could not decide" cannot
  inflate agreement by matching another abstention.
* **p_expected = 1 means unmeasured, not perfect.** If both files use one class
  only, the denominator is zero; the value is ``None`` with the reason attached,
  never 1.0. A constant label is not reliability.
* **Two metrics, two questions.** The item metric asks whether the two files
  agree cell by cell. The case metric asks the coarser question the demo
  actually needs - does this case contain a conflict - and can agree even when
  the cells disagree, which is why both are reported with their own N.
* **Agreement is not correctness.** Two annotators can share a misreading; see
  `docs/GOLDEN_GUIDE.md` section 5 for the three premises kappa cannot validate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from statuteradar.annotation import UNSURE, VERDICTS, read_jsonl

CONFLICT = "CONFLICT"
NO_CONFLICT = "NO_CONFLICT"
CASE_LABELS = (CONFLICT, NO_CONFLICT)


@dataclass
class Kappa:
    name: str
    labels: tuple[str, ...]
    n: int
    agreed: int
    observed: float | None
    expected: float | None
    value: float | None
    matrix: dict[str, dict[str, int]] = field(default_factory=dict)
    totals_a: dict[str, int] = field(default_factory=dict)
    totals_b: dict[str, int] = field(default_factory=dict)
    excluded: int = 0
    reason: str = ""

    def as_dict(self) -> dict:
        return {
            "metric": self.name,
            "labels": list(self.labels),
            "n": self.n,
            "agreed": self.agreed,
            "observed_agreement": self.observed,
            "expected_agreement": self.expected,
            "kappa": self.value,
            "excluded_unsure": self.excluded,
            "reason": self.reason,
            "matrix": self.matrix,
            "totals_a": self.totals_a,
            "totals_b": self.totals_b,
        }


def cohen_kappa(
    pairs: Sequence[tuple[str, str]],
    *,
    name: str,
    labels: Sequence[str] = VERDICTS,
) -> Kappa:
    """Kappa for a sequence of (annotator A, annotator B) label pairs."""

    allowed = set(labels)
    for a, b in pairs:
        for label in (a, b):
            if label not in allowed and label != UNSURE:
                raise ValueError(
                    f"unknown label {label!r}; expected one of "
                    f"{sorted(allowed)} or {UNSURE!r}"
                )

    usable = [(a, b) for a, b in pairs if a in allowed and b in allowed]
    excluded = len(pairs) - len(usable)
    matrix = {a: {b: 0 for b in labels} for a in labels}
    totals_a = {label: 0 for label in labels}
    totals_b = {label: 0 for label in labels}
    for a, b in usable:
        matrix[a][b] += 1
        totals_a[a] += 1
        totals_b[b] += 1

    n = len(usable)
    if n == 0:
        return Kappa(
            name=name,
            labels=tuple(labels),
            n=0,
            agreed=0,
            observed=None,
            expected=None,
            value=None,
            matrix=matrix,
            totals_a=totals_a,
            totals_b=totals_b,
            excluded=excluded,
            reason="no comparable items: every cell is unlabelled or UNSURE",
        )

    agreed = sum(matrix[label][label] for label in labels)
    observed = agreed / n
    expected = sum((totals_a[label] / n) * (totals_b[label] / n) for label in labels)
    if abs(1.0 - expected) < 1e-12:
        return Kappa(
            name=name,
            labels=tuple(labels),
            n=n,
            agreed=agreed,
            observed=round(observed, 4),
            expected=round(expected, 4),
            value=None,
            matrix=matrix,
            totals_a=totals_a,
            totals_b=totals_b,
            excluded=excluded,
            reason=(
                "no variance: both annotators used a single class, so p_expected = 1 "
                "and kappa is 0/0 - unmeasured, not perfect"
            ),
        )
    return Kappa(
        name=name,
        labels=tuple(labels),
        n=n,
        agreed=agreed,
        observed=round(observed, 4),
        expected=round(expected, 4),
        value=round((observed - expected) / (1.0 - expected), 4),
        matrix=matrix,
        totals_a=totals_a,
        totals_b=totals_b,
        excluded=excluded,
    )


@dataclass
class Coverage:
    items_a: int = 0
    items_b: int = 0
    matched: int = 0
    only_a: list[str] = field(default_factory=list)
    only_b: list[str] = field(default_factory=list)
    unlabelled_b: list[str] = field(default_factory=list)
    not_comparable: list[str] = field(default_factory=list)
    cases_a: int = 0
    cases_b: int = 0

    def as_dict(self) -> dict:
        return {
            "items_in_a": self.items_a,
            "items_in_b": self.items_b,
            "matched_items": self.matched,
            "only_in_a": self.only_a,
            "only_in_b": self.only_b,
            "unlabelled_in_b": self.unlabelled_b,
            "excluded_not_comparable": self.not_comparable,
            "cases_in_a": self.cases_a,
            "cases_in_b": self.cases_b,
        }


@dataclass
class AgreementReport:
    items: Kappa
    cases: Kappa
    coverage: Coverage
    disagreements: list[dict] = field(default_factory=list)
    items_skipped_cases: list[str] = field(default_factory=list)
    annotators: tuple[str, str] = ("", "")

    def as_dict(self) -> dict:
        return {
            "annotators": list(self.annotators),
            "items": self.items.as_dict(),
            "cases": self.cases.as_dict(),
            "coverage": self.coverage.as_dict(),
            "disagreements": self.disagreements,
            "cases_excluded": self.items_skipped_cases,
        }


def _keyed(rows: Iterable[dict], name: str) -> dict[str, dict]:
    keyed: dict[str, dict] = {}
    for row in rows:
        item_id = row["item_id"]
        if item_id in keyed:
            raise ValueError(f"{name} labels {item_id} twice")
        keyed[item_id] = row
    return keyed


def compare(
    a_rows: Sequence[dict], b_rows: Sequence[dict], *, annotators: tuple[str, str]
) -> AgreementReport:
    """Join two label files on item id and compute both kappas.

    Rows flagged ``comparable: false`` in annotator A's file are excluded from
    the item metric and reported, because their data category is unknown (the
    multi-category case). They stay in both files for adjudication.
    """

    a = _keyed(a_rows, "annotator A")
    b = _keyed(b_rows, "annotator B")
    coverage = Coverage(
        items_a=len(a),
        items_b=len(b),
        cases_a=len({row.get("case_id") for row in a.values() if row.get("case_id")}),
        cases_b=len({row.get("alias") for row in b.values() if row.get("alias")}),
    )
    coverage.only_b = sorted(set(b) - set(a))
    coverage.matched = len(set(a) & set(b))

    usable_ids: list[str] = []
    for item_id, row in a.items():
        if not row.get("comparable", True):
            coverage.not_comparable.append(item_id)
            continue
        if item_id not in b:
            coverage.only_a.append(item_id)
            continue
        if not b[item_id].get("label"):
            coverage.unlabelled_b.append(item_id)
            continue
        usable_ids.append(item_id)

    # An id only annotator B has is a coverage problem for the coordinator to
    # resolve; an id only A has because it cannot be keyed to a cell is not
    # 'missing from B', so it is reported once, as not comparable.
    coverage.only_a = sorted(set(a) - set(b) - set(coverage.not_comparable))

    pairs = [(a[i]["label"], b[i]["label"]) for i in usable_ids]
    items_kappa = cohen_kappa(pairs, name="item verdict")

    # An abstention leaves the case undecidable, so the case metric uses only
    # cells both annotators actually decided - never a case with a hole in it.
    decided_ids = [
        item_id
        for item_id in usable_ids
        if b[item_id]["label"] != UNSURE and a[item_id]["label"] != UNSURE
    ]

    # Case-level: does the case contain a CONFLICT at all? Only cases where both
    # annotators labelled every comparable cell can be compared - otherwise the
    # absence of a conflict is an artefact of the missing cell.
    by_case_a: dict[str, list[str]] = {}
    for item_id in decided_ids:
        by_case_a.setdefault(a[item_id].get("case_id", item_id), []).append(item_id)
    all_by_case: dict[str, list[str]] = {}
    for item_id, row in a.items():
        if row.get("comparable", True):
            all_by_case.setdefault(row.get("case_id", item_id), []).append(item_id)

    case_pairs: list[tuple[str, str]] = []
    excluded_cases: list[str] = []
    for case_id in sorted(all_by_case):
        expected_ids = all_by_case[case_id]
        if any(item_id not in by_case_a.get(case_id, []) for item_id in expected_ids):
            excluded_cases.append(case_id)
            continue
        a_conflict = any(a[i]["label"] == CONFLICT for i in expected_ids)
        b_conflict = any(b[i]["label"] == CONFLICT for i in expected_ids)
        case_pairs.append(
            (
                CONFLICT if a_conflict else NO_CONFLICT,
                CONFLICT if b_conflict else NO_CONFLICT,
            )
        )
    cases_kappa = cohen_kappa(
        case_pairs, name="case has a conflict", labels=CASE_LABELS
    )

    disagreements: list[dict] = []
    for item_id in usable_ids:
        left, right = a[item_id], b[item_id]
        if left["label"] == right["label"]:
            continue
        disagreements.append(
            {
                "item_id": item_id,
                "case_id": left.get("case_id", ""),
                "alias": left.get("alias", ""),
                "category": left.get("category", ""),
                "data_category": left.get("data_category"),
                "provision_a": left.get("provision_a", ""),
                "provision_b": left.get("provision_b", ""),
                "annotator_a": left["label"],
                "annotator_b": right["label"],
                "note_b": right.get("notes", ""),
            }
        )

    return AgreementReport(
        items=items_kappa,
        cases=cases_kappa,
        coverage=coverage,
        disagreements=disagreements,
        items_skipped_cases=excluded_cases,
        annotators=annotators,
    )


def read_label_file(path: Path) -> list[dict]:
    return read_jsonl(path)
