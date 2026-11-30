"""GDPR: EUR-Lex / Publications Office XHTML -> LawUnit list.

The markup (checked against the real 806 KB file, CELEX 32016R0679) is regular:

    <div class="eli-subdivision" id="art_17">
      <p class="oj-ti-art">Article 17</p>
      <div class="eli-title"><p class="oj-sti-art">Right to erasure ...</p></div>
      <div id="017.001">
        <p class="oj-normal">1. The data subject shall have ... grounds applies:</p>
        <table><tr><td><p class="oj-normal">(a)</p></td>
                   <td><p class="oj-normal">the personal data are no longer ...</p></td>
        ...

Two consequences for the parser:

1. **Enumerators are their own ``<p>``**. ``(a)`` and its sentence are separate
   elements, so the state machine must hold an enumerator open and attach the
   next paragraph to it. A naive "one <p> = one unit" split produces chunks that
   are nothing but ``(a)``.

2. **Recital text is not in ``<p>`` at all** - it sits directly in a table cell,
   so recitals are read with ``get_text()`` and the leading ``(12)`` stripped.

Anything unnumbered after a point is a continuation (e.g. Art. 6(1) "Point (f) of
the first subparagraph shall not apply..."). It is appended to the open unit.
"""

from __future__ import annotations

import re
import warnings
from typing import Iterable

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from statuteradar.ingest.provisions import (
    LawUnit,
    make_unit,
    prune_parents,
    tidy_heading,
)
from statuteradar.ingest.textnorm import normalise
from statuteradar.schemas import LawCode

ARTICLE_ID = re.compile(r"^art_(\d+)$")
RECITAL_ID = re.compile(r"^rct_(\d+)$")
PARAGRAPH = re.compile(r"^(\d{1,2})\.\s*(.*)$")
ENUMERATOR = re.compile(r"^\(([a-z]{1,3}|\d{1,3})\)\s*(.*)$")
SECTION_CLASS = re.compile(r"^oj-ti-section-(\d+)$")

EXPECTED_ARTICLES = 99
EXPECTED_RECITALS = 173


def _soup(markup: str) -> BeautifulSoup:
    """Parse XHTML without the HTML-parser warning.

    The file is well-formed XHTML, but its entities (``&nbsp;`` & co.) are
    declared in a DTD that is not fetched, so a strict XML parse can fail on the
    first unknown entity. lxml's HTML parser is tolerant and keeps every ``id``,
    which is all this parser needs.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        return BeautifulSoup(markup, "lxml")


def _class_text(node) -> str:
    return " ".join(node.get("class") or [])


def _ancestry(node) -> tuple[str, ...]:
    """Chapter and section headings that enclose an article.

    Walks backwards to the nearest heading of each ``oj-ti-section-N`` class and
    keeps them in document order, so Article 17 inside Chapter III / Section 3
    carries both, and an article outside any section carries only the chapter.
    """
    found: dict[int, str] = {}
    for previous in node.find_all_previous("p"):
        match = SECTION_CLASS.match(_class_text(previous))
        if not match:
            continue
        level = int(match.group(1))
        if level in found:
            continue
        text = tidy_heading(previous.get_text(" ", strip=True))
        if text:
            found[level] = text
    return tuple(found[level] for level in sorted(found))


class _Item:
    """A paragraph or point being accumulated."""

    __slots__ = ("level", "label", "paragraph", "parts")

    def __init__(self, level: int, label: str | None, paragraph: str | None) -> None:
        self.level = level
        self.label = label
        self.paragraph = paragraph
        self.parts: list[str] = []

    def add(self, text: str) -> None:
        if text:
            self.parts.append(text)

    @property
    def text(self) -> str:
        return normalise(" ".join(self.parts))


def _items(article) -> list[_Item]:
    """Read one article's paragraphs and points in document order."""
    items: list[_Item] = []
    paragraph: str | None = None

    for node in article.find_all("p"):
        cls = _class_text(node)
        if cls in ("oj-ti-art", "oj-sti-art"):
            continue
        text = normalise(node.get_text(" ", strip=True))
        if not text:
            continue

        head = PARAGRAPH.match(text)
        if head:
            paragraph = head.group(1)
            item = _Item(2, paragraph, paragraph)
            item.add(head.group(2))
            items.append(item)
            continue

        enum = ENUMERATOR.match(text)
        if enum:
            # "(a) the personal data ..." (inline) or just "(a)" (own cell).
            # A numeric enumerator with no open paragraph is a numbered item of its
            # own, which is how Article 4's definitions are laid out: (1) ... (26),
            # with (a)/(b) nested inside a definition. Without this, every
            # definition's (a) collided on the key art_4_a.
            label = enum.group(1)
            if label.isdigit():
                # A numbered enumerator opens an item of its own; it is never a
                # sub-point of the previous number.
                paragraph = label
                item = _Item(2, label, label)
            else:
                item = _Item(3, label, paragraph)
            item.add(enum.group(2))
            items.append(item)
            continue

        if items:
            items[-1].add(text)
        else:
            items.append(_Item(1, None, None))
            items[-1].add(text)

    return items


