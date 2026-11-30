"""Structural checks on the real corpus.

These are the tests that say "the law was ingested, not a plausible-looking
subset of it". They skip when the raw files are absent (CI has no network and the
statutes are deliberately git-ignored), and run on any machine that has run
``scripts/download_sources.py``.

Targets: 99 GDPR articles, 173 recitals, 44 DPDP sections, 23 DPDP rules,
7 schedules, and CCPA sections in order.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from statuteradar.config import PROCESSED_DIR, RAW_DIR
from statuteradar.ingest import ccpa, dpdp, gdpr
from statuteradar.ingest.chunking import SourceMeta, build_chunks, render_document
from statuteradar.io_jsonl import read_models
from statuteradar.schemas import Chunk, LawCode

GDPR_PATH = RAW_DIR / "gdpr.xhtml"
ACT_PATH = RAW_DIR / "dpdp_act.pdf"
RULES_PATH = RAW_DIR / "dpdp_rules.pdf"
CCPA_PATH = RAW_DIR / "ccpa.html"


def _skip_if_missing(path: Path) -> Path:
    if not path.exists():
        pytest.skip(f"{path.name} not downloaded; run scripts/download_sources.py")
    return path


@pytest.fixture(scope="module")
def gdpr_units():
    return gdpr.parse(_skip_if_missing(GDPR_PATH).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def act_units():
    units, _stats = dpdp.parse_act(_skip_if_missing(ACT_PATH))
    return units


@pytest.fixture(scope="module")
def rules_units():
    units, _stats = dpdp.parse_rules(_skip_if_missing(RULES_PATH))
    return units


def test_gdpr_has_every_article_and_recital(gdpr_units):
    assert gdpr.article_numbers(gdpr_units) == list(range(1, 100))
    assert gdpr.recital_numbers(gdpr_units) == list(range(1, 174))


def test_gdpr_article_17_point_a_is_the_expected_provision(gdpr_units):
    by_key = {unit.unit_key: unit for unit in gdpr_units}
    point = by_key["art_17_1_a"]
    assert point.citation == "GDPR Art. 17(1)(a)"
    assert "no longer necessary in relation to the purposes" in point.text


def test_gdpr_article_4_is_flagged_as_definitions(gdpr_units):
    article_four = [unit for unit in gdpr_units if unit.root_key == "art_4"]
    assert len(article_four) >= 26
    assert all(unit.is_definition for unit in article_four)


def test_dpdp_act_has_all_44_sections(act_units):
    numbers = sorted({int(unit.root_key.split("_")[1]) for unit in act_units})
    assert numbers == list(range(1, 45))


def test_dpdp_act_section_2_is_the_definitions_section(act_units):
    section_two = next(unit for unit in act_units if unit.root_key == "s_2")
    assert "Definitions" in section_two.hierarchy[-1]


def test_dpdp_act_has_no_hindi_and_no_marginal_notes(act_units):
    for unit in act_units:
        assert "Definitions." != unit.text[:12]
        assert not any("\u0900" <= char <= "\u097f" for char in unit.text)


def test_dpdp_rules_have_all_23_rules_and_7_schedules(rules_units):
    rules = {unit.root_key for unit in rules_units if unit.root_key.startswith("r_")}
    schedules = {
        unit.root_key for unit in rules_units if unit.root_key.startswith("sch_")
    }
    assert len(rules) == 23
    assert len(schedules) == 7


def test_rule_8_3_carries_the_one_year_retention_floor(rules_units):
    """The anchor of the project's CONFLICT finding - if this drifts, the
    showcase finding is wrong."""
    by_key = {unit.unit_key: unit for unit in rules_units}
    candidate = by_key.get("r_8_3") or by_key.get("r_8")
    assert candidate is not None
    text = " ".join(unit.text for unit in rules_units if unit.root_key == "r_8").lower()
    assert "minimum period of one year" in text
    assert "erased" in text


def test_chunk_store_matches_the_canonical_text():
    """Every committed chunk must be an exact slice of the committed text."""
    chunk_files = sorted(PROCESSED_DIR.glob("*.chunks.jsonl"))
    if not chunk_files:
        pytest.skip("data/processed is empty; run scripts/ingest_corpus.py")
    checked = 0
    for path in chunk_files:
        key = path.name.removesuffix(".chunks.jsonl")
        canonical = PROCESSED_DIR / f"{key}.txt"
        if not canonical.exists():
            continue
        text = canonical.read_text(encoding="utf-8")
        for chunk in read_models(path, Chunk):
            assert text[chunk.char_start : chunk.char_end] == chunk.text
            checked += 1
    assert checked > 100


def test_chunk_ids_are_unique_across_the_whole_corpus():
    path = PROCESSED_DIR / "chunks.jsonl"
    if not path.exists():
        pytest.skip("no combined chunk store; run scripts/ingest_corpus.py")
    chunks = read_models(path, Chunk)
    assert len(chunks) == len({chunk.chunk_id for chunk in chunks})


def test_ccpa_sections_are_in_order():
    html = _skip_if_missing(CCPA_PATH).read_text(encoding="utf-8", errors="replace")
    units = ccpa.parse(html)
    numbers = ccpa.section_numbers(units)
    assert numbers[0] == ccpa.EXPECTED_FIRST
    assert ccpa.EXPECTED_LAST in numbers
    assert numbers == sorted(
        numbers, key=lambda value: [int(p) for p in value.split(".")]
    )


def test_ccpa_chunks_keep_the_section_prefix():
    html = _skip_if_missing(CCPA_PATH).read_text(encoding="utf-8", errors="replace")
    units = ccpa.parse(html)
    meta = SourceMeta(
        law=LawCode.CCPA,
        doc_title="CCPA",
        instrument_version="test",
        source_url="https://example.invalid/ccpa",
        retrieved_on=date(2026, 11, 27),
    )
    chunks = build_chunks(render_document(units), meta)
    assert chunks
    assert all(chunk.citation.startswith("CCPA s. 1798.") for chunk in chunks)
