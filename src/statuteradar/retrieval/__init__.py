"""Phase 2 - retrieval: dense, lexical, and fusion.

    embed.py    what text gets embedded (citation header + body, or body only)
    index.py    Chroma collection + BM25 index over data/processed/chunks.jsonl
    fusion.py   reciprocal rank fusion, plus the rank arithmetic behind it
    search.py   Retriever: one call, three modes
    metrics.py  Recall@k, MRR@k, nDCG@k - the numbers the ablation reports

The point of the ablation is not "hybrid is better". It is to measure, on 25
queries written before anything was tuned, whether fusing a lexical retriever
into a dense one recovers the statute-style exact matches ("r. 8(3)",
"1798.120(c)") that embeddings are known to blur.

`Retriever` / `Hit` / `load_chunks` are resolved lazily: importing this package
must not drag in chromadb, onnxruntime and numpy, or every test and CI job that
only wants `metrics` or `fusion` would need the 200 MB retrieval stack.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

__all__ = ["Hit", "Retriever", "load_chunks"]

if TYPE_CHECKING:  # pragma: no cover - typing only
    from statuteradar.retrieval.search import Hit, Retriever, load_chunks


def __getattr__(name: str) -> Any:
    if name in __all__:
        from statuteradar.retrieval import search

        return getattr(search, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
