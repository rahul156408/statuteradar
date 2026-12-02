"""Phase 4 add-on - a blind annotation kit and the label files it exchanges.

`docs/GOLDEN_GUIDE.md` section 5 asks for a second annotator and a Cohen's kappa.
A kappa is computed over two files of labels for the *same* items, so handing a
second person `data/golden/cases.jsonl` cannot produce one: every line already
carries the expected label, the rationale, and (in several cases) a case id that
names the answer - `case_traffic_at_floor_365d` tells the annotator that the
declared horizon sits exactly on the floor.

This module builds the three artefacts that make the flow possible:

| artefact | who sees it | what it contains |
| --- | --- | --- |
| ``data/annotation/sheet.jsonl`` | annotator B | profile facts, verbatim provision text, the axis under judgement |
| ``data/annotation/sheet.html`` | annotator B | the same, as a self-contained worksheet that exports a label file |
| ``data/annotation/annotator_a.jsonl`` | the coordinator | annotator A's existing labels, keyed by the same item ids |

Stripped from everything annotator B sees: the verdict, the rationale, the
case id, the case notes, and the engine's report (the kit never runs the engine).
Kept, because it is the task: the structured profile and the two provisions'
text, quoted from the ingested corpus rather than retyped.

What this cannot fix is stated where it applies: the *set of axes* comes from
annotator A's labels, so B is told which law pairs are in scope for a case and
judges only the verdict. Coverage of axes nobody labelled is therefore still
unmeasured, exactly as `docs/results/eval.md` says.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from statuteradar.schemas import GoldenCase

ANNOTATOR_A = "annotator_a"
ANNOTATOR_B = "annotator_b"

#: Verdicts annotator B may give. UNSURE is deliberately not a verdict: it is
#: excluded from kappa and reported as its own rate, so "I could not decide"
#: never counts as agreement with anything.
VERDICTS = ("CONFLICT", "COMPATIBLE", "INDEPENDENT")
UNSURE = "UNSURE"

ERASURE = "erasure_vs_retention"
CHILDREN = "children_consent"

UNCOMPARABLE_MULTI = (
    "This case declares more than one retention category, and ExpectedFinding has "
    "no data_category field, so this verdict cannot be keyed to one cell. Kept "
    "for adjudication, excluded from the item kappa."
)
UNCOMPARABLE_NO_HORIZON = (
    "The case declares no retention period for the axis, so there is no horizon "
    "to key this verdict to. Excluded from the item kappa."
)


@dataclass(frozen=True)
class Item:
    """One annotation cell: a case, a data category and two provisions."""

    item_id: str
    alias: str
    case_id: str
    category: str
    data_category: str | None
    law_a: str
    provision_a: str
    law_b: str
    provision_b: str
    comparable: bool
    reference_label: str | None = None
    note: str = ""

    def reference_row(self) -> dict:
        return {
            "annotator": ANNOTATOR_A,
            "item_id": self.item_id,
            "case_id": self.case_id,
            "alias": self.alias,
            "category": self.category,
            "data_category": self.data_category,
            "law_a": self.law_a,
            "provision_a": self.provision_a,
            "law_b": self.law_b,
            "provision_b": self.provision_b,
            "label": self.reference_label,
            "comparable": self.comparable,
            "note": self.note,
        }


def item_id_for(
    case_id: str,
    category: str,
    data_category: str | None,
    provision_a: str,
    provision_b: str,
) -> str:
    """Opaque, stable id for a cell.

    Opaque because a readable id would leak the case name into the worksheet;
    stable because annotator B's exported file has to join annotator A's without
    a lookup table that could drift. Both sides call this one function.
    """

    raw = "|".join([case_id, category, data_category or "", provision_a, provision_b])
    return "i_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def declared_retention(case: GoldenCase) -> dict[str, int]:
    return {period.category.value: period.days for period in case.profile.retention}


def case_aliases(cases: Sequence[GoldenCase]) -> dict[str, str]:
    """``Case 01``.. in `case_id` order, so the id never reaches the sheet."""

    ordered = sorted(case.case_id for case in cases)
    return {
        case_id: f"Case {position:02d}" for position, case_id in enumerate(ordered, 1)
    }


def _cell_categories(case: GoldenCase, category: str) -> list[str | None]:
    """Which data categories a cell is judged per.

    Children's consent is about ages, not retention, so it has exactly one cell.
    Erasure is judged per declared retention period: with one period that is one
    cell; with several (the mixed case) each category needs its own verdict,
    because the profile declares a different horizon for each.
    """

    if category == CHILDREN:
        return ["children_data"]
    categories = list(declared_retention(case))
    return categories or [None]


def reference_items(cases: Sequence[GoldenCase]) -> list[Item]:
    """Annotator A's labels, keyed the way the sheet keys its cells."""

    aliases = case_aliases(cases)
    items: list[Item] = []
    seen: dict[str, int] = {}
    for case in cases:
        categories = list(declared_retention(case))
        for expected in case.expected:
            category = expected.category.value
            if category == CHILDREN:
                data_category: str | None = "children_data"
                comparable, note = True, ""
            elif len(categories) == 1:
                data_category, comparable, note = categories[0], True, ""
            else:
                data_category = None
                comparable = False
                note = (
                    UNCOMPARABLE_MULTI
                    if len(categories) > 1
                    else UNCOMPARABLE_NO_HORIZON
                )
            # Two rows can share an id only when the data category is unknown - the
            # multi-category case, whose two verdicts sit on one law pair. They are
            # excluded from the metric anyway, so an ordinal keeps the file keyable
            # without inventing a category.
            item_id = item_id_for(
                case.case_id,
                category,
                data_category,
                expected.provision_a,
                expected.provision_b,
            )
            seen[item_id] = seen.get(item_id, 0) + 1
            if seen[item_id] > 1:
                item_id = f"{item_id}-{seen[item_id]}"
            items.append(
                Item(
                    item_id=item_id,
                    alias=aliases[case.case_id],
                    case_id=case.case_id,
                    category=category,
                    data_category=data_category,
                    law_a=expected.law_a.value,
                    provision_a=expected.provision_a,
                    law_b=expected.law_b.value,
                    provision_b=expected.provision_b,
                    comparable=comparable,
                    reference_label=expected.label.value,
                    note=note,
                )
            )
    return items


