"""DPDP Act 2023 and DPDP Rules 2025: Gazette PDFs -> LawUnit list.

Both documents share a shape: numbered sections/rules, then ``(1)`` sub-units,
then ``(a)`` clauses, with the heading in the left margin (removed and re-attached
by ``pdftext``). Two differences matter:

* the **Rules are bilingual** - every Hindi line is dropped before parsing;
* the **Rules end in seven schedules**, which are not numbered like rules.

Section detection is deliberately strict: a new section is accepted only when its
number is exactly one more than the last one seen. "section 14 of the Telecom
Regulatory Authority Act" inside s. 2 therefore cannot start a phantom section 14.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

from statuteradar.ingest.pdftext import (
    MARGIN_X,
    PageText,
    Word,
    margin_note_for,
    split_page,
)
from statuteradar.ingest.provisions import LawUnit, make_unit, prune_parents
from statuteradar.ingest.textnorm import drop_devanagari_lines, normalise
from statuteradar.schemas import LawCode

SECTION = re.compile(r"^(\d{1,2})\.\s*(.*)$")
SUB_RULE = re.compile(r"^\((\d{1,2})\)\s*(.*)$")
CLAUSE = re.compile(r"^\(([a-z]{1,2})\)\s*(.*)$")
CHAPTER = re.compile(r"^CHAPTER\s+([IVXLC]+)\b\s*(.*)$")
SCHEDULE = re.compile(
    r"^(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH)\s+SCHEDULE\.?$", re.I
)
ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh")

EXPECTED_ACT_SECTIONS = 44
EXPECTED_RULES = 23
EXPECTED_SCHEDULES = 7


@dataclass
class Line:
    text: str
    note: str | None = None


@dataclass
class PdfStats:
    pages: int = 0
    devanagari_lines_dropped: int = 0
    margin_words_dropped: int = 0
    header_words_dropped: int = 0
    lines_kept: int = 0


@dataclass
class _Draft:
    """A section/rule/schedule while its lines are still arriving."""

    number: str
    heading: str | None = None
    chapter: str | None = None
    preamble: list[str] = field(default_factory=list)
    subs: dict[str, list[str]] = field(default_factory=dict)
    clauses: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    order: list[tuple[int, str, str]] = field(default_factory=list)
    #: the sub-rule that clauses currently belong to. Tracked separately from the
    #: last opened item, because after (a) the last item is a clause, and reading
    #: the parent off it sent every later clause to the section root (r_2_b).
    current_sub: str = ""

    def add_text(self, text: str) -> None:
        if not text:
            return
        if self.order:
            level, sub, clause = self.order[-1]
            if level == 3:
                self.clauses[(sub, clause)].append(text)
            elif level == 2:
                self.subs[sub].append(text)
            else:
                self.preamble.append(text)
        else:
            self.preamble.append(text)

    def open(self, level: int, label: str) -> None:
        if level == 2:
            self.current_sub = label
            self.subs.setdefault(label, [])
            self.order.append((2, label, ""))
        else:
            self.clauses.setdefault((self.current_sub, label), [])
            self.order.append((3, self.current_sub, label))


def read_pages(
    path: Path,
    *,
    margin_x: float = MARGIN_X,
    right_margin_x: float | None = None,
) -> tuple[list[Line], PdfStats]:
    """Extract every page into body lines, dropping headers, then Hindi lines."""
    lines: list[Line] = []
    stats = PdfStats()
    with pdfplumber.open(path) as pdf:
        stats.pages = len(pdf.pages)
        for page in pdf.pages:
            words = [
                Word.from_pdfplumber(w)
                for w in page.extract_words(extra_attrs=["size"])
            ]
            page_text: PageText = split_page(
                words, margin_x=margin_x, right_margin_x=right_margin_x
            )
            stats.margin_words_dropped += page_text.dropped_margin_words
            stats.header_words_dropped += page_text.dropped_header_words
            for top, text in page_text.body:
                lines.append(Line(normalise(text), margin_note_for(page_text, top)))
    stats.lines_kept = len(lines)
    return lines, stats


def drop_hindi(lines: list[Line]) -> tuple[list[Line], int]:
    kept, dropped = drop_devanagari_lines([line.text for line in lines])
    by_text = {line.text: line for line in lines}
    return [by_text[text] for text in kept], dropped


INLINE_SUB = re.compile(r"\((\d{1,2})\)\s*")
HEADING_CAP = 90


def _open_body(draft: _Draft, remainder: str) -> None:
    """Feed the text that followed a section number on the same line.

    A heading and its first sub-section often share one line:

        "1. Short title and commencement. - (1) These rules may be called ..."

    Treating the whole remainder as preamble loses sub-rule (1) entirely, so the
    first ``(n)`` on the line becomes the opening sub-section and anything before
    it is kept as the heading.
    """
    inner = INLINE_SUB.search(remainder)
    if inner is None:
        draft.add_text(remainder)
        return

    lead = remainder[: inner.start()].strip(" .\u2014\u2013-")
    if lead and not draft.heading:
        draft.heading = lead[:HEADING_CAP]
    draft.open(2, inner.group(1))
    draft.add_text(remainder[inner.end() :])


def parse_numbered(
    lines: list[Line],
    *,
    law: LawCode,
    limit: int,
    unit_prefix: str,
    citation_prefix: str,
    short_prefix: str,
) -> list[LawUnit]:
    drafts: dict[str, _Draft] = {}
    order: list[str] = []
    current: _Draft | None = None
    chapter: str | None = None
    last_number = 0

    for line in lines:
        text = line.text.strip()
        if not text:
            continue

        # Schedules are numbered 1..n inside each Schedule. Continuing past this
        # point makes the chain accept a Schedule's list items as "next rule",
        # which silently mislabels them (rules 6-13 of the real corpus were
        # First-Schedule list items before this guard existed).
        if SCHEDULE.match(text):
            break

        chapter_match = CHAPTER.match(text)
        if chapter_match:
            chapter = f"Chapter {chapter_match.group(1)}"
            if chapter_match.group(2):
                chapter = f"{chapter} - {chapter_match.group(2).strip()}"
            continue

        section_match = SECTION.match(text)
        if section_match:
            number = int(section_match.group(1))
            if number == last_number + 1 and number <= limit:
                last_number = number
                key = f"{unit_prefix}_{number}"
                current = _Draft(
                    number=str(number),
                    heading=line.note.rstrip(".") if line.note else None,
                    chapter=chapter,
                )
                drafts[key] = current
                order.append(key)
                _open_body(current, section_match.group(2))
                continue

        if current is None:
            continue

        sub_match = SUB_RULE.match(text)
        if sub_match:
            current.open(2, sub_match.group(1))
            current.add_text(sub_match.group(2))
            continue

        clause_match = CLAUSE.match(text)
        if clause_match:
            current.open(3, clause_match.group(1))
            current.add_text(clause_match.group(2))
            continue

        current.add_text(text)

    units: list[LawUnit] = []
    for key in order:
        draft = drafts[key]
        heading = draft.heading
        hierarchy: tuple[str, ...] = tuple(
            part
            for part in (draft.chapter, f"{citation_prefix} {draft.number}")
            if part
        )
        if heading:
            hierarchy = (*hierarchy[:-1], f"{hierarchy[-1]} - {heading}")

        number = draft.number
        if draft.preamble:
            units.append(
                make_unit(
                    law=law,
                    root_key=key,
                    unit_key=key,
                    parent_key=None,
                    level=1,
                    sequence_label=number,
                    citation=f"{citation_prefix} {number}",
                    citation_short=f"{short_prefix} {number}",
                    hierarchy=hierarchy,
                    text=" ".join(draft.preamble),
                )
            )
        for sub_label, parts in draft.subs.items():
            if not parts:
                continue
            sub_key = f"{key}_{sub_label}"
            units.append(
                make_unit(
                    law=law,
                    root_key=key,
                    unit_key=sub_key,
                    parent_key=key,
                    level=2,
                    sequence_label=sub_label,
                    citation=f"{citation_prefix} {number}({sub_label})",
                    citation_short=f"{short_prefix} {number}({sub_label})",
                    hierarchy=hierarchy,
                    text=" ".join(parts),
                )
            )
        for (sub_label, clause_label), parts in draft.clauses.items():
            if not parts:
                continue
            sub_key = f"{key}_{sub_label}" if sub_label else key
            units.append(
                make_unit(
                    law=law,
                    root_key=key,
                    unit_key=f"{sub_key}_{clause_label}",
                    parent_key=sub_key,
                    level=3,
                    sequence_label=clause_label,
                    citation=(
                        f"{citation_prefix} {number}({sub_label})({clause_label})"
                        if sub_label
                        else f"{citation_prefix} {number}({clause_label})"
                    ),
                    citation_short=(
                        f"{short_prefix} {number}({sub_label})({clause_label})"
                        if sub_label
                        else f"{short_prefix} {number}({clause_label})"
                    ),
                    hierarchy=hierarchy,
                    text=" ".join(parts),
                )
            )
    return prune_parents(units)


def _parse_schedules(lines: list[Line], law: LawCode) -> list[LawUnit]:
    units: list[LawUnit] = []
    current: tuple[int, str] | None = None
    buffer: list[str] = []

    def flush() -> None:
        if current is None:
            return
        index, name = current
        text = " ".join(buffer).strip()
        if not text:
            return
        units.append(
            make_unit(
                law=law,
                root_key=f"sch_{index}",
                unit_key=f"sch_{index}",
                parent_key=None,
                level=1,
                sequence_label=str(index),
                citation=f"DPDP Rules 2025, {name} Schedule",
                citation_short=f"{name} Schedule",
                hierarchy=("Schedules", f"{name} Schedule"),
                text=text,
            )
        )

    for line in lines:
        match = SCHEDULE.match(line.text.strip())
        if match:
            flush()
            index = ORDINALS.index(match.group(1).title()) + 1
            current = (index, match.group(1).title())
            buffer = []
            continue
        if current is not None:
            buffer.append(line.text.strip())
    flush()
    return units


def parse_act(path: Path) -> tuple[list[LawUnit], PdfStats]:
    # The Act prints its marginal notes in BOTH margins; 480 is the right margin
    # as measured on the real file (body max x1 = 478.2, no body word starts
    # past 478).
    lines, stats = read_pages(path, margin_x=MARGIN_X, right_margin_x=480.0)
    lines, dropped = drop_hindi(lines)
    stats.devanagari_lines_dropped = dropped
    units = parse_numbered(
        lines,
        law=LawCode.DPDP_ACT,
        limit=EXPECTED_ACT_SECTIONS,
        unit_prefix="s",
        citation_prefix="DPDP Act 2023, s.",
        short_prefix="s.",
    )
    return units, stats


def parse_rules(path: Path) -> tuple[list[LawUnit], PdfStats]:
    # margin_x=0: the Rules PDF has no marginal notes, and cutting at 114 would
    # remove the rule numbers themselves (they sit at x0 ~= 96).
    lines, stats = read_pages(path, margin_x=0.0)
    lines, dropped = drop_hindi(lines)
    stats.devanagari_lines_dropped = dropped
    units = parse_numbered(
        lines,
        law=LawCode.DPDP_RULES,
        limit=EXPECTED_RULES,
        unit_prefix="r",
        citation_prefix="DPDP Rules 2025, r.",
        short_prefix="r.",
    )
    units.extend(_parse_schedules(lines, LawCode.DPDP_RULES))
    return units, stats
