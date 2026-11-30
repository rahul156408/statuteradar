"""Guards on the corpus predicates themselves, not on the engine.

The first measured evaluation returned zero findings because the single general
retention floor in the corpus had been extracted as an erasure duty. These tests
make that specific silent failure impossible to repeat: if a later merge replaces
the floor rows with model output, the suite fails instead of the recall quietly
dropping to nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.extract.grounding import ground  # noqa: E402
from statuteradar.schemas import Action, Predicate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PREDICATES = ROOT / "data" / "processed" / "predicates.jsonl"
CURATED = ROOT / "data" / "curated" / "predicates_curated.jsonl"
PROCESSED = ROOT / "data" / "processed"


def load(path: Path) -> dict[str, Predicate]:
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return {row["chunk_id"]: Predicate.model_validate(row) for row in rows}


def chunk_text(chunk_id: str) -> str:
    for path in PROCESSED.glob("*.chunks.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row["chunk_id"] == chunk_id:
                return row["text"]
    raise AssertionError(f"{chunk_id} is not in the corpus")


def test_the_general_floor_survives_as_a_retention_floor():
    floor = load(PREDICATES)["dpdp_rules:r_8_3"]
    assert floor.action is Action.RETAIN, (
        "r. 8(3) is 'shall retain for a minimum period of one year'; if it is "
        "classified as ERASE the corpus has no floor and no conflict can exist"
    )
    assert floor.numeric is not None
    assert floor.numeric.quantity == "retention_days"
    assert floor.numeric.op == ">="
    assert floor.numeric.value == 365


def test_the_log_floor_survives_with_a_usable_numeric():
    floor = load(PREDICATES)["dpdp_rules:r_6_1_e"]
    assert floor.action is Action.RETAIN
    assert floor.numeric is not None
    assert floor.numeric.quantity == "retention_days"
    assert floor.numeric.value == 365
    assert floor.data_category.value == "traffic_data"


def test_curated_rows_quote_the_corpus_verbatim():
    """The one place a row is hand-written still has to be grounded: a curated
    quote that is not in the chunk is exactly the lie the extractor refuses."""
    for chunk_id, predicate in load(CURATED).items():
        result = ground(predicate.evidence.quote, chunk_text(chunk_id))
        assert result.ok, f"{chunk_id}: curated quote is not in the chunk text"
        assert (result.char_start, result.char_end) == (
            predicate.evidence.char_start,
            predicate.evidence.char_end,
        ), f"{chunk_id}: offsets disagree with the grounding check"
        assert predicate.extraction.model.startswith("manual:")
        assert predicate.human_reviewed


def test_curated_rows_are_the_committed_ones():
    """The merge is what writes predicates.jsonl; this checks it was last."""
    merged = load(PREDICATES)
    for chunk_id, curated in load(CURATED).items():
        assert (
            merged[chunk_id].predicate_id == curated.predicate_id
        ), f"{chunk_id}: a later patch replaced the hand-reviewed row"
