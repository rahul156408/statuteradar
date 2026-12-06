"""Phase 7 - the surface. One endpoint that turns a profile into a report.

The reason this exists is not decoration: a finding is only reviewable if a lawyer
can see, on one page, which two provisions were compared, what each says verbatim,
and which arithmetic step produced the verdict. So the API returns the `Report`
exactly as the engine built it - nothing is recomputed in the browser, and the
proof trace is not summarised away.

No model call happens here. Predicates are loaded from disk, so a request is
deterministic and takes milliseconds; the LLM ran during extraction, not at
question time.
"""

from __future__ import annotations

import json
import shutil
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

try:
    import python_multipart  # noqa: F401  (the python-multipart package)
    from fastapi import UploadFile, File

    _MULTIPART_AVAILABLE = True
except (ImportError, ModuleNotFoundError):
    _MULTIPART_AVAILABLE = False
    UploadFile = None  # type: ignore[misc, assignment]
    File = None  # type: ignore[misc, assignment]

from statuteradar import __version__
from statuteradar.config import DATA_DIR, PROCESSED_DIR
from statuteradar.io_jsonl import read_models
from statuteradar.reason.engine import analyse
from statuteradar.schemas import LawCode, Predicate, Profile, Report

STATIC_DIR = Path(__file__).with_name("static")
PREDICATES_PATH = PROCESSED_DIR / "predicates.jsonl"
GOLDEN_PATH = DATA_DIR / "golden" / "cases.jsonl"
UPLOADS_DIR = PROCESSED_DIR / "uploaded"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

DISCLAIMER = (
    "Decision support only - not legal advice. Every finding requires review by a "
    "qualified lawyer."
)


@lru_cache(maxsize=1)
def load_predicates(path: str = str(PREDICATES_PATH)) -> list[Predicate]:
    """Load once per process. 2,040 rows are small enough to keep resident."""
    return read_models(Path(path), Predicate)


