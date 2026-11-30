"""Build the dense index over data/processed/chunks.jsonl.

    .venv/Scripts/python scripts/build_index.py
    .venv/Scripts/python scripts/build_index.py --no-header   # ablation variant

The collection is rebuilt from scratch each time (2,163 chunks, a couple of
minutes on CPU). Rebuilding rather than updating is deliberate: an index that
silently kept stale vectors after a re-ingest would make every recall number in
the report a lie.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.config import CHROMA_DIR, REPO_ROOT  # noqa: E402
from statuteradar.retrieval import index, search  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="embed body text only (ablation: does the citation header help?)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="index only the first N chunks (smoke test; do not evaluate on this)",
    )
    parser.add_argument(
        "--reembed",
        action="store_true",
        help="ignore the cached embeddings and call the encoder again",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.reembed:
        for path in (index.CACHE_FILE, index.CACHE_META):
            path.unlink(missing_ok=True)

    chunks = search.load_chunks()
    if args.limit:
        chunks = chunks[: args.limit]
    print(f"chunks: {len(chunks)}")
    stats = index.build(chunks, with_header=not args.no_header)
    print(
        f"collection: {stats.collection_count} vectors, {stats.seconds:.1f}s, "
        f"header={'yes' if stats.with_header else 'no'}"
    )
    print(
        f"path: {Path(stats.path).relative_to(REPO_ROOT) if Path(stats.path).is_relative_to(REPO_ROOT) else stats.path}"
    )
    if stats.collection_count != len(chunks):
        print("MISMATCH: collection size differs from chunk count", file=sys.stderr)
        return 1
    print(f"chroma dir: {CHROMA_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
