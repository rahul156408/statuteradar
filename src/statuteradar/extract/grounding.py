"""The grounding check: every Predicate's evidence quote must be a substring of
the chunk text it claims to come from.

This is the single most important defence in Phase 3. A 3B model on CPU will
hallucinate quotes that sound right but are not in the text. The engine in
Phase 5 quotes these back to a user; an ungrounded quote is a lie with a
citation number on it.

The check is deliberately dumb: normalise whitespace, then substring. No fuzzy
matching, no embedding similarity. If the model cannot reproduce the words, the
predicate is rejected. Fuzzy matching would let the model paraphrase and then
claim it quoted, which is exactly the failure mode we are trying to catch.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_WS = re.compile(r"\s+")


def normalise(text: str) -> str:
    """Collapse all runs of whitespace to a single space and strip ends."""
    return _WS.sub(" ", text).strip()


@dataclass(frozen=True)
class GroundingResult:
    ok: bool
    quote: str  # the quote as stored (original spacing)
    char_start: int  # offset in the original chunk text, or -1 if not found
    char_end: int
    reason: str = ""


def ground(quote: str, chunk_text: str) -> GroundingResult:
    """Return whether `quote` occurs in `chunk_text`, with repaired offsets.

    Offsets are computed by us, not trusted from the model: a 3B model's idea
    of a character offset is worthless. We locate the (whitespace-normalised)
    quote inside the (whitespace-normalised) text and map back to the original.
    """
    if not quote or not quote.strip():
        return GroundingResult(False, quote, -1, -1, "empty quote")

    norm_quote = normalise(quote)
    norm_text = normalise(chunk_text)
    position = norm_text.find(norm_quote)
    if position < 0:
        return GroundingResult(False, quote, -1, -1, "quote not found in chunk text")

    # Map the normalised offset back to the original text by walking both
    # strings in parallel, skipping whitespace runs. This keeps the offsets
    # honest even when the chunk has newlines and tabs.
    orig_start = _map_offset(chunk_text, position)
    orig_end = _map_offset(chunk_text, position + len(norm_quote))
    if orig_start < 0 or orig_end < 0 or orig_end <= orig_start:
        # Should not happen, but never return a bad span.
        return GroundingResult(False, quote, -1, -1, "offset mapping failed")
    return GroundingResult(True, quote, orig_start, orig_end)


def _map_offset(original: str, norm_offset: int) -> int:
    """Translate an offset in the normalised string back to the original."""
    if norm_offset <= 0:
        return 0
    oi = 0
    ni = 0
    n = len(original)
    while ni < norm_offset and oi < n:
        if original[oi].isspace():
            # Consume the whole whitespace run in the original as one space.
            while oi < n and original[oi].isspace():
                oi += 1
            ni += 1  # the single space in the normalised form
        else:
            oi += 1
            ni += 1
    return oi


def contains(quote: str, chunk_text: str) -> bool:
    """Convenience: True iff the quote is a substring after normalisation."""
    return ground(quote, chunk_text).ok
