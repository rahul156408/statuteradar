"""Parse the downloaded statutes into chunks.jsonl + one canonical .txt per law.

    .venv/Scripts/python scripts/ingest_corpus.py
    .venv/Scripts/python scripts/ingest_corpus.py --only gdpr
    .venv/Scripts/python scripts/ingest_corpus.py --max-tokens 200 --require-all

Before parsing, every file is checked against the SHA-256 in data/raw/manifest.json.
A mismatch stops the run: parsing bytes that no longer match the recorded
fingerprint would break the promise that every citation traces to one file.

Output (committed):
    data/processed/<law>.txt          canonical text the offsets point into
    data/processed/<law>.chunks.jsonl one chunk per line
    data/processed/chunks.jsonl       all laws, for Phase 2 indexing
    data/processed/corpus_stats.json  counts and token distribution
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.config import PROCESSED_DIR, RAW_DIR, REPO_ROOT  # noqa: E402
from statuteradar.ingest import ccpa, dpdp, gdpr, manifest, sources  # noqa: E402
from statuteradar.ingest.chunking import (
    SourceMeta,
    build_chunks,
    render_document,
)  # noqa: E402
from statuteradar.ingest.fetch import sha256_bytes  # noqa: E402
from statuteradar.io_jsonl import write_json, write_models  # noqa: E402
from statuteradar.schemas import Chunk  # noqa: E402

MANIFEST = RAW_DIR / "manifest.json"


def _verify(source: sources.Source, entries: dict[str, manifest.Entry]) -> Path:
    path = RAW_DIR / source.filename
    if not path.exists():
        raise SystemExit(
            f"{source.key}: {path.name} missing. Run "
            "`python scripts/download_sources.py` first."
        )
    entry = entries.get(source.key)
    if entry is None:
        print(f"  ! {source.key}: no manifest entry, hash NOT verified")
        return path
    actual = sha256_bytes(path.read_bytes())
    if actual != entry.sha256:
        raise SystemExit(
            f"{source.key}: SHA-256 mismatch.\n"
            f"  manifest {entry.sha256}\n  file     {actual}\n"
            "The file changed since it was recorded. Re-run download_sources.py "
            "--force (or --record if you replaced it on purpose) before ingesting."
        )
    return path


def _parse(source: sources.Source, path: Path) -> tuple[list, dict]:
    extra: dict = {}
    if source.key == "gdpr":
        units = gdpr.parse(path.read_text(encoding="utf-8"))
        extra["articles"] = len(gdpr.article_numbers(units))
        extra["recitals"] = len(gdpr.recital_numbers(units))
    elif source.key == "dpdp_act":
        units, stats = dpdp.parse_act(path)
        extra = {
            "sections": len({u.root_key for u in units}),
            "devanagari_lines_dropped": stats.devanagari_lines_dropped,
        }
    elif source.key == "dpdp_rules":
        units, stats = dpdp.parse_rules(path)
        extra = {
            "rules": len({u.root_key for u in units if u.root_key.startswith("r_")}),
            "schedules": len(
                {u.root_key for u in units if u.root_key.startswith("sch_")}
            ),
            "devanagari_lines_dropped": stats.devanagari_lines_dropped,
        }
    elif source.key == "ccpa":
        units = ccpa.parse(path.read_text(encoding="utf-8"))
        extra["sections"] = len(ccpa.section_numbers(units))
    else:  # pragma: no cover - registry guard
        raise SystemExit(f"no parser wired for {source.key}")
    return units, extra


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default=None)
    parser.add_argument("--max-tokens", type=int, default=200)
    parser.add_argument(
        "--require-all",
        action="store_true",
        help="fail if any of the four documents is missing",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    keys = (
        [part.strip() for part in args.only.split(",") if part.strip()]
        if args.only
        else [source.key for source in sources.SOURCES]
    )
    entries = manifest.load(MANIFEST)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    manifest_entry = entries.get("gdpr")  # any entry carries the retrieval policy

    all_chunks: list[Chunk] = []
    stats: dict[str, dict] = {}

    for key in keys:
        source = sources.BY_KEY[key]
        path = RAW_DIR / source.filename
        if not path.exists():
            if args.require_all:
                raise SystemExit(f"{key}: missing {path.name}; run download_sources.py")
            print(f"{key:11s} skipped (no {path.name})")
            continue

        path = _verify(source, entries)
        units, extra = _parse(source, path)
        document = render_document(units)
        retrieved_on = (
            entries[key].retrieved_on
            if key in entries
            else __import__("datetime").date.today().isoformat()
        )
        meta = SourceMeta(
            law=source.law,
            doc_title=source.doc_title,
            instrument_version=source.instrument_version,
            source_url=source.display_url,
            retrieved_on=__import__("datetime").date.fromisoformat(retrieved_on),
        )
        chunks = build_chunks(document, meta, max_tokens=args.max_tokens)

        # The slice property is the whole point of the canonical text; check it
        # here as well as in the tests so a bad parser cannot ship silently.
        for chunk in chunks:
            if document.text[chunk.char_start : chunk.char_end] != chunk.text:
                raise SystemExit(f"{chunk.chunk_id}: offsets do not match text")

        (PROCESSED_DIR / f"{key}.txt").write_text(document.text, encoding="utf-8")
        write_models(PROCESSED_DIR / f"{key}.chunks.jsonl", chunks)
        all_chunks.extend(chunks)

        tokens = [chunk.token_estimate for chunk in chunks]
        over = sum(1 for value in tokens if value > args.max_tokens)
        stats[key] = {
            "units": len(units),
            "chunks": len(chunks),
            "chars": len(document.text),
            "tokens_median": int(statistics.median(tokens)) if tokens else 0,
            "tokens_p95": sorted(tokens)[int(len(tokens) * 0.95)] if tokens else 0,
            "tokens_max": max(tokens) if tokens else 0,
            "chunks_over_budget": over,
            **extra,
        }
        print(
            f"{key:11s} units={len(units):>4d} chunks={len(chunks):>4d} "
            f"chars={len(document.text):>8,d} median_tokens={stats[key]['tokens_median']:>3d} "
            f"max={stats[key]['tokens_max']:>3d} over_budget={over}"
        )
        for name, value in extra.items():
            print(f"{'':11s} {name}={value}")

    if not all_chunks:
        print("nothing ingested")
        return 1

    write_models(PROCESSED_DIR / "chunks.jsonl", all_chunks)
    write_json(
        PROCESSED_DIR / "corpus_stats.json",
        {
            "schema_version": "1.0.0",
            "max_tokens": args.max_tokens,
            "total_chunks": len(all_chunks),
            "sources": stats,
        },
    )
    print(f"\ntotal chunks: {len(all_chunks)}")
    print(f"written to {PROCESSED_DIR.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