@lru_cache(maxsize=1)
def example_profile() -> dict:
    """The anchor golden case, so the demo starts from an auditable input."""
    lines = [
        line
        for line in GOLDEN_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for line in lines:
        case = json.loads(line)
        return case["profile"]
    raise RuntimeError("no golden case to use as the example")


def _generic_chunk_text(text: str, source_name: str) -> list["Chunk"]:
    """Split raw statute text into ~200-token chunks without law-specific parsing.

    Used for uploaded files that have no dedicated parser. Each chunk gets a
    unique id under the ``uploaded:`` namespace so it never collides with the
    committed corpus ids.
    """
    from statuteradar.ingest.chunking import (
        MAX_TOKENS,
        SourceMeta,
        build_chunks,
        render_document,
    )
    from statuteradar.ingest.provisions import make_unit

    unit = make_unit(
        law=LawCode.GDPR,
        root_key="uploaded",
        unit_key="uploaded",
        parent_key=None,
        level=1,
        sequence_label=None,
        citation=f"Uploaded: {source_name}",
        citation_short=source_name,
        hierarchy=(source_name,),
        text=text,
        is_definition=False,
    )

    document = render_document([unit])
    meta = SourceMeta(
        law=LawCode.GDPR,
        doc_title=source_name,
        instrument_version="uploaded",
        source_url=f"uploaded://{source_name}",
        retrieved_on=date.today(),
    )
    chunks = build_chunks(document, meta, max_tokens=MAX_TOKENS)
    for chunk in chunks:
        chunk.chunk_id = f"uploaded:{source_name}:{chunk.chunk_id}"
    return chunks


def create_app(predicates_path: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="StatuteRadar",
        description="Cross-jurisdictional data-protection conflict detection. Decision support, not legal advice.",
        version=__version__,
    )

    _predicates: list[Predicate] = list(
        load_predicates(str(predicates_path or PREDICATES_PATH))
    )
    _chunks_path = UPLOADS_DIR / "chunks.jsonl"
    _predicates_path = UPLOADS_DIR / "predicates.jsonl"

    def predicates() -> list[Predicate]:
        return _predicates

    def _reload_from_disk() -> None:
        nonlocal _predicates
        base = list(load_predicates(str(predicates_path or PREDICATES_PATH)))
        if _predicates_path.exists():
            try:
                from statuteradar.io_jsonl import read_models

                uploaded = read_models(_predicates_path, Predicate)
                existing_ids = {p.predicate_id for p in base}
                for p in uploaded:
                    if p.predicate_id not in existing_ids:
                        base.append(p)
                        existing_ids.add(p.predicate_id)
            except Exception:
                pass
        _predicates = base

    _reload_from_disk()

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "predicates": len(predicates()),
            "curated": sum(
                1 for p in predicates() if p.extraction.model.startswith("manual:")
            ),
            "today": date.today().isoformat(),
            "uploaded": sum(
                1 for p in predicates() if p.chunk_id.startswith("uploaded:")
            ),
            "upload_available": _MULTIPART_AVAILABLE,
        }

    @app.get("/api/example")
    def example() -> dict:
        return example_profile()

    @app.post("/api/analyse")
    def run(profile: Profile) -> dict:
        report: Report = analyse(profile, predicates())
        return report.model_dump(mode="json")

    if _MULTIPART_AVAILABLE:

        async def _handle_upload(file: UploadFile) -> dict:
            from statuteradar.io_jsonl import read_models, _stored_fields

            filename = file.filename or "upload"
            suffix = Path(filename).suffix.lower()
            content_bytes = await file.read()

            if suffix == ".jsonl":
                text = content_bytes.decode("utf-8")
                lines = [ln for ln in text.splitlines() if ln.strip()]
                new_preds: list[Predicate] = []
                errors: list[str] = []
                for i, line in enumerate(lines, start=1):
                    try:
                        pred = Predicate.model_validate_json(line)
                        new_preds.append(pred)
                    except Exception as exc:
                        errors.append(f"line {i}: {exc}")
                if errors:
                    raise HTTPException(
                        status_code=422,
                        detail={"errors": errors[:20], "parsed": len(new_preds)},
                    )
                if not new_preds:
                    raise HTTPException(
                        status_code=400, detail="no predicates found in file"
                    )

                existing = list(predicates())
                existing_ids = {p.predicate_id for p in existing}
                added = 0
                for p in new_preds:
                    if p.predicate_id not in existing_ids:
                        existing.append(p)
                        existing_ids.add(p.predicate_id)
                        added += 1

                with _predicates_path.open("a", encoding="utf-8") as fh:
                    for p in new_preds:
                        fh.write(
                            json.dumps(
                                _stored_fields(p), ensure_ascii=False, sort_keys=True
                            )
                            + "\n"
                        )

                nonlocal _predicates
                _predicates = existing
                return {
                    "status": "ok",
                    "type": "predicates",
                    "parsed": len(new_preds),
                    "added": added,
                    "total_predicates": len(_predicates),
                }

            elif suffix in (".txt", ".md", ".text"):
                text = content_bytes.decode("utf-8")
                if not text.strip():
                    raise HTTPException(status_code=400, detail="file is empty")

                chunks = _generic_chunk_text(text, filename)
                with _chunks_path.open("a", encoding="utf-8") as fh:
                    for c in chunks:
                        fh.write(
                            json.dumps(
                                _stored_fields(c), ensure_ascii=False, sort_keys=True
                            )
                            + "\n"
                        )
                return {
                    "status": "ok",
                    "type": "chunks",
                    "chunks_created": len(chunks),
                    "note": "Chunks stored. Run extraction (scripts/extract_predicates.py) to generate predicates for analysis.",
                }

            else:
                raise HTTPException(
                    status_code=400,
                    detail=f"unsupported file type: {suffix}. Use .jsonl, .txt, or .md",
                )

        @app.post("/api/upload")
        async def upload(file: UploadFile = File(...)) -> dict:
            """Upload a statute document or a predicates JSONL file.

            - ``.jsonl``: each line must be a valid Predicate; merged into corpus.
            - ``.txt`` / ``.md``: chunked generically and stored as chunks.
            """
            return await _handle_upload(file)

    return app


app = create_app()
