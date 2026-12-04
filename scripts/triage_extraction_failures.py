"""Reproduce the read-only failure grouping for a completed v1.1 extraction."""

from __future__ import annotations

import argparse
import collections
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERMINAL = {".", "!", "?", ")", "]", '"', "\u201d", ":"}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def grounding_bucket(text: str) -> str:
    words = len(text.split())
    cut = (
        (text.rstrip()[-1:] or "") not in TERMINAL
        or "." not in text
        or text[:1].islower()
    )
    if words < 8:
        return "fragment_under_8_words"
    if words < 60 and cut:
        return "fragment_under_60_words"
    if words >= 60:
        return "long_provision_60_plus_words"
    return "clean_short_or_medium"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--failures",
        type=Path,
        default=ROOT / "var/extraction_failures_v11_full.jsonl",
    )
    parser.add_argument(
        "--chunks", type=Path, default=ROOT / "data/processed/chunks.jsonl"
    )
    parser.add_argument(
        "--predicates", type=Path, default=ROOT / "data/processed/predicates.jsonl"
    )
    args = parser.parse_args()

    for path in (args.failures, args.chunks, args.predicates):
        if not path.is_file():
            parser.error(f"input file does not exist: {path}")

    failure_rows = read_jsonl(args.failures)
    chunks = {row["chunk_id"]: row for row in read_jsonl(args.chunks)}
    predicate_ids = {row["chunk_id"] for row in read_jsonl(args.predicates)}
    reasons_by_id: dict[str, list[str]] = collections.defaultdict(list)
    for row in failure_rows:
        reasons_by_id[str(row["chunk_id"])].append(str(row["reason"]))

    # Each chunk gets one primary reason, even when its first attempt and retry
    # failed differently. Check JSON and grounding first, then the singletons.
    groups: dict[str, set[str]] = collections.defaultdict(set)
    for chunk_id, reasons in reasons_by_id.items():
        joined = "\n".join(reasons)
        if "model did not return JSON" in joined:
            group = "model_did_not_return_json"
        elif "grounding failed" in joined:
            chunk = chunks.get(chunk_id)
            group = (
                grounding_bucket(str(chunk.get("text", "")))
                if chunk
                else "grounding_chunk_missing"
            )
        elif "timed out" in joined:
            group = "ollama_timeout"
        elif "numeric constraint needs a classified action" in joined:
            group = "numeric_constraint_unclassified_action"
        else:
            group = "other_failure"
        groups[group].add(chunk_id)

    by_law = collections.Counter(
        str(chunks[chunk_id].get("law", "unknown"))
        for chunk_id in reasons_by_id
        if chunk_id in chunks
    )
    covered_failures = set(reasons_by_id) & predicate_ids
    no_json_ids = groups["model_did_not_return_json"]
    no_json_words = [len(chunks[c]["text"].split()) for c in no_json_ids if c in chunks]
    no_json_chars = [len(chunks[c]["text"]) for c in no_json_ids if c in chunks]

    print(f"failure rows: {len(failure_rows)}")
    print(f"distinct failed chunks: {len(reasons_by_id)}")
    print(f"duplicate retry rows: {len(failure_rows) - len(reasons_by_id)}")
    print(f"failed chunks already covered by a predicate: {len(covered_failures)}")
    print(
        f"failed chunks without a predicate: {len(set(reasons_by_id) - predicate_ids)}"
    )
    print("\nFailure groups (one primary group per chunk):")
    for group, ids in sorted(groups.items()):
        print(f"  {group}: {len(ids)}")
    print(f"\nFailed chunks by law: {dict(sorted(by_law.items()))}")
    grounding_total = sum(
        len(groups[name])
        for name in (
            "fragment_under_8_words",
            "fragment_under_60_words",
            "long_provision_60_plus_words",
            "clean_short_or_medium",
        )
    )
    print(f"grounding buckets total: {grounding_total}")
    if no_json_words:
        print(
            "JSON-failure word counts: "
            f"min={min(no_json_words)}, median={statistics.median(no_json_words):g}, "
            f"max={max(no_json_words)}"
        )
        print(
            "JSON-failure character counts: "
            f"min={min(no_json_chars)}, median={statistics.median(no_json_chars):g}, "
            f"max={max(no_json_chars)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
