"""Phase 1 - turn four official documents into a citation-verified chunk store.

Layout:

    sources.py    the registry: official URL, filename, validation markers
    fetch.py      polite download, challenge detection, SHA-256 of the bytes
    manifest.py   data/raw/manifest.json <-> the generated table in SOURCES.md
    textnorm.py   whitespace/unicode normalisation, Devanagari line filter
    pdftext.py    PDF words -> lines, with margin-column and header removal
    provisions.py LawUnit: one addressable piece of law, with its citation
    gdpr.py       EUR-Lex XHTML  -> LawUnit list   (99 articles + 173 recitals)
    dpdp.py       MeitY PDFs     -> LawUnit list   (44 sections / 23 rules + 7 schedules)
    ccpa.py       leginfo HTML   -> LawUnit list   (ss. 1798.100-1798.199.100)
    chunking.py   LawUnit list   -> Chunk list     (200-token budget)
"""

from statuteradar.ingest.chunking import build_chunks, render_document
from statuteradar.ingest.provisions import LawUnit

__all__ = ["LawUnit", "build_chunks", "render_document"]
