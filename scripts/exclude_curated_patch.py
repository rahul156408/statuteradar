"""Write an extraction patch that preserves hand-curated predicate rows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_rows(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=ROOT / "var/predicates_v11_full.jsonl"
    )
    parser.add_argument(
        "--curated", type=Path, default=ROOT / "data/curated/predicates_curated.jsonl"
    )
    parser.add_argument(
        "--base", type=Path, default=ROOT / "data/processed/predicates.jsonl"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "var/predicates_v11_full.excl_curated.jsonl",
    )
    args = parser.parse_args()

    for path in (args.source, args.curated, args.base):
        if not path.is_file():
            parser.error(f"input file does not exist: {path}")
    if args.output.exists():
        parser.error(f"refusing to overwrite existing output: {args.output}")

    curated_ids = {row["chunk_id"] for row in read_rows(args.curated)}
    base_ids = {row["chunk_id"] for row in read_rows(args.base)}
    missing = curated_ids - base_ids
    if missing:
        parser.error(
            "curated chunks missing from base corpus: " + ", ".join(sorted(missing))
        )

    source = read_rows(args.source)
    excluded_ids = {row["chunk_id"] for row in source} & curated_ids
    kept = [row for row in source if row["chunk_id"] not in curated_ids]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in kept
        ),
        encoding="utf-8",
    )

    print(f"Source rows: {len(source)}")
    print(f"Curated chunk IDs preserved in base: {len(curated_ids)}")
    print(f"Excluded patch rows: {len(excluded_ids)}")
    print(f"Rows written: {len(kept)}")
    print(f"Output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
