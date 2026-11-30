"""Phase 6 - scoring the engine against the golden set.

The scorer answers one question per case: did the engine produce the findings a
human labelled, and nothing else? It deliberately does not touch the LLM, the
retriever or the report text - it takes predicates in and gives numbers out, so
a change in extraction quality can be told apart from a change in reasoning.

Matching rules, stated because a different rule gives a different F1
-------------------------------------------------------------------------
A finding matches an expectation when the **category** and the **label** agree
and the two findings name the **same pair of laws**. Provisions are compared
separately, because the engine cannot choose between sibling sub-provisions of
the same article (Art. 17(1)(a) and 17(1)(b) are both ERASE): a verdict on the
right law pair citing the wrong sub-provision is a *citation* error, not a
verdict error, and merging the two would hide a real defect behind one number.

Leftover findings with a law pair an expectation already matched are counted as
**duplicates**, not as spurious findings, and reported as their own rate. The
duplicate-on-one-axis problem was known when the set was drafted; folding it into
precision silently would make a fix in one place look like an improvement in
another.

Anything the engine could not have produced because the *input* is missing is
recorded as **blocked**, not as a wrong answer. A predicate that was never
extracted, or one carrying a numeric the rule cannot use, is an extraction gap;
calling it a reasoning failure would be a dishonest result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Mapping

from statuteradar.reason.engine import analyse
from statuteradar.schemas import (
    Action,
    FindingCategory,
    GoldenCase,
    Label,
    Predicate,
    Report,
)

FINDING_CATEGORIES = {
    FindingCategory.ERASURE_VS_RETENTION,
    FindingCategory.CHILDREN_CONSENT,
}


# --------------------------------------------------------------------------- #
# Matching
# --------------------------------------------------------------------------- #
def _law_pair(laws: Iterable) -> frozenset:
    return frozenset(laws)


def _expected_key(case: GoldenCase, index: int) -> tuple:
    expected = case.expected[index]
    return (
        expected.category,
        expected.label,
        _law_pair((expected.law_a, expected.law_b)),
    )


def _finding_key(finding) -> tuple:
    return (
        finding.category,
        finding.label,
        _law_pair(provision.law for provision in finding.provisions),
    )


def _cited_citations(finding) -> set[str]:
    """Provisions the finding names, including the ones dedup collapsed.

    Collapsed siblings are cited in the proof trace as ``collapsed: <citation>``
    rather than as separate provisions, because they are not separate verdicts.
    A case that labelled Art. 17(1)(b) is still satisfied by a finding that cites
    Art. 17(1)(a) and collapses (b) into it - the engine did name the ground.
    """
    cited = {provision.citation for provision in finding.provisions}
    for step in finding.proof:
        for value in step.values:
            if value.startswith("collapsed: "):
                cited.add(value.removeprefix("collapsed: ").strip())
    return cited


def _citations_match(finding, expected) -> bool:
    cited = _cited_citations(finding)
    return expected.provision_a in cited and expected.provision_b in cited


# --------------------------------------------------------------------------- #
# Blocked-input diagnosis
# --------------------------------------------------------------------------- #
def _usability_note(category: FindingCategory, predicate: Predicate) -> str | None:
    """Why the rule cannot use this predicate, or None when it can."""
    if category is FindingCategory.ERASURE_VS_RETENTION:
        if predicate.action is Action.ERASE:
            if predicate.numeric is not None:
                return "erasing predicate carries a numeric, so the rule skips it"
            return None
        if predicate.action is Action.RETAIN:
            numeric = predicate.numeric
            if numeric is None:
                return "retention predicate has no numeric, so it is not a floor"
            if numeric.quantity != "retention_days":
                return (
                    f"retention predicate numeric is {numeric.quantity!r}, "
                    "not 'retention_days'"
                )
            if numeric.op not in (">=", ">"):
                return f"retention predicate op is {numeric.op!r}, not a floor"
            return None
        return f"action {predicate.action.value!r} is not ERASE/RETAIN"
    if category is FindingCategory.CHILDREN_CONSENT:
        if predicate.numeric is None:
            return "consent predicate has no numeric, so it has no age"
        if predicate.numeric.quantity != "min_age_years":
            return (
                f"consent predicate numeric is {predicate.numeric.quantity!r}, "
                "not 'min_age_years'"
            )
        return None
    return f"no rule implements {category.value}"


def blocked_reasons(case: GoldenCase, predicates: list[Predicate]) -> list[str]:
    """Every expectation the engine had no usable input for."""
    by_citation: dict[str, list[Predicate]] = {}
    for predicate in predicates:
        by_citation.setdefault(predicate.citation, []).append(predicate)

    reasons: list[str] = []
    for expected in case.expected:
        for citation in (expected.provision_a, expected.provision_b):
            candidates = by_citation.get(citation, [])
            if not candidates:
                reasons.append(f"{citation}: no predicate in the input (not extracted)")
                continue
            notes = [
                note
                for note in (
                    _usability_note(expected.category, predicate)
                    for predicate in candidates
                )
                if note is not None
            ]
            if notes and len(notes) == len(candidates):
                reasons.append(f"{citation}: {notes[0]}")
    return reasons


# --------------------------------------------------------------------------- #
# Per-case scoring
# --------------------------------------------------------------------------- #
@dataclass
class CaseScore:
    case_id: str
    split: str
    expected: int
    found: int
    matched: int = 0
    citation_exact: int = 0
    duplicates: int = 0
    missed: list[str] = field(default_factory=list)
    spurious: list[str] = field(default_factory=list)
    unlabelled: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    wrong_label: list[str] = field(default_factory=list)

    @property
    def verdict_exact(self) -> bool:
        """Every expectation met, nothing extra, no duplicate padding."""
        return not (self.missed or self.spurious or self.duplicates or self.unlabelled)

    @property
    def label(self) -> str:
        if self.expected == 0 and self.found == 0:
            return "silent"
        return "exact" if self.verdict_exact else "off"

    @property
    def fp(self) -> int:
        return len(self.spurious) + self.duplicates + len(self.unlabelled)


def score_case(
    case: GoldenCase,
    predicates: list[Predicate],
    report: Report | None = None,
    *,
    today: date | None = None,
) -> CaseScore:
    report = (
        report if report is not None else analyse(case.profile, predicates, today=today)
    )
    score = CaseScore(
        case_id=case.case_id,
        split=case.split,
        expected=len(case.expected),
        found=len(report.findings),
        blocked=blocked_reasons(case, predicates),
    )

    used: set[int] = set()
    for index, expected in enumerate(case.expected):
        key = _expected_key(case, index)
        candidates = [
            (position, finding)
            for position, finding in enumerate(report.findings)
            if position not in used and _finding_key(finding) == key
        ]
        # Prefer the finding that cites both labelled provisions.
        exact = [(p, f) for p, f in candidates if _citations_match(f, expected)]
        chosen = exact or candidates
        if chosen:
            position, finding = chosen[0]
            used.add(position)
            score.matched += 1
            if _citations_match(finding, expected):
                score.citation_exact += 1
            continue

        same_laws = [
            (position, finding)
            for position, finding in enumerate(report.findings)
            if position not in used
            and finding.category is expected.category
            and _law_pair(law for law in (expected.law_a, expected.law_b))
            == _law_pair(provision.law for provision in finding.provisions)
        ]
        if same_laws:
            position, finding = same_laws[0]
            used.add(position)
            score.wrong_label.append(
                f"{expected.label.value} expected, engine said {finding.label.value} "
                f"({expected.provision_a} vs {expected.provision_b})"
            )
        score.missed.append(
            f"{expected.label.value} {expected.law_a.value}/{expected.law_b.value} "
            f"({expected.provision_a} vs {expected.provision_b})"
        )

    matched_pairs = {_expected_key(case, i) for i, _ in enumerate(case.expected)}
    # An axis is a rule plus a law pair. A case that labels children consent on
    # CCPA x DPDP has said nothing about erasure on the same laws.
    labelled_axes = {
        (expected.category, _law_pair((expected.law_a, expected.law_b)))
        for expected in case.expected
    }
    for position, finding in enumerate(report.findings):
        if position in used:
            continue
        description = f"{finding.label.value} " + " vs ".join(
            f"{p.citation}" for p in finding.provisions
        )
        if _finding_key(finding) in matched_pairs:
            score.duplicates += 1
        elif (_finding_key(finding)[0], _finding_key(finding)[2]) not in labelled_axes:
            # A pair nobody labelled. The golden set does not claim the engine
            # should stay silent about it: for an India profile the DPDP Act's
            # own erasure right against the DPDP Rules floor is a real axis the
            # cases never enumerate. Counted separately, and also counted as a
            # false positive in the strict precision, so neither view hides.
            score.unlabelled.append(description)
        else:
            score.spurious.append(description)
    return score


# --------------------------------------------------------------------------- #
# Aggregation
# --------------------------------------------------------------------------- #
@dataclass
class SplitScore:
    split: str
    cases: int = 0
    cases_with_expectations: int = 0
    silent_cases: int = 0
    silent_correct: int = 0
    expected: int = 0
    found: int = 0
    matched: int = 0
    citation_exact: int = 0
    duplicates: int = 0
    spurious: int = 0
    unlabelled: int = 0
    missed: int = 0
    wrong_label: int = 0
    exact_cases: int = 0
    blocked_cases: int = 0

    @property
    def tp(self) -> int:
        return self.matched

    @property
    def fp_strict(self) -> int:
        return self.spurious + self.duplicates + self.unlabelled + self.wrong_label

    @property
    def fn(self) -> int:
        return self.missed

    @staticmethod
    def _ratio(numerator: float, denominator: float) -> float | None:
        return None if denominator == 0 else round(numerator / denominator, 4)

    @property
    def precision_strict(self) -> float | None:
        return self._ratio(self.tp, self.tp + self.fp_strict)

    @property
    def precision_dedup(self) -> float | None:
        return self._ratio(
            self.tp, self.tp + self.spurious + self.unlabelled + self.wrong_label
        )

    @property
    def precision_labelled(self) -> float | None:
        """Precision over the axes the cases actually label.

        A finding that contradicts its label is a false positive here, because
        the engine asserted something the annotation denies. Findings on axes
        nobody labelled are excluded here and included above, so a reader can
        see annotation coverage and error rate apart rather than one number
        standing in for the other.
        """
        return self._ratio(self.tp, self.tp + self.spurious + self.wrong_label)

    @property
    def recall(self) -> float | None:
        return self._ratio(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float | None:
        p, r = self.precision_strict, self.recall
        if p is None or r is None or p + r == 0:
            return None
        return round(2 * p * r / (p + r), 4)

    @property
    def citation_rate(self) -> float | None:
        return self._ratio(self.citation_exact, self.matched)

    def as_dict(self) -> dict:
        return {
            "split": self.split,
            "cases": self.cases,
            "cases_with_expectations": self.cases_with_expectations,
            "silent_cases": self.silent_cases,
            "silent_correct": self.silent_correct,
            "expected_findings": self.expected,
            "engine_findings": self.found,
            "true_positives": self.tp,
            "false_positives": self.fp_strict,
            "false_positives_labelled": self.spurious + self.wrong_label,
            "false_negatives": self.fn,
            "duplicates": self.duplicates,
            "spurious": self.spurious,
            "unlabelled": self.unlabelled,
            "wrong_label": self.wrong_label,
            "precision_strict": self.precision_strict,
            "precision_dedup": self.precision_dedup,
            "precision_labelled": self.precision_labelled,
            "recall": self.recall,
            "f1": self.f1,
            "citation_exact": self.citation_exact,
            "citation_rate": self.citation_rate,
            "exact_cases": self.exact_cases,
            "blocked_cases": self.blocked_cases,
        }


@dataclass
class EvalResult:
    cases: list[CaseScore]
    splits: dict[str, SplitScore]
    overall: SplitScore
    predicates: int

    def as_dict(self) -> dict:
        return {
            "predicates_in_input": self.predicates,
            "overall": self.overall.as_dict(),
            "splits": {name: score.as_dict() for name, score in self.splits.items()},
            "cases": [
                {
                    "case_id": c.case_id,
                    "split": c.split,
                    "expected": c.expected,
                    "found": c.found,
                    "matched": c.matched,
                    "citation_exact": c.citation_exact,
                    "duplicates": c.duplicates,
                    "verdict": c.label,
                    "missed": c.missed,
                    "spurious": c.spurious,
                    "unlabelled": c.unlabelled,
                    "wrong_label": c.wrong_label,
                    "blocked": c.blocked,
                }
                for c in self.cases
            ],
        }


def _accumulate(target: SplitScore, case: CaseScore) -> None:
    target.cases += 1
    target.expected += case.expected
    target.found += case.found
    target.matched += case.matched
    target.citation_exact += case.citation_exact
    target.duplicates += case.duplicates
    target.spurious += len(case.spurious)
    target.unlabelled += len(case.unlabelled)
    target.missed += len(case.missed)
    target.wrong_label += len(case.wrong_label)
    if case.expected:
        target.cases_with_expectations += 1
    else:
        target.silent_cases += 1
        if not (case.spurious or case.unlabelled):
            target.silent_correct += 1
    if case.verdict_exact:
        target.exact_cases += 1
    if case.blocked:
        target.blocked_cases += 1


def score_cases(
    cases: Iterable[GoldenCase],
    predicates: list[Predicate],
    *,
    splits: tuple[str, ...] = ("dev", "test"),
    today: date | None = None,
    reports: Mapping[str, Report] | None = None,
) -> EvalResult:
    """Score every case, either by running the engine or on supplied reports.

    ``reports`` exists so the B1 baseline (a model that emits findings directly)
    is measured by these exact rules rather than by a second, incomparable scorer.
    """
    scores: list[CaseScore] = []
    per_split = {split: SplitScore(split=split) for split in splits}
    overall = SplitScore(split="all")
    for case in cases:
        report = None if reports is None else reports.get(case.case_id)
        score = score_case(case, predicates, report=report, today=today)
        scores.append(score)
        _accumulate(
            per_split.setdefault(case.split, SplitScore(split=case.split)), score
        )
        _accumulate(overall, score)
    return EvalResult(
        cases=scores,
        splits=per_split,
        overall=overall,
        predicates=len(predicates),
    )
