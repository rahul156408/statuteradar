"""Chunking: the slice property, the token budget, and stable ids."""

from __future__ import annotations

from datetime import date

import pytest

from statuteradar.ingest.chunking import SourceMeta, build_chunks, render_document
from statuteradar.ingest.provisions import make_unit
from statuteradar.schemas import LawCode, estimate_tokens

META = SourceMeta(
    law=LawCode.DPDP_RULES,
    doc_title="The Digital Personal Data Protection Rules, 2025",
    instrument_version="G.S.R. 846(E)",
    source_url="https://example.invalid/rules.pdf",
    retrieved_on=date(2026, 11, 27),
)


def unit(text: str, key: str = "r_8_3", parent: str | None = "r_8") -> object:
    return make_unit(
        law=LawCode.DPDP_RULES,
        root_key="r_8",
        unit_key=key,
        parent_key=parent,
        level=2,
        sequence_label="3",
        citation="DPDP Rules 2025, r. 8(3)",
        citation_short="r. 8(3)",
        hierarchy=("Rule 8", "sub-rule 3"),
        text=text,
    )


SHORT = "A Data Fiduciary shall retain personal data for a minimum period of one year."


def test_short_unit_becomes_one_chunk_with_a_verifiable_slice():
    document = render_document([unit(SHORT)])
    chunks = build_chunks(document, META)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.text == SHORT
    assert document.text[chunk.char_start : chunk.char_end] == chunk.text
    assert chunk.parent_chunk_id == "dpdp_rules:r_8"
    assert chunk.header == "[DPDP_RULES] DPDP Rules 2025, r. 8(3)"


def test_long_unit_is_split_on_sentences_with_numbered_parts():
    text = " ".join(
        [
            "The Data Fiduciary shall retain the personal data for a minimum period of "
            "one year from the date of such processing.",
            "After that period the Data Fiduciary shall cause such personal data and "
            "logs to be erased.",
            "This sub-rule applies to the purposes specified in the Seventh Schedule "
            "and to no other purpose.",
            "Nothing in this sub-rule prevents further retention required for "
            "compliance with any other law in force.",
        ]
    )
    document = render_document([unit(text)])
    chunks = build_chunks(document, META, max_tokens=45)

    assert len(chunks) > 1
    assert [chunk.chunk_id for chunk in chunks][0] == "dpdp_rules:r_8_3"
    assert chunks[1].chunk_id == "dpdp_rules:r_8_3_p2"
    assert all(chunk.token_estimate <= 45 for chunk in chunks)
    assert chunks[1].sequence_label == "3 part 2"
    for chunk in chunks:
        assert document.text[chunk.char_start : chunk.char_end] == chunk.text


def test_an_over_long_sentence_is_cut_on_word_boundaries():
    text = " ".join(["personal"] * 400) + "."
    document = render_document([unit(text)])
    chunks = build_chunks(document, META, max_tokens=50)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.token_estimate <= 50
        assert document.text[chunk.char_start : chunk.char_end] == chunk.text


def test_offsets_are_absolute_across_several_units():
    document = render_document([unit(SHORT, "r_8_3"), unit(SHORT, "r_8_4")])
    chunks = build_chunks(document, META)
    assert len(chunks) == 2
    assert chunks[0].char_end < chunks[1].char_start
    assert chunks[1].char_start > len(SHORT)
    for chunk in chunks:
        assert document.text[chunk.char_start : chunk.char_end] == chunk.text


def test_chunk_ids_are_unique_even_when_text_repeats():
    document = render_document([unit(SHORT, "r_9_1"), unit(SHORT, "r_9_2")])
    chunks = build_chunks(document, META)
    assert len({chunk.chunk_id for chunk in chunks}) == 2


def test_no_chunk_exceeds_the_budget():
    document = render_document([unit(SHORT * 20)])
    chunks = build_chunks(document, META, max_tokens=200)
    assert all(chunk.token_estimate <= 200 for chunk in chunks)


def test_estimate_tokens_counts_up_not_down():
    assert estimate_tokens("a" * 72) == 20
    with pytest.raises(ValueError):
        unit("   ")
