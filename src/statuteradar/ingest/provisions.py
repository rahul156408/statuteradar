"""LawUnit - one addressable piece of law with everything a citation needs.

Analogy: a statute is a set of nested boxes. This module flattens the boxes into
labelled drawers: each drawer knows its full address ("GDPR Art. 17(1)(a)"), the
text inside it, and which drawer is its parent. Chunking then only has to decide
how much text a drawer is allowed to hold.

Deliberately dumb: no retrieval, no model, no interpretation. Structured text in,
structured units out, every unit traceable to a character range.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from statuteradar.schemas import LawCode

#: Coarse, deterministic tags. Cheap to compute, easy to explain to a reviewer,
#: and used only to pre-filter candidate pairs in Phase 5 - never to decide a
#: verdict.
TOPIC_RULES: dict[str, tuple[str, ...]] = {
    "erasure": ("eras", "delet", "right to be forgotten", "destroy"),
    "retention": ("retain", "retention", "storage limitation", "no longer necessary"),
    "consent": ("consent",),
    "children": ("child", "parental", "minor", "age of eighteen"),
    "cross_border": ("transfer", "third country", "cross-border", "adequacy"),
    "breach": ("breach", "notify the board", "personal data breach"),
    "access": ("access", "portab"),
    "security": ("security", "encrypt", "safeguard"),
    "dpo": ("data protection officer", "grievance officer"),
    "assessment": ("impact assessment", "dpia", "significant harm"),
    "notice": ("notice", "inform", "transparen"),
    "accountability": ("record", "accountab", "demonstrate compliance"),
}


@dataclass(frozen=True)
class LawUnit:
    law: LawCode
    #: the enclosing article/section/rule/recital/schedule, e.g. "art_17"
    root_key: str
    #: globally unique within the law, e.g. "art_17_1_a"
    unit_key: str
    #: parent unit, e.g. "art_17_1"; None for a whole article
    parent_key: str | None
    #: 1 = article/section/rule, 2 = paragraph/sub-rule, 3 = point/clause
    level: int
    sequence_label: str | None
    citation: str
    citation_short: str
    hierarchy: tuple[str, ...]
    text: str
    is_definition: bool = False
    topics: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError(f"{self.unit_key}: empty text")


def guess_topics(text: str) -> tuple[str, ...]:
    """Keyword tagging. Intentionally conservative: a miss costs a candidate
    pair, a false hit costs only compute."""
    lowered = text.lower()
    hits = [
        topic
        for topic, needles in TOPIC_RULES.items()
        if any(needle in lowered for needle in needles)
    ]
    return tuple(sorted(hits))


def make_unit(
    *,
    law: LawCode,
    root_key: str,
    unit_key: str,
    parent_key: str | None,
    level: int,
    sequence_label: str | None,
    citation: str,
    citation_short: str,
    hierarchy: tuple[str, ...],
    text: str,
    is_definition: bool = False,
) -> LawUnit:
    cleaned = " ".join(text.split())
    return LawUnit(
        law=law,
        root_key=root_key,
        unit_key=unit_key,
        parent_key=parent_key,
        level=level,
        sequence_label=sequence_label,
        citation=citation,
        citation_short=citation_short,
        hierarchy=hierarchy,
        text=cleaned,
        is_definition=is_definition,
        topics=guess_topics(cleaned),
    )


ROMAN = re.compile(r"^[IVXLC]+$")


def prune_parents(units: list[LawUnit]) -> list[LawUnit]:
    """Drop parent links that point at a unit this document never produced.

    A point's parent is its paragraph, but Article 17 has no unnumbered lead
    paragraph, so ``art_17`` exists only as a key, never as a chunk. Leaving the
    link in place gives the retriever a ``parent_chunk_id`` that resolves to
    nothing, which is worse than no parent at all.
    """
    existing = {unit.unit_key for unit in units}
    pruned: list[LawUnit] = []
    for unit in units:
        if unit.parent_key and unit.parent_key not in existing:
            pruned.append(replace(unit, parent_key=None))
        else:
            pruned.append(unit)
    return pruned


def tidy_heading(text: str) -> str:
    """OJ headings are typeset in caps. Keep acronyms and roman numerals.

    "CHAPTER III" must not become "Chapter Iii", which is what a plain .title()
    does and what an early version of this function produced.
    """
    stripped = " ".join(text.split())
    if not stripped:
        return stripped
    letters = [c for c in stripped if c.isalpha()]
    if not (letters and all(c.isupper() for c in letters)):
        return stripped
    words = [word if ROMAN.match(word) else word.title() for word in stripped.split()]
    return " ".join(words).replace("Gdpr", "GDPR").replace("Dpdp", "DPDP")
