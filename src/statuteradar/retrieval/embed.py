"""What exactly gets embedded.

Two choices matter and both are ablated rather than assumed:

1. **The citation header.** ``Chunk.header`` is ``"[GDPR] GDPR Art. 17(1)(a)"``.
   Prepending it gives the encoder the law and the address, which helps queries
   of the form "GDPR erasure" and hurts nothing but a few tokens. It is a switch
   (``with_header``) so the report can compare, not a belief.
2. **Truncation.** all-MiniLM-L6-v2 keeps 256 word-pieces. Phase 1 capped chunks
   at ~200 tokens, so a header plus body should fit; anything longer is silently
   cut by the encoder, which is why the chunk budget exists in the first place.

The encoder is chromadb's ONNX build of the same model, so there is no torch
dependency and no training: this is inference on a pretrained model, full stop.
"""

from __future__ import annotations

from statuteradar.schemas import Chunk

MODEL_NAME = "all-MiniLM-L6-v2"
EMBED_DIM = 384
MAX_WORDS = 256


def embedding_function():
    """The pretrained MiniLM encoder as a chromadb embedding function."""
    from chromadb.utils import embedding_functions

    return embedding_functions.DefaultEmbeddingFunction()


def embed_text(chunk: Chunk, *, with_header: bool = True) -> str:
    if not with_header:
        return chunk.text
    return f"{chunk.header}\n{chunk.text}"


def describe() -> dict[str, object]:
    """Recorded in every results file so a number can never float free of its model."""
    return {"model": MODEL_NAME, "dim": EMBED_DIM, "max_tokens": MAX_WORDS}
