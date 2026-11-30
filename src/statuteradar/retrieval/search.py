"""One retriever, three modes, identical interfaces.

    mode="dense"   Chroma + MiniLM cosine similarity
    mode="bm25"    Okapi BM25 over the same text
    mode="hybrid"  both, fused with reciprocal rank fusion

Every mode returns the same `Hit` objects, so the evaluation harness cannot
accidentally compare unlike things. Scores are *not* comparable across modes and
are kept only for inspection; fusion uses ranks, never scores.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Sequence

from statuteradar.config import PROCESSED_DIR
from statuteradar.ingest.chunking import build_chunks  # noqa: F401  (re-exported docs)
from statuteradar.io_jsonl import read_models
from statuteradar.retrieval.embed import embed_text, embedding_function
from statuteradar.retrieval.fusion import DEFAULT_K, reciprocal_rank_fusion
from statuteradar.retrieval.index import COLLECTION_NAME, get_client, tokenise
from statuteradar.schemas import Chunk

Mode = Literal["dense", "bm25", "hybrid"]


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    score: float
    rank: int
    mode: str


def load_chunks(path: Path | None = None) -> list[Chunk]:
    target = Path(path) if path is not None else PROCESSED_DIR / "chunks.jsonl"
    if not target.exists():
        raise SystemExit(
            f"{target} missing. Run scripts/ingest_corpus.py before building an index."
        )
    return read_models(target, Chunk)


class Retriever:
    """Loads both indexes once and answers queries from either or both."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        *,
        with_header: bool = True,
        chroma_path: Path | None = None,
        k_rrf: int = DEFAULT_K,
    ) -> None:
        from rank_bm25 import BM25Okapi

        self.chunks = list(chunks)
        self.by_id = {chunk.chunk_id: chunk for chunk in self.chunks}
        self.with_header = with_header
        self.k_rrf = k_rrf

        self._documents = [
            tokenise(embed_text(chunk, with_header=with_header))
            for chunk in self.chunks
        ]
        self._bm25 = BM25Okapi(self._documents)
        self._ids = [chunk.chunk_id for chunk in self.chunks]

        client = get_client(chroma_path)
        self._collection = client.get_collection(
            name=COLLECTION_NAME, embedding_function=embedding_function()
        )
        if self._collection.count() != len(self.chunks):
            raise SystemExit(
                f"index/collection mismatch: {self._collection.count()} vectors vs "
                f"{len(self.chunks)} chunks. Re-run scripts/build_index.py."
            )

    # ---------------- individual retrievers ----------------
    def dense(self, query: str, k: int = 10) -> list[str]:
        result = self._collection.query(query_texts=[query], n_results=k)
        return list(result["ids"][0])

    def lexical(self, query: str, k: int = 10) -> list[str]:
        tokens = tokenise(query)
        if not tokens:
            return []
        scores = self._bm25.get_scores(tokens)
        best = sorted(range(len(scores)), key=lambda i: (-scores[i], self._ids[i]))[:k]
        return [self._ids[i] for i in best if scores[i] > 0]

    # ---------------- facade ----------------
    def search(
        self, query: str, *, k: int = 10, mode: Mode = "hybrid", pool: int = 50
    ) -> list[Hit]:
        """Return the top-k chunk ids for one query.

        `pool` is how deep each retriever looks before fusion. It is larger than k
        because RRF can only promote a document that at least one retriever
        actually returned.
        """
        if mode == "dense":
            return [
                Hit(cid, 0.0, i, mode) for i, cid in enumerate(self.dense(query, k), 1)
            ]

        if mode == "bm25":
            return [
                Hit(cid, 0.0, i, mode)
                for i, cid in enumerate(self.lexical(query, k), 1)
            ]

        fused = reciprocal_rank_fusion(
            [self.dense(query, pool), self.lexical(query, pool)], k=self.k_rrf
        )
        return [
            Hit(cid, score, i, mode)
            for i, (cid, score) in enumerate(fused[:k], start=1)
        ]

    def rank_list(self, query: str, *, k: int = 10, mode: Mode = "hybrid") -> list[str]:
        return [hit.chunk_id for hit in self.search(query, k=k, mode=mode)]

    def citation(self, chunk_id: str) -> str:
        chunk = self.by_id.get(chunk_id)
        return chunk.citation if chunk else chunk_id
