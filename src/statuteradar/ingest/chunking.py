"""LawUnit list -> canonical document text -> Chunk list.

Analogy: this is the photocopier. The canonical document is one long sheet of
paper; every chunk is a rectangle copied off it, and the offsets are the
coordinates of that rectangle. That is the rule this module enforces:

    document.text[chunk.char_start:chunk.char_end] == chunk.text

which a test checks for every chunk. It means a citation can be re-verified from
the canonical text alone, without re-running the parser.

Budget: ~200 tokens, because all-MiniLM-L6-v2 truncates at 256 word-pieces. Units
longer than the budget are cut on sentence boundaries; a single sentence longer
than the budget is cut on word boundaries and the parts are numbered.

One deliberate deviation from the plan: points are **not** given their lead-in
repeated, because prepending text would break the slice property above. The
lead-in is its own chunk and the point's ``parent_chunk_id`` points at it, so a
retriever can pull both. The "repeat the lead-in" variant stays as a Phase 2
ablation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Sequence

from statuteradar.ingest.provisions import LawUnit
from statuteradar.schemas import Chunk, LawCode, estimate_tokens, sha256_text

MAX_TOKENS = 200
SENTENCE_BREAK = re.compile(r"(?<=[.;])\s+")


@dataclass(frozen=True)
class SourceMeta:
    law: LawCode
    doc_title: str
    instrument_version: str
    source_url: str
    retrieved_on: date


@dataclass
class Document:
    text: str
    spans: list[tuple[LawUnit, int, int]]

    def slice(self, start: int, end: int) -> str:
        return self.text[start:end]


def render_document(units: Sequence[LawUnit]) -> Document:
    """Concatenate units into one text, remembering each unit's character range."""
    parts: list[str] = []
    spans: list[tuple[LawUnit, int, int]] = []
    cursor = 0
    for unit in units:
        if parts:
            parts.append("\n\n")
            cursor += 2
        start = cursor
        parts.append(unit.text)
        cursor += len(unit.text)
        spans.append((unit, start, cursor))
    return Document(text="".join(parts), spans=spans)


def _atoms(text: str, start: int, limit: int) -> list[tuple[int, int]]:
    """Absolute spans of sentence-sized pieces, each no longer than the budget."""
    pieces: list[str] = [piece for piece in SENTENCE_BREAK.split(text) if piece.strip()]
    spans: list[tuple[int, int]] = []
    cursor = 0
    for piece in pieces:
        index = text.find(piece, cursor)
        if index < 0:  # pragma: no cover - defensive
            index = cursor
        piece_start = start + index
        piece_end = piece_start + len(piece)
        cursor = index + len(piece)
        if estimate_tokens(piece) <= limit:
            spans.append((piece_start, piece_end))
        else:
            spans.extend(_hard_split(piece, piece_start, limit))
    return spans


def _hard_split(piece: str, start: int, limit: int) -> list[tuple[int, int]]:
    """Cut an over-long sentence on word boundaries."""
    spans: list[tuple[int, int]] = []
    words: list[tuple[int, int]] = [
        (match.start(), match.end()) for match in re.finditer(r"\S+", piece)
    ]
    group_start = 0
    for index in range(1, len(words) + 1):
        candidate = piece[words[group_start][0] : words[index - 1][1]]
        over = estimate_tokens(candidate) > limit
        if over and index - 1 > group_start:
            spans.append((start + words[group_start][0], start + words[index - 2][1]))
            group_start = index - 1
    spans.append((start + words[group_start][0], start + words[-1][1]))
    return spans


def _pack(atoms: list[tuple[int, int]], text: str, limit: int) -> list[tuple[int, int]]:
    """Greedily merge adjacent atoms while they fit the budget."""
    if not atoms:
        return []
    groups: list[tuple[int, int]] = []
    current_start, current_end = atoms[0]
    for start, end in atoms[1:]:
        if estimate_tokens(text[current_start:end]) <= limit:
            current_end = end
        else:
            groups.append((current_start, current_end))
            current_start, current_end = start, end
    groups.append((current_start, current_end))
    return groups


def build_chunks(
    document: Document,
    meta: SourceMeta,
    *,
    max_tokens: int = MAX_TOKENS,
) -> list[Chunk]:
    prefix = meta.law.value.lower()
    chunks: list[Chunk] = []

    for unit, start, end in document.spans:
        text = document.text[start:end]
        atoms = _atoms(text, start, max_tokens)
        groups = _pack(atoms, document.text, max_tokens) or [(start, end)]

        for index, (chunk_start, chunk_end) in enumerate(groups, start=1):
            body = document.text[chunk_start:chunk_end]
            if not body.strip():
                continue
            part = index > 1
            chunk_id = f"{prefix}:{unit.unit_key}" + (f"_p{index}" if part else "")
            citation = unit.citation
            short = unit.citation_short
            sequence = unit.sequence_label
            if part:
                citation = f"{citation} (part {index})"
                short = f"{short} (part {index})"
                sequence = f"{sequence} part {index}" if sequence else f"part {index}"

            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    law=meta.law,
                    instrument_version=meta.instrument_version,
                    doc_title=meta.doc_title,
                    hierarchy=list(unit.hierarchy),
                    citation=citation,
                    citation_short=short,
                    sequence_label=sequence,
                    parent_chunk_id=(
                        f"{prefix}:{unit.parent_key}" if unit.parent_key else None
                    ),
                    is_definition=unit.is_definition,
                    text=body,
                    char_start=chunk_start,
                    char_end=chunk_end,
                    sha256=sha256_text(body),
                    token_estimate=estimate_tokens(body),
                    topics=list(unit.topics),
                    source_url=meta.source_url,
                    retrieved_on=meta.retrieved_on,
                )
            )
    return chunks