def _profile_view(case: GoldenCase) -> dict:
    profile = case.profile
    return {
        "organisation": {
            "name": profile.organisation.name,
            "sector": profile.organisation.sector,
            "employee_band": profile.organisation.employee_band,
            "establishment_countries": list(
                profile.organisation.establishment_countries
            ),
        },
        "user_countries": list(profile.user_countries),
        "processing": [
            {
                "category": entry.category.value,
                "purposes": list(entry.purposes),
                "includes_children": entry.includes_children,
            }
            for entry in profile.processing
        ],
        "storage": [
            {
                "category": entry.category.value,
                "country": entry.country,
                "system": entry.system,
            }
            for entry in profile.storage
        ],
        "retention": [
            {
                "category": period.category.value,
                "days": period.days,
                "reason": period.reason,
            }
            for period in profile.retention
        ],
        "transfers": [
            {
                "category": entry.category.value,
                "from_country": entry.from_country,
                "to_country": entry.to_country,
                "mechanism": entry.mechanism.value,
            }
            for entry in profile.transfers
        ],
        "children": profile.children.model_dump(mode="json"),
    }


def _question(category: str, data_category: str | None, days: int | None) -> str:
    if category == CHILDREN:
        return (
            "Both provisions state the age at which a child can consent to online "
            "processing. Do they conflict, or does the stricter rule satisfy both?"
        )
    horizon = ""
    if data_category and days is not None:
        horizon = (
            f" The profile declares {data_category.replace('_', ' ')} data retained "
            f"for {days} days."
        )
    return (
        "The first provision is a duty to erase on request or necessity; the second "
        "is a minimum retention period. Is there a retention period that satisfies "
        "both instruments, or not?" + horizon
    )


def sheet_cases(
    cases: Sequence[GoldenCase], chunk_texts: Mapping[str, Mapping[str, str]]
) -> list[dict]:
    """The worksheet, as data. One entry per case, one item per cell.

    ``chunk_texts`` maps a citation to ``{"law": ..., "text": ...}``; the text is
    quoted as ingested, so annotator B reads the provision rather than a summary
    of it.
    """

    aliases = case_aliases(cases)
    sheet: list[dict] = []
    for case in sorted(cases, key=lambda item: item.case_id):
        retention = declared_retention(case)
        axes: list = []
        seen: set[tuple[str, str, str]] = set()
        for expected in case.expected:
            key = (
                expected.category.value,
                expected.provision_a,
                expected.provision_b,
            )
            if key in seen:
                continue
            seen.add(key)
            axes.append(expected)

        provisions: dict[str, dict] = {}
        items: list[dict] = []
        for expected in axes:
            for citation in (expected.provision_a, expected.provision_b):
                entry = chunk_texts.get(citation)
                if entry is None:
                    raise KeyError(
                        f"{case.case_id}: {citation!r} is not in the ingested corpus, "
                        "so the kit cannot quote it. Re-run ingestion or fix the "
                        "citation in data/golden/cases.jsonl."
                    )
                provisions[citation] = {
                    "law": entry["law"],
                    "citation": citation,
                    "text": entry["text"],
                }
            for data_category in _cell_categories(case, expected.category.value):
                days = retention.get(data_category or "")
                items.append(
                    {
                        "item_id": item_id_for(
                            case.case_id,
                            expected.category.value,
                            data_category,
                            expected.provision_a,
                            expected.provision_b,
                        ),
                        "category": expected.category.value,
                        "data_category": data_category,
                        "horizon_days": days,
                        "law_a": expected.law_a.value,
                        "provision_a": expected.provision_a,
                        "law_b": expected.law_b.value,
                        "provision_b": expected.provision_b,
                        "question": _question(
                            expected.category.value, data_category, days
                        ),
                    }
                )
        if not items:
            # A case whose correct answer is silence has no cell to label. It is
            # not a worksheet row: showing it with nothing to judge would invite
            # an annotator to invent a verdict for it.
            continue
        item_ids = [item["item_id"] for item in items]
        if len(set(item_ids)) != len(item_ids):
            raise ValueError(
                f"{case.case_id}: two worksheet cells share an item id, so the label "
                "file could not be joined"
            )
        sheet.append(
            {
                "alias": aliases[case.case_id],
                "profile": _profile_view(case),
                "provisions": provisions,
                "items": items,
            }
        )
    return sheet


def references_from_corpus(chunks_path: Path) -> dict[str, dict]:
    """citation -> {law, text}, first occurrence wins, from the ingested chunks."""

    texts: dict[str, dict] = {}
    for line in chunks_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        texts.setdefault(
            row["citation"], {"law": row["law"], "text": row["text"].strip()}
        )
    return texts


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text(body + "\n", encoding="utf-8")


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
