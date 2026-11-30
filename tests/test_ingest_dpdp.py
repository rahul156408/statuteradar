"""DPDP PDF ingestion: margin column, running headers, Hindi, numbering.

Every test here corresponds to a failure observed on the real Gazette PDFs:

* margin words at x0=58 interleaving with body text;
* a fixed y-cut deleting the first body line of a page with no header;
* rule numbers sitting at x0=96, inside a 114pt margin cut;
* the numbering chain restarting inside a Schedule's list;
* 738 Hindi lines that must not become chunks.
"""

from __future__ import annotations

import pytest

from statuteradar.ingest import dpdp
from statuteradar.ingest.pdftext import Word, split_page
from statuteradar.schemas import LawCode


def _word(text: str, x0: float, top: float) -> Word:
    return Word(text=text, x0=x0, top=top)


def test_margin_note_is_removed_from_the_body_and_kept_as_a_heading():
    words = [
        _word("2.", 142, 96),
        _word("In", 152, 96),
        _word("this", 162, 96),
        _word("Act,", 179, 96),
        _word("Definitions.", 58, 99),
    ]
    page = split_page(words, margin_x=114)
    assert page.body_lines == ["2. In this Act,"]
    assert page.margin == [(99, "Definitions.")]
    assert page.dropped_margin_words == 1


def test_rule_number_left_of_a_margin_cut_survives_when_margin_is_disabled():
    """Regression: a 114pt cut removed "1." from the Rules PDF (it sits at x0~96)."""
    words = [_word("1.", 96, 120), _word("Short", 145, 120), _word("title", 190, 120)]
    with_margin = split_page(words, margin_x=114).body_lines
    without_margin = split_page(words, margin_x=0).body_lines
    assert with_margin == ["Short title"]
    assert without_margin == ["1. Short title"]


def test_running_header_is_dropped_by_content_not_by_height():
    """Body text starts at y=70 here: a fixed 'drop above 85' cut would eat it."""
    words = [
        _word("27", 128, 40),
        _word("THE", 202, 40),
        _word("GAZETTE", 223, 40),
        _word("OF", 268, 40),
        _word("INDIA", 283, 40),
        _word("6.", 96, 70),
        _word("Data", 145, 70),
        _word("Fiduciary", 190, 70),
    ]
    page = split_page(words, margin_x=0)
    assert not any("GAZETTE" in line for line in page.body_lines)
    assert page.dropped_header_words == 5
    assert page.body_lines == ["6. Data Fiduciary"]


def test_hindi_lines_are_dropped_whole():
    lines = [
        dpdp.Line("1. Short title and commencement."),
        dpdp.Line("6. उडचत सुरक्षा उपाय"),
        dpdp.Line("(2) These rules apply."),
    ]
    kept, dropped = dpdp.drop_hindi(lines)
    assert [line.text for line in kept] == [
        "1. Short title and commencement.",
        "(2) These rules apply.",
    ]
    assert dropped == 1


LINES = [
    dpdp.Line(
        "1. Short title and commencement. — (1) These rules may be called.",
        "Short title.",
    ),
    dpdp.Line("(2) Rules 1 to 3 commence on publication."),
    dpdp.Line("2. Definitions. — (1) In these rules, —"),
    dpdp.Line("(a) 'Act' means the Act of 2023;"),
    dpdp.Line("(b) 'Board' means the Board;"),
    dpdp.Line("(2) Words not defined take their Act meaning."),
    dpdp.Line("Reference to section 14 of the Telecom Act, 1997 continues."),
    dpdp.Line("3. Notice. — The notice shall be clear."),
]


def test_heading_and_first_sub_rule_on_one_line_are_split():
    """Regression: '(1)' swallowed by the heading left rule 1 with no sub-rule."""
    units = dpdp.parse_numbered(
        [dpdp.Line("1. Short title. — (1) These rules may be called the Rules, 2025.")],
        law=LawCode.DPDP_RULES,
        limit=23,
        unit_prefix="r",
        citation_prefix="DPDP Rules 2025, r.",
        short_prefix="r.",
    )
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["r_1_1"].text == "These rules may be called the Rules, 2025."
    assert "Short title" in by_key["r_1_1"].hierarchy[-1]


