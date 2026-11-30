"""Text normalisation shared by every parser.

Analogy: each source arrives speaking a different dialect of whitespace. EUR-Lex
indents with non-breaking spaces, a PDF inserts a space between every glyph run,
and the Gazette PDF interleaves two scripts. Normalising first means the parsers
can be written against one dialect: single spaces, no soft hyphens, no Devanagari.
"""

from __future__ import annotations

import re
import unicodedata

DEVANAGARI = re.compile(r"[\u0900-\u097F]")

_SPACE_FIXES = {
    "\u00a0": " ",  # no-break space
    "\u2007": " ",
    "\u202f": " ",
    "\u2009": " ",
    "\u200b": "",  # zero-width space
    "\ufeff": "",  # BOM
    "\u00ad": "",  # soft hyphen
    "\ufb01": "fi",
    "\ufb02": "fl",
}

_LIGATURES = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
}


def normalise(text: str) -> str:
    """NFKC, unify quotes/dashes, collapse every whitespace run to one space."""
    text = unicodedata.normalize("NFKC", text)
    for bad, good in _SPACE_FIXES.items():
        if bad in text:
            text = text.replace(bad, good)
    for bad, good in _LIGATURES.items():
        if bad in text:
            text = text.replace(bad, good)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    return text.strip()


def has_devanagari(text: str) -> bool:
    return DEVANAGARI.search(text) is not None


def drop_devanagari_lines(lines: list[str]) -> tuple[list[str], int]:
    """The DPDP Rules PDF is bilingual: English and Hindi run in parallel.

    Keeping Hindi would duplicate every obligation and wreck retrieval, so any
    line containing a Devanagari code point is dropped whole. Returns the kept
    lines and how many were dropped, so the ingest report can show the number
    instead of hiding it.
    """
    kept = [line for line in lines if not has_devanagari(line)]
    return kept, len(lines) - len(kept)


def dehyphenate(line: str) -> str:
    """Rejoin a word broken across a line: 'process-\\ning' -> 'processing'."""
    return re.sub(r"(\w)-\s+(\w)", r"\1\2", line)
