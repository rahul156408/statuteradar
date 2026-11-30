"""GDPR parser: structure, citations, and the two traps in the real markup.

The sample below reproduces the shapes found in the actual 806 KB Cellar file:
an enumerator in its own table cell, an unnumbered continuation paragraph, and a
recital whose text sits outside any ``<p>``.
"""

from __future__ import annotations

from datetime import date

import pytest

from statuteradar.ingest import gdpr
from statuteradar.ingest.chunking import SourceMeta, build_chunks, render_document
from statuteradar.schemas import LawCode

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body>
<p class="oj-ti-section-1">CHAPTER III</p>
<p class="oj-ti-section-2">RIGHTS OF THE DATA SUBJECT</p>
<p class="oj-ti-section-3">Section 3</p>

<div class="eli-subdivision" id="art_4">
  <p class="oj-ti-art">Article 4</p>
  <p class="oj-sti-art">Definitions</p>
  <p class="oj-normal">For the purposes of this Regulation:</p>
  <p class="oj-normal">(1)</p>
  <p class="oj-normal">'personal data' means any information relating to an identified
     or identifiable natural person;</p>
  <p class="oj-normal">(2)</p>
  <p class="oj-normal">'processing' means any operation performed on personal data;</p>
</div>

<div class="eli-subdivision" id="art_17">
  <p class="oj-ti-art">Article 17</p>
  <div class="eli-title"><p class="oj-sti-art">Right to erasure</p></div>
  <div id="017.001">
    <p class="oj-normal">1. The data subject shall have the right to obtain erasure
       where one of the following grounds applies:</p>
    <table><tr><td><p class="oj-normal">(a)</p></td>
      <td><p class="oj-normal">the personal data are no longer necessary in relation
      to the purposes for which they were collected;</p></td></tr></table>
    <table><tr><td><p class="oj-normal">(b)</p></td>
      <td><p class="oj-normal">the data subject withdraws consent;</p></td></tr></table>
  </div>
  <div id="017.003">
    <p class="oj-normal">3. Paragraphs 1 and 2 shall not apply to the extent that
       processing is necessary for compliance with a legal obligation.</p>
  </div>
</div>

<div class="eli-subdivision" id="rct_1">
  <table><tr><td><p class="oj-normal">(1)</p></td>
  <td>The protection of natural persons in relation to the processing of personal
  data is a fundamental right.</td></tr></table>
</div>
</body></html>
"""


@pytest.fixture(scope="module")
def units():
    return gdpr.parse(SAMPLE)


def test_splits_own_cell_enumerator_and_attaches_the_next_paragraph(units):
    """'(a)' alone in a cell must not become a chunk; its sentence is the unit."""
    by_key = {unit.unit_key: unit for unit in units}
    assert "art_17_1_a" in by_key
    assert by_key["art_17_1_a"].text.startswith("the personal data are no longer")
    assert "(a)" not in by_key["art_17_1_a"].text


def test_citations_match_the_report_format(units):
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["art_17_1_a"].citation == "GDPR Art. 17(1)(a)"
    assert by_key["art_17_1"].citation == "GDPR Art. 17(1)"
    assert by_key["art_17_3"].citation == "GDPR Art. 17(3)"
    assert by_key["rct_1"].citation == "GDPR Recital 1"


def test_hierarchy_records_chapter_and_section(units):
    article = next(unit for unit in units if unit.unit_key == "art_17_1")
    assert article.hierarchy[:3] == (
        "Chapter III",
        "Rights Of The Data Subject",
        "Section 3",
    )
    assert article.hierarchy[-1] == "Article 17"


def test_definitions_are_flagged_and_numbered_like_points(units):
    definitions = [unit for unit in units if unit.root_key == "art_4"]
    assert definitions, "article 4 produced no units"
    assert all(unit.is_definition for unit in definitions)
    assert {unit.unit_key for unit in definitions} == {"art_4_1", "art_4_2"}


def test_lead_in_shorter_than_a_sentence_is_not_a_unit(units):
    """ "For the purposes of this Regulation:" would be a useless chunk."""
    assert "art_4" not in {unit.unit_key for unit in units}


def test_recital_text_drops_its_enumerator(units):
    recital = next(unit for unit in units if unit.unit_key == "rct_1")
    assert recital.text.startswith("The protection of natural persons")
    assert not recital.text.startswith("(1)")


def test_numbers_are_read_from_the_ids(units):
    assert gdpr.article_numbers(units) == [4, 17]
    assert gdpr.recital_numbers(units) == [1]


def test_parent_links_point_at_the_paragraph(units):
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["art_17_1_a"].parent_key == "art_17_1"
    # Article 17 has no unnumbered lead paragraph, so no art_17 chunk exists and
    # the paragraph must not point at a chunk that is not there.
    assert by_key["art_17_1"].parent_key is None
    assert "art_17" not in by_key


def test_chunks_are_exact_slices_of_the_document(units):
    document = render_document(units)
    meta = SourceMeta(
        law=LawCode.GDPR,
        doc_title="GDPR",
        instrument_version="test",
        source_url="https://example.invalid/gdpr",
        retrieved_on=date(2026, 11, 27),
    )
    chunks = build_chunks(document, meta, max_tokens=200)
    assert chunks
    for chunk in chunks:
        assert document.text[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.header.startswith("[GDPR] GDPR ")
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
