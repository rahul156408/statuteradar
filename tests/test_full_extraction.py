"""Tests for the long-run driver, without needing Ollama.

The driver's job is to make a 43-hour run survivable: it must skip what is done,
refuse to run twice, and report honestly on what it wrote. All three are pure
functions, so they are tested here against the committed corpus rather than by
starting a model.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

from statuteradar.io_jsonl import _stored_fields, read_models
from statuteradar.schemas import Chunk, Predicate

ROOT = Path(__file__).resolve().parents[1]
PREDICATES = ROOT / "data" / "processed" / "predicates.jsonl"
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"


def _chunks() -> list[Chunk]:
    """Read the corpus without importing retrieval (numpy is not in CI)."""
    return read_models(CHUNKS, Chunk)


def _driver():
    spec = importlib.util.spec_from_file_location(
        "run_full_extraction", ROOT / "scripts" / "run_full_extraction.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # dataclasses resolves string annotations through sys.modules, so the module
    # has to be registered before it is executed.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _sample() -> tuple[Predicate, object, dict]:
    chunks = {chunk.chunk_id: chunk for chunk in _chunks()}
    predicate = next(
        p for p in read_models(PREDICATES, Predicate) if p.chunk_id in chunks
    )
    return predicate, chunks[predicate.chunk_id], _stored_fields(predicate)


def test_select_todo_skips_rows_already_extracted():
    driver = _driver()
    chunks = _chunks()[:5]
    done = {chunks[0].chunk_id, chunks[2].chunk_id}
    todo = driver.select_todo(chunks, done)
    assert [chunk.chunk_id for chunk in todo] == [
        chunks[1].chunk_id,
        chunks[3].chunk_id,
        chunks[4].chunk_id,
    ]


def test_select_todo_honours_limit():
    driver = _driver()
    chunks = _chunks()[:5]
    assert len(driver.select_todo(chunks, set(), limit=2)) == 2


def test_validate_rows_accepts_a_committed_row():
    driver = _driver()
    predicate, chunk, row = _sample()
    checks = driver.validate_rows([row], {chunk.chunk_id: chunk})
    assert checks["rows"] == 1
    assert checks["bad_schema"] == []
    assert checks["not_in_corpus"] == []
    assert checks["citation_mismatch"] == []
    assert checks["ungrounded"] == []


def test_validate_rows_flags_a_quote_that_is_not_in_the_chunk():
    driver = _driver()
    predicate, chunk, row = _sample()
    row["evidence"] = {
        **row["evidence"],
        "quote": "this sentence does not appear in the statute at all",
    }
    checks = driver.validate_rows([row], {chunk.chunk_id: chunk})
    assert checks["ungrounded"] == [predicate.chunk_id]


def test_validate_rows_flags_a_row_that_is_not_a_predicate():
    driver = _driver()
    checks = driver.validate_rows([{"chunk_id": "nope", "law": "MARS"}], {})
    assert checks["bad_schema"] == ["nope"]


def test_summarise_counts_field_coverage():
    driver = _driver()
    _, _, row = _sample()
    summary = driver.summarise([row])
    assert sum(summary["by_law"].values()) == 1
    assert sum(summary["field_coverage"].values()) <= 4


def test_lock_refuses_a_fresh_heartbeat(tmp_path):
    driver = _driver()
    lock_path = tmp_path / "extraction.lock"
    lock_path.write_text(
        json.dumps({"pid": 1234, "heartbeat": time.time()}), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="another extraction looks live"):
        driver.Lock.acquire(lock_path)


def test_lock_replaces_a_stale_one(tmp_path):
    driver = _driver()
    lock_path = tmp_path / "extraction.lock"
    lock_path.write_text(
        json.dumps({"pid": 1234, "heartbeat": time.time() - 3600}), encoding="utf-8"
    )
    lock = driver.Lock.acquire(lock_path)
    assert lock_path.exists()
    lock.release()
    assert not lock_path.exists()