def _article_units(article, number: int) -> list[LawUnit]:
    title = ""
    for node in article.find_all("p", class_="oj-sti-art"):
        title = tidy_heading(node.get_text(" ", strip=True))
        if title:
            break
    if not title:
        for node in article.find_all("p", class_="oj-ti-art"):
            title = tidy_heading(node.get_text(" ", strip=True))
            break

    hierarchy = (*_ancestry(article), f"Article {number}")
    is_definition = "definition" in title.lower()
    items = _items(article)

    if not items:
        body = normalise(article.get_text(" ", strip=True))
        if not body:
            return []
        return [
            make_unit(
                law=LawCode.GDPR,
                root_key=f"art_{number}",
                unit_key=f"art_{number}",
                parent_key=None,
                level=1,
                sequence_label=None,
                citation=f"GDPR Art. {number}",
                citation_short=f"Art. {number}",
                hierarchy=hierarchy,
                text=body,
                is_definition=is_definition,
            )
        ]

    units: list[LawUnit] = []
    for item in items:
        text = item.text
        if len(text) < 2:
            continue
        # "For the purposes of this Regulation:" is a stem, not an obligation.
        # Keeping it would add a 36-character chunk that retrieves nothing useful.
        if item.level == 1 and len(text) < 40:
            continue
        if item.level == 1:
            key, parent = f"art_{number}", None
            citation, short = f"GDPR Art. {number}", f"Art. {number}"
        elif item.level == 2:
            key = f"art_{number}_{item.label}"
            parent = f"art_{number}"
            citation = f"GDPR Art. {number}({item.label})"
            short = f"Art. {number}({item.label})"
        else:
            if item.paragraph:
                key = f"art_{number}_{item.paragraph}_{item.label}"
                parent = f"art_{number}_{item.paragraph}"
                citation = f"GDPR Art. {number}({item.paragraph})({item.label})"
                short = f"Art. {number}({item.paragraph})({item.label})"
            else:
                key = f"art_{number}_{item.label}"
                parent = f"art_{number}"
                citation = f"GDPR Art. {number}({item.label})"
                short = f"Art. {number}({item.label})"

        units.append(
            make_unit(
                law=LawCode.GDPR,
                root_key=f"art_{number}",
                unit_key=key,
                parent_key=parent,
                level=item.level,
                sequence_label=item.label,
                citation=citation,
                citation_short=short,
                hierarchy=hierarchy,
                text=text,
                is_definition=is_definition,
            )
        )
    return prune_parents(units)


def _recital_units(soup: BeautifulSoup) -> list[LawUnit]:
    units: list[LawUnit] = []
    for node in soup.find_all(id=RECITAL_ID):
        number = RECITAL_ID.match(node.get("id", "")).group(1)
        text = normalise(node.get_text(" ", strip=True))
        text = re.sub(rf"^\({number}\)\s*", "", text)
        if len(text) < 2:
            continue
        units.append(
            make_unit(
                law=LawCode.GDPR,
                root_key=f"rct_{number}",
                unit_key=f"rct_{number}",
                parent_key=None,
                level=1,
                sequence_label=number,
                citation=f"GDPR Recital {number}",
                citation_short=f"Recital {number}",
                hierarchy=("Preamble", f"Recital {number}"),
                text=text,
            )
        )
    return units


def parse(markup: str) -> list[LawUnit]:
    """Articles first (they are the operative text), then recitals."""
    soup = _soup(markup)
    units: list[LawUnit] = []
    for node in soup.find_all(id=ARTICLE_ID):
        number = int(ARTICLE_ID.match(node.get("id", "")).group(1))
        units.extend(_article_units(node, number))
    units.extend(_recital_units(soup))
    return units


def article_numbers(units: Iterable[LawUnit]) -> list[int]:
    numbers = {
        int(unit.root_key.split("_")[1])
        for unit in units
        if unit.root_key.startswith("art_")
    }
    return sorted(numbers)


def recital_numbers(units: Iterable[LawUnit]) -> list[int]:
    numbers = {
        int(unit.root_key.split("_")[1])
        for unit in units
        if unit.root_key.startswith("rct_")
    }
    return sorted(numbers)
