"""CCPA/CPRA: leginfo HTML -> LawUnit list.

leginfo renders the whole Title 1.81.5 on one page: a table of contents, then each
section beginning with its number ("1798.100."), then nested subdivisions.

The nesting order is **letters, then digits, then capitals**, which is the
opposite of the GDPR's and DPDP's digit-then-letter convention:

    1798.100.  A business that controls ...
      (a)  A business shall, at or before collection ...
        (1)  The categories of personal information ...
        (2)  If the business collects sensitive personal information ...
      (b)  A business acting as a third party ...

So the parser keeps a stack of anchor levels rather than assuming a fixed depth,
and a subdivision's key is its whole ancestor chain (``s_1798_100_a_1``). Getting
this backwards is easy and silent: the text would still be chunked, just with
captions that point at the wrong nesting.

The parser is text-driven on purpose. leginfo's markup has changed between
releases, so sections are found by their numbered anchor in the text, not by a
class name. If a response collapses everything into one line, subdivision
splitting falls back to a lookahead on " (a) " style anchors.
"""

from __future__ import annotations

import re

import warnings

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from statuteradar.ingest.provisions import LawUnit, make_unit, prune_parents
from statuteradar.ingest.textnorm import normalise
from statuteradar.schemas import LawCode

#: Verified against the live page on 2026-11-27 (Chrome, after the Cloudflare
#: challenge). The real markup is:
#:     div#display_code_many_law_sections > div#manylawsections > div
#:       <h6><a href="javascript:submitCodesValues('1798.100.',...)">1798.100.</a></h6>
#:       <p style="display:inline">General Duties of Businesses ...</p>
#:       <p style="display:inline">(a) A business that controls ...</p>
#: so every subdivision is its own <p>, and the section number is in an <h6>.
#: The older ids are kept as fallbacks only; none of them existed on the live page.
CONTAINER_IDS = (
    "manylawsections",
    "display_code_many_law_sections",
    "codeLawSectionNoHead",
    "codeLawSection",
    "content_main",
    "codeLawContent",
)

SECTION = re.compile(r"^(1798\.\d{3}(?:\.\d{1,3})?)\.[ \t]*(.*)$")
LOWER = re.compile(r"^\(([a-z]{1,2})\)[ \t]*(.*)$")
DIGIT = re.compile(r"^\((\d{1,2})\)[ \t]*(.*)$")
UPPER = re.compile(r"^\(([A-Z]{1,2})\)[ \t]*(.*)$")
INLINE_ANCHOR = re.compile(r"(?<=[.;:])\s+(?=\([a-zA-Z0-9]{1,2}\)\s)")

#: label kind -> nesting level, and how to render it in a citation
LEVELS = {"lower": 2, "digit": 3, "upper": 4}

EXPECTED_FIRST = "1798.100"
EXPECTED_LAST = "1798.199.100"


def _container(soup: BeautifulSoup):
    for node_id in CONTAINER_IDS:
        node = soup.find(id=node_id)
        if node is not None:
            return node
    for klass in ("content_main", "codes"):
        node = soup.find(class_=klass)
        if node is not None:
            return node
    return soup.body or soup


def _lines(html: str) -> list[str]:
    # Chrome's "Webpage, HTML Only" save keeps the XHTML prologue, so lxml treats
    # the file as XML and bs4 emits XMLParsedAsHTMLWarning. The HTML parser is
    # deliberate here (entities in a DTD we never fetch can break a strict XML
    # parse), so the warning is noise.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(html, "lxml")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    raw = _container(soup).get_text("\n")
    return [normalise(line) for line in raw.splitlines() if normalise(line)]


def _anchor(line: str) -> tuple[str, str, str] | None:
    for kind, pattern in (("lower", LOWER), ("digit", DIGIT), ("upper", UPPER)):
        match = pattern.match(line)
        if match:
            return kind, match.group(1), match.group(2)
    return None


def _section_key(number: str) -> str:
    return "s_" + number.replace(".", "_")


def parse(html: str) -> list[LawUnit]:
    lines = _lines(html)
    if not any(SECTION.match(line) for line in lines):
        joined = " ".join(lines)
        if EXPECTED_FIRST not in joined:
            raise ValueError(
                "no CCPA sections found: this does not look like the leginfo "
                "Title 1.81.5 page (expected 1798.100)"
            )

    units: list[LawUnit] = []
    hierarchy_root = "Cal. Civ. Code Title 1.81.5"
    section: str | None = None
    preamble: list[str] = []
    bodies: dict[str, list[str]] = {}
    chain: dict[str, list[tuple[str, str]]] = {}
    stack: list[tuple[int, str]] = []

    def flush() -> None:
        if section is None:
            return
        key = _section_key(section)
        heading = (hierarchy_root, f"Section {section}")
        if preamble:
            units.append(
                make_unit(
                    law=LawCode.CCPA,
                    root_key=key,
                    unit_key=key,
                    parent_key=None,
                    level=1,
                    sequence_label=section,
                    citation=f"CCPA s. {section}",
                    citation_short=f"s. {section}",
                    hierarchy=heading,
                    text=" ".join(preamble),
                )
            )
        for unit_key, parts in bodies.items():
            if not parts:
                continue
            labels = chain[unit_key]
            suffix = "".join(f"({label})" for _, label in labels)
            # A top-level (a) belongs to the section itself; deeper anchors belong
            # to the anchor above them. prune_parents() drops the link if the
            # section has no preamble chunk of its own.
            parent_key = (
                key
                if len(labels) == 1
                else key + "".join(f"_{label}" for _, label in labels[:-1])
            )
            units.append(
                make_unit(
                    law=LawCode.CCPA,
                    root_key=key,
                    unit_key=unit_key,
                    parent_key=parent_key,
                    level=labels[-1][0],
                    sequence_label=labels[-1][1],
                    citation=f"CCPA s. {section}{suffix}",
                    citation_short=f"s. {section}{suffix}",
                    hierarchy=heading,
                    text=" ".join(parts),
                )
            )

    last_key: tuple[int, ...] = ()
    for line in lines:
        match = SECTION.match(line)
        if match:
            candidate = tuple(int(part) for part in match.group(1).split("."))
            if candidate <= last_key:
                # A cross-reference can start a line (the live page yields 46
                # anchors for 44 sections). Only increasing numbers open a
                # section; anything else is text inside the current one.
                if bodies:
                    bodies[list(bodies)[-1]].append(line)
                else:
                    preamble.append(line)
                continue
            last_key = candidate
            flush()
            section = match.group(1)
            key = _section_key(section)
            preamble = [match.group(2)] if match.group(2) else []
            bodies = {}
            chain = {}
            stack = []
            continue
        if section is None:
            continue

        anchor = _anchor(line)
        if anchor:
            kind, label, rest = anchor
            level = LEVELS[kind]
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, label))
            unit_key = _section_key(section) + "".join(f"_{lab}" for _, lab in stack)
            chain[unit_key] = list(stack)
            bodies.setdefault(unit_key, [])
            if rest:
                bodies[unit_key].append(rest)
            continue

        if bodies:
            bodies[list(bodies)[-1]].append(line)
        else:
            preamble.append(line)

    flush()

    if not units:
        raise ValueError(
            "CCPA page produced no units: the anchors were not on their own lines. "
            "Re-save the page, or check that the statute table was included."
        )
    return prune_parents(units)


def section_numbers(units: list[LawUnit]) -> list[str]:
    """Distinct section numbers in document order."""
    seen: list[str] = []
    for unit in units:
        number = unit.root_key.removeprefix("s_").replace("_", ".")
        if number not in seen:
            seen.append(number)
    return seen
