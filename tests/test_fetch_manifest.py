"""Provenance: what counts as a statute, and what SOURCES.md ends up saying.

Both regressions here happened for real while building Phase 1:

* a cached file was **deleted** when its re-download also failed, losing the only
  copy of a hand-saved statute;
* the GDPR title is typeset in capitals with entity-encoded spaces, so a
  byte-level marker check reported "statute text not found" on a good file.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from statuteradar.ingest import fetch as fetch_mod
from statuteradar.ingest import manifest
from statuteradar.ingest.sources import CCPA, GDPR

TINY = replace(
    GDPR,
    min_bytes=10,
    required_markers=("hello world",),
    filename="t.html",
)


def test_challenge_page_is_recognised():
    page = b"<html><head><title>Just a moment...</title></head><body></body></html>"
    assert fetch_mod.looks_like_challenge(page, "html") == "just a moment"


def test_a_large_html_file_is_not_mistaken_for_a_challenge():
    body = b"<html><title>Just a moment...</title>" + b"x" * 70_000
    assert fetch_mod.looks_like_challenge(body, "html") is None


def test_marker_check_sees_through_entities_tags_and_capitals():
    """Regression: the real GDPR says REGULATION (EU)&#160;2016/679."""
    markup = (
        b"<html><body><p>REGULATION&#160;(EU) <span>2016/679</span> OF THE "
        b"EUROPEAN PARLIAMENT</p>"
    )
    source = replace(
        GDPR,
        min_bytes=10,
        required_markers=("Regulation (EU) 2016/679",),
    )
    assert fetch_mod.validate(source, markup) is None


def test_short_or_wrong_typed_files_are_rejected():
    assert "only" in fetch_mod.validate(TINY, b"hello")
    assert "not a PDF" in fetch_mod.validate(
        replace(TINY, kind="pdf", filename="t.pdf"), b"hello world, not a pdf"
    )
    assert "missing" in fetch_mod.validate(TINY, b"<html>goodbye</html>")


def test_browsers_only_source_reports_instead_of_attempting(tmp_path):
    with pytest.raises(fetch_mod.BlockedError) as excinfo:
        fetch_mod.fetch(CCPA, tmp_path)
    assert "only serves browsers" in str(excinfo.value)
    assert not (tmp_path / CCPA.filename).exists()


def test_a_failed_redownload_never_deletes_the_cached_file(tmp_path, monkeypatch):
    """The cached file is invalid (too short), and the retry fails too.

    It must still be on disk afterwards: losing a hand-saved statute because the
    network was down is not an acceptable failure mode.
    """
    cached = tmp_path / TINY.filename
    cached.write_bytes(b"goodbye")

    def boom(*_args, **_kwargs):
        raise fetch_mod.BlockedError(TINY, TINY.url, "HTTP 403")

    monkeypatch.setattr(fetch_mod, "_download", boom)
    with pytest.raises(fetch_mod.BlockedError):
        fetch_mod.fetch(TINY, tmp_path)
    assert cached.read_bytes() == b"goodbye"


def test_cached_file_is_reused_without_touching_the_network(tmp_path, monkeypatch):
    good = tmp_path / TINY.filename
    good.write_bytes(b"hello world")

    def boom(*_args, **_kwargs):
        raise AssertionError("network must not be used for a valid cached file")

    monkeypatch.setattr(fetch_mod, "_download", boom)
    result = fetch_mod.fetch(TINY, tmp_path)
    assert result.reused is True
    assert result.sha256 == fetch_mod.sha256_bytes(b"hello world")


def test_record_local_hashes_a_hand_saved_file(tmp_path):
    path = tmp_path / TINY.filename
    path.write_bytes(b"hello world")
    result = fetch_mod.record_local(TINY, tmp_path)
    assert result.note == "recorded from a file saved by hand"
    assert result.size == len(b"hello world")


def test_sources_table_round_trips_between_markers(tmp_path):
    doc = tmp_path / "SOURCES.md"
    doc.write_text(
        "# Sources\n\nprose above\n\n"
        f"{manifest.BEGIN}\nold table\n{manifest.END}\n\nprose below\n",
        encoding="utf-8",
    )
    entry = manifest.Entry(
        key="gdpr",
        doc_title="GDPR",
        instrument_version="v",
        display_url="https://example.invalid/gdpr",
        fetch_url="https://example.invalid/cellar",
        filename="gdpr.xhtml",
        sha256="a" * 64,
        size=1234,
        retrieved_on=date(2026, 11, 27).isoformat(),
    )
    assert manifest.update_sources_md(doc, {"gdpr": entry}, ["gdpr", "ccpa"]) is True
    text = doc.read_text(encoding="utf-8")
    assert "prose above" in text and "prose below" in text
    assert "`gdpr`" in text and "`ccpa`" in text and "TODO" in text
    assert "old table" not in text
    assert manifest.update_sources_md(doc, {"gdpr": entry}, ["gdpr", "ccpa"]) is False


def test_manifest_json_round_trip(tmp_path):
    path = tmp_path / "manifest.json"
    entry = manifest.Entry(
        key="gdpr",
        doc_title="GDPR",
        instrument_version="v",
        display_url="https://example.invalid/gdpr",
        fetch_url="https://example.invalid/cellar",
        filename="gdpr.xhtml",
        sha256="b" * 64,
        size=10,
        retrieved_on="2026-11-27",
    )
    manifest.save(path, {"gdpr": entry})
    assert manifest.load(path) == {"gdpr": entry}