def test_sections_subsections_and_clauses_are_separated():
    units = dpdp.parse_numbered(
        LINES,
        law=LawCode.DPDP_RULES,
        limit=23,
        unit_prefix="r",
        citation_prefix="DPDP Rules 2025, r.",
        short_prefix="r.",
    )
    keys = {unit.unit_key for unit in units}
    assert {"r_1_1", "r_1_2", "r_2_1", "r_2_1_a", "r_2_1_b", "r_2_2", "r_3"} <= keys
    by_key = {unit.unit_key: unit for unit in units}
    assert by_key["r_2_1_a"].citation == "DPDP Rules 2025, r. 2(1)(a)"
    assert by_key["r_2_1_a"].parent_key == "r_2_1"
    assert by_key["r_2_1"].parent_key is None  # rule 2 has no lead text of its own
    assert by_key["r_1_1"].text == "These rules may be called."
    assert by_key["r_1_2"].text == "Rules 1 to 3 commence on publication."


def test_margin_note_becomes_the_section_heading():
    units = dpdp.parse_numbered(
        LINES,
        law=LawCode.DPDP_ACT,
        limit=44,
        unit_prefix="s",
        citation_prefix="DPDP Act 2023, s.",
        short_prefix="s.",
    )
    section_one = next(unit for unit in units if unit.unit_key == "s_1_1")
    assert "Short title" in section_one.hierarchy[-1]


def test_a_mid_sentence_number_does_not_start_a_section():
    """ "section 14 of the Telecom Act" must never become section 14."""
    units = dpdp.parse_numbered(
        LINES,
        law=LawCode.DPDP_ACT,
        limit=44,
        unit_prefix="s",
        citation_prefix="DPDP Act 2023, s.",
        short_prefix="s.",
    )
    roots = {unit.root_key for unit in units}
    assert roots == {"s_1", "s_2", "s_3"}


def test_schedules_stop_the_rule_chain():
    """Regression: First Schedule list items were absorbed as rules 6-13."""
    lines = [
        dpdp.Line("1. Short title."),
        dpdp.Line("2. Definitions."),
        dpdp.Line("FIRST SCHEDULE"),
        dpdp.Line("1. The applicant is a company."),
        dpdp.Line("2. The applicant has capacity."),
        dpdp.Line("3. The net worth is adequate."),
    ]
    units = dpdp.parse_numbered(
        lines,
        law=LawCode.DPDP_RULES,
        limit=23,
        unit_prefix="r",
        citation_prefix="DPDP Rules 2025, r.",
        short_prefix="r.",
    )
    assert {unit.root_key for unit in units} == {"r_1", "r_2"}
    assert all("applicant" not in unit.text for unit in units)


def test_schedule_parser_labels_ordinals_correctly():
    lines = [
        dpdp.Line("FIRST SCHEDULE"),
        dpdp.Line("Conditions for registration."),
        dpdp.Line("SECOND SCHEDULE"),
        dpdp.Line("Standards for processing."),
    ]
    units = dpdp._parse_schedules(lines, LawCode.DPDP_RULES)
    assert [unit.unit_key for unit in units] == ["sch_1", "sch_2"]
    assert units[0].citation == "DPDP Rules 2025, First Schedule"
    assert units[1].citation == "DPDP Rules 2025, Second Schedule"


@pytest.mark.parametrize("limit,prefix", [(44, "s"), (23, "r")])
def test_a_gap_in_the_numbering_is_not_accepted(limit, prefix):
    """Two identical names on e.g. the Act and the Schedules must not resync."""
    lines = [
        dpdp.Line("1. First."),
        dpdp.Line("5. Skipped several."),
        dpdp.Line("6. Also skipped."),
    ]
    units = dpdp.parse_numbered(
        lines,
        law=LawCode.DPDP_ACT,
        limit=limit,
        unit_prefix=prefix,
        citation_prefix="X",
        short_prefix="x",
    )
    assert [unit.root_key for unit in units] == [f"{prefix}_1"]
    assert "Also skipped" in units[0].text
