"""The eval set is only meaningful if it is untouched and correctly labelled.

Guards:
  * exactly 25 queries, unique ids, all four laws represented;
  * every gold chunk id exists in the committed corpus;
  * every query carries its `frozen` date, which is the evidence that the
    queries predate the retrieval code.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from statuteradar.config import PROCESSED_DIR
from statuteradar.io_jsonl import read_models
from statuteradar.schemas import Chunk

QUERIES = Path(__file__).resolve().parents[1] / "eval" / "queries.jsonl"


def load() -> list[dict]:
    return [
        json.loads(line)
        for line in QUERIES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


@pytest.fixture(scope="module")
def queries():
    return load()


def test_there_are_twenty_five_queries(queries):
    assert len(queries) == 25


def test_ids_are_unique(queries):
    assert len({row["query_id"] for row in queries}) == len(queries)


def test_every_query_has_a_gold_label_and_a_freeze_date(queries):
    for row in queries:
        assert row["gold"], f"{row['query_id']} has no gold chunk"
        assert row["frozen"], f"{row['query_id']} has no frozen date"
        assert row["query"].strip()


def test_all_four_laws_are_covered(queries):
    counts = Counter(row["law"] for row in queries)
    assert set(counts) == {"GDPR", "DPDP_ACT", "DPDP_RULES", "CCPA"}
    assert min(counts.values()) >= 4


def test_gold_ids_exist_in_the_corpus(queries):
    path = PROCESSED_DIR / "chunks.jsonl"
    if not path.exists():
        pytest.skip("no corpus; run scripts/ingest_corpus.py")
    known = {chunk.chunk_id for chunk in read_models(path, Chunk)}
    missing = [
        (row["query_id"], gold)
        for row in queries
        for gold in row["gold"]
        if gold not in known
    ]
    assert not missing, f"gold ids not in corpus: {missing}"
