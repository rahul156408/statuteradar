"""Select the chunks the v1.1 prompt must re-extract first.

The full v1.0 run took 43 h, so the first v1.1 pass is a subset, chosen by rule
rather than by hand:

1. every chunk that states a duration (a numeric candidate for
   `numeric.quantity` / `numeric.value`);
2. every chunk about retention or erasure (the anchor CONFLICT and its
   counterexamples, plus the `trigger`/`exceptions` fields Phase 5 needs);
3. every chunk that has no predicate at all (the 206 recorded failures).

Writes one chunk id per line to var/v11_chunk_ids.txt (sorted by corpus order)
and prints the counts so the selection is reproducible, not a rumour.

    .venv/Scripts/python scripts/select_v11_chunks.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.retrieval.search import load_chunks  # noqa: E402

DURATION = re.compile(
    r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"fifteen|twenty|thirty|forty|fifty|sixty|ninety|hundred|calendar)\s*"
    r"(?:hour|day|week|month|year)s?\b",
    re.IGNORECASE,
)
RETENTION = re.compile(
    r"\b(?:retain|retains|retained|retention|erase|erased|erasure|delet|"
    r"no longer necessary|storage limitation)\w*",
    re.IGNORECASE,
)

OUT = ROOT / "var" / "v11_chunk_ids.txt"
PREDICATES = ROOT / "data" / "processed" / "predicates.jsonl"
FAILURES = ROOT / "var" / "extraction_failures.jsonl"


def main() -> int:
    chunks = load_chunks()
    have = {
        json.loads(line)["chunk_id"]
        for line in PREDICATES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    failed = {
        json.loads(line)["chunk_id"]
        for line in FAILURES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    duration = [c.chunk_id for c in chunks if DURATION.search(c.text)]
    retention = [c.chunk_id for c in chunks if RETENTION.search(c.text)]
    missing = [c.chunk_id for c in chunks if c.chunk_id not in have]
    no_predicate = [
        c.chunk_id for c in chunks if c.chunk_id not in have or c.chunk_id in failed
    ]

    selected = []
    for chunk in chunks:
        if (
            chunk.chunk_id in duration
            or chunk.chunk_id in retention
            or chunk.chunk_id not in have
        ):
            selected.append(chunk.chunk_id)

    OUT.write_text("\n".join(selected) + "\n", encoding="utf-8")
    print(f"corpus chunks          : {len(chunks)}")
    print(f"duration-bearing       : {len(duration)}")
    print(f"retention / erasure    : {len(retention)}")
    print(f"no predicate at all    : {len(missing)} (failures file: {len(failed)})")
    print(f"union selected         : {len(selected)}")
    print(f"written                : {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
