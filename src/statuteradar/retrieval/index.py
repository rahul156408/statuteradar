"""Build the two indexes Phase 2 needs.

Analogy: the same library, two catalogues. The **dense** catalogue groups books by
what they are *about* ("when can we delete data?"), the **lexical** catalogue by
the words actually printed on the spine ("r. 8(3)", "1798.120(c)"). Statute
queries are full of identifiers that mean nothing to an embedding model and
everything to BM25, which is the entire hypothesis behind fusing them.

Both indexes are built from `data/processed/chunks.jsonl`, so Phase 1's canonical
text and hashes are the single source of truth. Chroma lives in `var/chroma`
(git-ignored); BM25 is rebuilt in memory on load, because it is a few hundred
milliseconds for 2,163 chunks and a serialised BM25 drifts with the tokeniser.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np

from statuteradar.config import CHROMA_DIR, VAR_DIR
from statuteradar.retrieval.embed import embed_text, embedding_function
from statuteradar.schemas import Chunk

COLLECTION_NAME = "sr_chunks_v1"
#: Embedding batch. 7 chunks/s measured on the target laptop (i5, 4 cores, CPU
#: ONNX build of MiniLM), so the whole corpus takes ~5 minutes; larger batches
#: barely help because the encoder splits internally at 32.
EMBED_BATCH = 256

_TOKEN = re.compile(r"[a-z0-9]+")

#: Deliberately tiny. "act", "data", "personal" appear in most chunks and carry no
#: signal; the rest of the grammar is left in, because a stopword list large
#: enough to matter is also large enough to delete "not" and "no".
STOPWORDS = frozenset(
    "a an and are as at be by for from has have if in into is it its of on or "
    "shall that the their there these this those to was were will with".split()
)


def tokenise(text: str) -> list[str]:
    """Lowercase alphanumeric tokens, minus stopwords and single characters.

    Numbers survive on purpose: "8", "1798", "120" are how citations are written.
    """
    return [
        token
        for token in _TOKEN.findall(text.lower())
        if token not in STOPWORDS and len(token) > 1
    ]


@dataclass(frozen=True)
class IndexStats:
    chunks: int
    collection_count: int
    seconds: float
    with_header: bool
    path: str


CACHE_FILE = VAR_DIR / "embeddings.npy"
CACHE_META = VAR_DIR / "embeddings.json"


def _load_cache(count: int, with_header: bool) -> np.ndarray | None:
    """Return cached vectors only if they were built from the same inputs."""
    if not (CACHE_FILE.exists() and CACHE_META.exists()):
        return None
    meta = json.loads(CACHE_META.read_text(encoding="utf-8"))
    if meta.get("count") != count or meta.get("with_header") != with_header:
        return None
    matrix = np.load(CACHE_FILE)
    return matrix if matrix.shape[0] == count else None


def _save_cache(matrix: np.ndarray, with_header: bool) -> None:
    VAR_DIR.mkdir(parents=True, exist_ok=True)
    np.save(CACHE_FILE, matrix)
    CACHE_META.write_text(
        json.dumps({"count": int(matrix.shape[0]), "with_header": with_header}),
        encoding="utf-8",
    )


def get_client(path: Path | None = None):
    import chromadb

    directory = Path(path) if path is not None else CHROMA_DIR
    directory.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(directory))


def build(
    chunks: Sequence[Chunk],
    *,
    with_header: bool = True,
    reset: bool = True,
    path: Path | None = None,
) -> IndexStats:
    """(Re)build the dense collection. Idempotent when `reset` is True."""
    client = get_client(path)
    if reset:
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:  # noqa: BLE001 - chroma raises different types by version
            pass
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_function(),
        metadata={"hnsw:space": "cosine"},
    )

    started = time.time()
    documents = [embed_text(chunk, with_header=with_header) for chunk in chunks]

    # Embedding is 7 chunks/s on the target laptop (~5 minutes for the corpus),
    # so the vectors are cached: a failed insert, an aborted run or a changed
    # HNSW setting must not cost another five minutes of CPU.
    matrix = _load_cache(len(documents), with_header)
    if matrix is None:
        encoder = embedding_function()
        rows: list[list[float]] = []
        for start in range(0, len(documents), EMBED_BATCH):
            window = documents[start : start + EMBED_BATCH]
            rows.extend([[float(x) for x in vector] for vector in encoder(window)])
            done = min(start + EMBED_BATCH, len(documents))
            print(
                f"  embedded {done}/{len(documents)} ({time.time() - started:.0f}s)",
                flush=True,
            )
        matrix = np.asarray(rows, dtype="float32")
        _save_cache(matrix, with_header)
    else:
        print(f"  embeddings reused from cache ({len(matrix)} vectors)", flush=True)

    # One insert at the end: per-batch inserts each committed to SQLite and made
    # a 5-minute job look like a hang. `.tolist()` also matters - chromadb
    # rejects a list of np.float32 scalars with a 300-line error.
    collection.add(
        ids=[chunk.chunk_id for chunk in chunks],
        embeddings=matrix.tolist(),
        documents=documents,
        metadatas=[
            {
                "law": chunk.law.value,
                "citation": chunk.citation,
                "tokens": chunk.token_estimate,
            }
            for chunk in chunks
        ],
    )
    seconds = time.time() - started
    return IndexStats(
        chunks=len(chunks),
        collection_count=collection.count(),
        seconds=seconds,
        with_header=with_header,
        path=str(Path(path) if path is not None else CHROMA_DIR),
    )
