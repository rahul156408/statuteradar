"""Grounding is the one check that keeps Phase 3 honest. These tests pin its
behaviour with no model involved, so a regression in the normaliser cannot
silently let ungrounded quotes through.
"""

from __future__ import annotations

from statuteradar.extract.grounding import ground, normalise, contains


TEXT = "The controller shall erase personal data without undue delay where it is no longer necessary for the purposes for which it was collected."


def test_exact_quote_grounds():
    quote = "erase personal data without undue delay"
    result = ground(quote, TEXT)
    assert result.ok
    assert TEXT[result.char_start : result.char_end] == quote


def test_whitespace_differences_are_tolerated():
    quote = "erase   personal data\nwithout undue delay"
    result = ground(quote, TEXT)
    assert result.ok
    # The stored quote keeps original spacing; offsets point at the real span.
    assert "erase" in TEXT[result.char_start : result.char_end]


def test_paraphrase_does_not_ground():
    quote = "delete the data promptly when no longer needed"
    assert not ground(quote, TEXT).ok
    assert not contains(quote, TEXT)


def test_empty_quote_does_not_ground():
    assert not ground("", TEXT).ok
    assert not ground("   ", TEXT).ok


def test_missing_word_breaks_grounding():
    quote = "erase personal data without undue delay where it is no longer necessary for the purposes"
    # one extra word not in text
    bad = quote + " whatsoever"
    assert not ground(bad, TEXT).ok


def test_offsets_are_repaired_not_trusted():
    # Even if we passed offsets in the quote, we recompute them.
    quote = "without undue delay"
    result = ground(quote, TEXT)
    assert result.char_start == TEXT.index("without undue delay")
    assert result.char_end == result.char_start + len(quote)


def test_normalise_collapses_whitespace():
    assert normalise("a   b\nc") == "a b c"
    assert normalise("  x  ") == "x"


def test_quote_at_end_of_text():
    text = "alpha beta gamma"
    result = ground("beta gamma", text)
    assert result.ok
    assert text[result.char_start : result.char_end] == "beta gamma"
