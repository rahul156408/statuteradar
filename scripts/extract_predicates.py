"""Extract predicates from every chunk with Ollama.

    .venv/Scripts/python scripts/extract_predicates.py
    .venv/Scripts/python scripts/extract_predicates.py --limit 20
    .venv/Scripts/python scripts/extract_predicates.py --resume

Resume is the default behaviour: chunks whose predicate already exists in
data/processed/predicates.jsonl are skipped, and every LLM call is cached on
disk, so an interrupted 3-hour run restarts for free.

Outputs:
    data/processed/predicates.jsonl   one Predicate per chunk (when extraction
                                     succeeds; failures are skipped, not faked)
    var/extraction_failures.jsonl     {chunk_id, reason} for every failure
    var/extraction_stats.json        counts + timing, written at the end
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.config import (  # noqa: E402
    OLLAMA_MODEL,
    PROCESSED_DIR,
    ensure_dirs,
)
from statuteradar.extract import PROMPT_VERSION  # noqa: E402
from statuteradar.extract.extractor import extract_one  # noqa: E402
from statuteradar.io_jsonl import _stored_fields, read_models  # noqa: E402
from statuteradar.retrieval.search import load_chunks  # noqa: E402
from statuteradar.schemas import Predicate  # noqa: E402

FAILURES = Path(__file__).resolve().parents[1] / "var" / "extraction_failures.jsonl"
STATS = Path(__file__).resolve().parents[1] / "var" / "extraction_stats.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--limit", type=int, default=0, help="process only first N chunks"
    )
    parser.add_argument("--model", default=OLLAMA_MODEL, help="Ollama model name")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="skip chunks already in predicates.jsonl (default behaviour)",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="ignore existing predicates.jsonl and reprocess everything",
    )
    parser.add_argument(
        "--chunk-ids-file",
        default="",
        help="process only the chunk ids listed in this file (one per line)",
    )
    parser.add_argument(
        "--output",
        default="",
        help="write predicates here instead of data/processed/predicates.jsonl",
    )
    parser.add_argument(
        "--failures",
        default="",
        help="write failures here instead of var/extraction_failures.jsonl",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    ensure_dirs()
    all_chunks = load_chunks()
    chunk_by_id = {chunk.chunk_id: chunk for chunk in all_chunks}
    chunks = all_chunks
    if args.chunk_ids_file:
        wanted = {
            line.strip()
            for line in Path(args.chunk_ids_file)
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip() and not line.startswith("#")
        }
        known = {chunk.chunk_id for chunk in chunks}
        unknown = sorted(wanted - known)
        if unknown:
            print(f"warning: {len(unknown)} unknown chunk ids, e.g. {unknown[:3]}")
        chunks = [chunk for chunk in chunks if chunk.chunk_id in wanted]
        missing = sorted(wanted - {chunk.chunk_id for chunk in chunks})
        if missing:
            raise SystemExit(f"{len(missing)} requested chunks not in corpus")
    if args.limit:
        chunks = chunks[: args.limit]

    output = Path(args.output) if args.output else PROCESSED_DIR / "predicates.jsonl"
    failures_path = Path(args.failures) if args.failures else FAILURES
    existing: dict[str, Predicate] = {}
    if output.exists() and not args.no_resume:
        for predicate in read_models(output, Predicate):
            existing[predicate.chunk_id] = predicate
        print(f"resuming: {len(existing)} predicates already present")

    # Failures file is rebuilt each run so it reflects this run only.
    failures_path.parent.mkdir(parents=True, exist_ok=True)
    failures_path.write_text("", encoding="utf-8")

    todo = [chunk for chunk in chunks if chunk.chunk_id not in existing]
    print(f"chunks: {len(chunks)}  to process: {len(todo)}  model: {args.model}")

    predicates: list[Predicate] = list(existing.values())
    failures: list[dict] = []
    started = time.time()
    ok = 0
    retry_ok = 0
    failed = 0

    for index, chunk in enumerate(todo, start=1):
        parent = (
            chunk_by_id.get(chunk.parent_chunk_id) if chunk.parent_chunk_id else None
        )
        predicate, status = extract_one(
            chunk,
            model=args.model,
            parent_text=parent.text if parent is not None else None,
            parent_citation=parent.citation if parent is not None else None,
        )
        if predicate is None:
            failed += 1
            failures.append({"chunk_id": chunk.chunk_id, "reason": status})
            with failures_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(failures[-1], ensure_ascii=False) + "\n")
        else:
            predicates.append(predicate)
            # Flush after every chunk so a crash loses at most one record.
            with output.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(
                    json.dumps(
                        _stored_fields(predicate), ensure_ascii=False, sort_keys=True
                    )
                    + "\n"
                )
            if status == "retry_ok":
                retry_ok += 1
            else:
                ok += 1
        elapsed = time.time() - started
        rate = (index / elapsed) if elapsed else 0.0
        eta = (len(todo) - index) / rate if rate else 0.0
        print(
            f"  [{index}/{len(todo)}] {chunk.chunk_id:40s} {status:10s} "
            f"elapsed {elapsed:7.0f}s  eta {eta:7.0f}s",
            flush=True,
        )

    STATS.write_text(
        json.dumps(
            {
                "model": args.model,
                "prompt_version": PROMPT_VERSION,
                "chunks": len(chunks),
                "predicates": len(predicates),
                "ok": ok,
                "retry_ok": retry_ok,
                "failed": failed,
                "seconds": round(time.time() - started, 1),
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    print(
        f"\ndone: {len(predicates)} predicates, {failed} failures, "
        f"{time.time() - started:.0f}s. written: {output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
