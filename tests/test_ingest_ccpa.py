"""CCPA parser: section anchors and the letters -> digits -> capitals nesting.

The nesting order is the trap. In the CCPA a section breaks into ``(a)``, which
breaks into ``(1)``, which breaks into ``(A)`` - the reverse of the GDPR/DPDP
convention. Mis-nesting still produces chunks, just with captions pointing at the
wrong level, so it is worth a test of its own.
"""

from __future__ import annotations

import pytest

from statuteradar.ingest import ccpa

SAMPLE = """
<html><body>
<div id="codeLawSectionNoHead">
  <p>1798.100. A business that controls the collection of a consumer's personal
     information shall, at or before the point of collection, inform consumers as to:</p>
  <p>(a) The categories of personal information to be collected.</p>
  <p>(1) Contact details.</p>
  <p>(2) Payment details.</p>
  <p>(b) The purposes for which the personal information is collected.</p>
  <p>1798.105. A consumer shall have the right to request that a business delete
     any personal information about the consumer which the business has collected.</p>
  <p>(a) A business that receives a verifiable request shall delete.</p>
  <p>(c) A business shall notify service providers.</p>
</div>
</body></html>
"""


@pytest.fixture(scope="module")
def units():
    return ccpa.parse(SAMPLE)


def test_section_and_nested_keys(units):
    keys = {unit.unit_key for unit in units}
    assert {
        "s_1798_100",
        "s_1798_100_a",
        "s_1798_100_a_1",
        "s_1798_100_a_2",
        "s_1798_100_b",
        "s_1798_105",
    } <= keys


def test_citations_show_the_whole_chain(units):
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["s_1798_100"].citation == "CCPA s. 1798.100"
    assert by_key["s_1798_100_a"].citation == "CCPA s. 1798.100(a)"
    assert by_key["s_1798_100_a_1"].citation == "CCPA s. 1798.100(a)(1)"
    assert by_key["s_1798_100_a_1"].citation_short == "s. 1798.100(a)(1)"


def test_parent_chain_walks_up_one_level(units):
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["s_1798_100"].parent_key is None
    assert by_key["s_1798_100_a"].parent_key == "s_1798_100"
    assert by_key["s_1798_100_a_1"].parent_key == "s_1798_100_a"


def test_letters_are_level_two_not_level_three(units):
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["s_1798_100_a"].level == 2
    assert by_key["s_1798_100_a_1"].level == 3


def test_section_numbers_keep_document_order(units):
    assert ccpa.section_numbers(units) == ["1798.100", "1798.105"]


def test_a_page_without_the_statute_is_rejected():
    with pytest.raises(ValueError, match="no CCPA sections"):
        ccpa.parse("<html><body><p>Just a moment...</p></body></html>")
