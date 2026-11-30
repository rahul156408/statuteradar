"""Merge a re-extraction patch into predicates.jsonl, replacing rows by chunk_id.

A targeted v1.1 run writes to its own file so it never touches the 1,957 rows
already on disk mid-run. This script is the commit step: the patch wins for any
chunk_id it contains, every other row is kept as-is, and the result is validated
against the frozen schema and ordered like the corpus.

    .venv/Scripts/python scripts/merge_predicates.py --patch var/predicates_v11.jsonl

The old file is copied to var/predicates_backup_<timestamp>.jsonl first, so a bad
merge is recoverable without regenerating 43 h of LLM output.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.io_jsonl import _stored_fields  # noqa: E402
from statuteradar.retrieval.search import load_chunks  # noqa: E402
from statuteradar.schemas import Predicate  # noqa: E402

BASE = ROOT / "data" / "processed" / "predicates.jsonl"


def read_rows(path: Path) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        rows[raw["chunk_id"]] = raw
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--patch", required=True, help="predicates from the re-run")
    parser.add_argument("--base", default=str(BASE))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    base_path = Path(args.base)
    patch_path = Path(args.patch)
    base = read_rows(base_path)
    patch = read_rows(patch_path)
    if not patch:
        raise SystemExit("patch is empty; nothing to merge")

    replaced = sorted(set(base) & set(patch))
    added = sorted(set(patch) - set(base))
    merged = {**base, **patch}

    order = {chunk.chunk_id: index for index, chunk in enumerate(load_chunks())}
    unknown = sorted(set(merged) - set(order))
    if unknown:
        raise SystemExit(
            f"{len(unknown)} predicate chunk ids not in corpus: {unknown[:3]}"
        )

    validated: list[Predicate] = []
    for chunk_id in sorted(merged, key=order.__getitem__):
        validated.append(Predicate.model_validate(merged[chunk_id]))

    versions: dict[str, int] = {}
    for predicate in validated:
        version = predicate.extraction.prompt_version
        versions[version] = versions.get(version, 0) + 1

    print(f"base rows     : {len(base)}")
    print(f"patch rows    : {len(patch)}")
    print(f"replaced      : {len(replaced)}")
    print(f"added         : {len(added)}")
    print(f"merged rows   : {len(validated)}")
    print(f"prompt versions: {dict(sorted(versions.items()))}")

    anchor = merged.get("dpdp_rules:r_8_3")
    if anchor:
        numeric = anchor.get("numeric")
        print(f"anchor action : {anchor.get('action')}")
        print(f"anchor numeric: {numeric}")

    if args.dry_run:
        print("dry run: nothing written")
        return 0

    stamp = time.strftime("%Y%m%dT%H%M%S")
    backup = ROOT / "var" / f"predicates_backup_{stamp}.jsonl"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(base_path, backup)

    tmp = base_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as handle:
        for predicate in validated:
            handle.write(
                json.dumps(
                    _stored_fields(predicate), ensure_ascii=False, sort_keys=True
                )
                + "\n"
            )
    tmp.replace(base_path)
    print(f"backup        : {backup}")
    print(f"written       : {base_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
