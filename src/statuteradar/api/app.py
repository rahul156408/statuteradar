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
from statuteradar.schemas import (
    ChildrenPolicy,
    DataProcessing,
    LawCode,
    Organisation,
    Predicate,
    Profile,
    Report,
    RetentionPeriod,
    StorageLocation,
    Transfer,
    TransferMechanism,
)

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


import re as _re
import time as _time


def _parse_workflow_json(text: str) -> Profile:
    """Parse a JSON string into a Profile (unwrap 'profile' key if present)."""
    data = json.loads(text)
    if (
        isinstance(data, dict)
        and "profile" in data
        and isinstance(data["profile"], dict)
    ):
        data = data["profile"]
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    if "profile_id" not in data:
        data["profile_id"] = "workflow_" + str(int(_time.time()))
    if "created_at" not in data:
        data["created_at"] = datetime.now(timezone.utc).isoformat()
    return Profile.model_validate(data)


def _parse_workflow_text(text: str) -> Profile | None:
    """Best-effort heuristic extraction of a Profile from free-text workflow.

    Returns None when not enough information could be extracted.
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return None

    text_lower = text.lower()
    org_name = "Unnamed organisation"
    sector = "unspecified"
    employee_band = "11-50"

    # Organisation name
    for ln in lines:
        low = ln.lower()
        for prefix in ("company:", "organisation:", "organization:", "name:"):
            if low.startswith(prefix):
                org_name = ln.split(":", 1)[1].strip()[:120]
                break
        if org_name != "Unnamed organisation":
            break
    if org_name == "Unnamed organisation":
        first = lines[0]
        if not any(
            kw in first.lower()
            for kw in (
                "collect",
                "store",
                "retain",
                "transfer",
                "share",
                "process",
                "serve",
            )
        ):
            org_name = first[:120]

    # Sector
    for kw in (
        "saas",
        "healthcare",
        "health",
        "fintech",
        "finance",
        "retail",
        "ecommerce",
        "education",
        "edtech",
        "adtech",
        "logistics",
        "media",
    ):
        if kw in text_lower:
            sector = kw
            break

    # Employee band
    m = _re.search(r"employees?[:\s]+(\d[\d,]*)\s*(?:to|-)\s*(\d[\d,]*)", text, _re.I)
    if m:
        n = int(m.group(2).replace(",", ""))
    else:
        m = _re.search(r"(\d[\d,]*)\s*(?:to|-)\s*(\d[\d,]*)\s*employees", text, _re.I)
        if m:
            n = int(m.group(2).replace(",", ""))
        else:
            m = _re.search(r"employees?[:\s]+(\d[\d,]*)", text, _re.I)
            n = int(m.group(1).replace(",", "")) if m else 0
    if n:
        if n <= 10:
            employee_band = "1-10"
        elif n <= 50:
            employee_band = "11-50"
        elif n <= 250:
            employee_band = "51-250"
        elif n <= 1000:
            employee_band = "251-1000"
        else:
            employee_band = "1000+"

    # Countries
    country_names = {
        "germany": "DE",
        "france": "FR",
        "ireland": "IE",
        "india": "IN",
        "united states": "US",
        "usa": "US",
        "us": "US",
        "california": "US",
        "united kingdom": "UK",
        "uk": "UK",
        "spain": "ES",
        "italy": "IT",
        "netherlands": "NL",
        "belgium": "BE",
        "austria": "AT",
        "portugal": "PT",
        "sweden": "SE",
        "denmark": "DK",
        "finland": "FI",
        "norway": "NO",
        "poland": "PL",
        "japan": "JP",
        "australia": "AU",
        "canada": "CA",
        "brazil": "BR",
        "singapore": "SG",
        "south korea": "KR",
        "korea": "KR",
    }
    valid_codes = {
        "DE",
        "FR",
        "IE",
        "IN",
        "US",
        "UK",
        "ES",
        "IT",
        "NL",
        "BE",
        "AT",
        "PT",
        "SE",
        "DK",
        "FI",
        "NO",
        "PL",
        "JP",
        "AU",
        "CA",
        "BR",
        "SG",
        "KR",
    }
    countries_found: set[str] = set()
    for m in _re.finditer(r"\b([A-Z]{2})\b", text):
        if m.group(1) in valid_codes:
            countries_found.add(m.group(1))
    for name, code in country_names.items():
        if name in text_lower:
            countries_found.add(code)
    if not countries_found:
        return None  # can't determine jurisdiction → not enough info
    countries_list = sorted(countries_found)

    # Negation check for children (needed before category extraction)
    _negated_children = any(
        neg in text_lower
        for neg in (
            "do not process children",
            "don't process children",
            "no children",
            "not process children",
            "does not process children",
            "doesn't process children",
            "no minors",
            "not minors",
        )
    )

    # Data categories
    cat_keywords = {
        "contact": ["email", "phone", "address", "contact"],
        "identity": ["name", "passport", "identity", "ssn", "id number"],
        "financial": [
            "payment",
            "credit card",
            "bank",
            "financial",
            "billing",
            "invoice",
        ],
        "health": ["health", "medical", "patient", "diagnosis", "prescription"],
        "biometric": ["biometric", "fingerprint", "face recognition", "iris"],
        "children_data": ["children", "minor", "child", "kids", "under 13", "under 16"],
        "location": ["location", "gps", "geolocation"],
        "traffic_data": [
            "log",
            "traffic",
            "usage",
            "telemetry",
            "analytics",
            "browsing",
        ],
        "credentials": ["password", "credential", "token", "api key", "secret"],
    }
    categories_found: set[str] = set()
    for cat, keywords in cat_keywords.items():
        if cat == "children_data" and _negated_children:
            continue
        if any(kw in text_lower for kw in keywords):
            categories_found.add(cat)
    if not categories_found:
        return None  # no data categories → not enough info

    # Retention days (default 365, override if found)
    retention_days: dict[str, int] = {c: 365 for c in categories_found}
    for m in _re.finditer(
        r"retain(?:ed)?\s+(?:for\s+)?(\d+)\s*(days?|years?|months?)", text, _re.I
    ):
        val = int(m.group(1))
        unit = m.group(2).lower()
        if "year" in unit:
            val *= 365
        elif "month" in unit:
            val *= 30
        for c in categories_found:
            retention_days[c] = val
    for m in _re.finditer(
        r"retention[:\s]+(\d+)\s*(days?|years?|months?)", text, _re.I
    ):
        val = int(m.group(1))
        unit = m.group(2).lower()
        if "year" in unit:
            val *= 365
        elif "month" in unit:
            val *= 30
        for c in categories_found:
            retention_days[c] = val

    # Transfers
    transfers = []
    transfer_mechanism_map = {
        "sccs": ["scc", "standard contractual"],
        "adequacy": ["adequacy"],
        "consent": ["consent"],
        "bcr": ["bcr", "binding corporate"],
        "contract": ["contract"],
    }
    for m in _re.finditer(
        r"(?:transfer|share|send)\s+(?:data\s+)?(?:to|with)\s+([^.;\n]+)", text, _re.I
    ):
        recipient = m.group(1).strip()[:120]
        mech_text = recipient.lower()
        mechanism = TransferMechanism.NONE
        for mech, keywords in transfer_mechanism_map.items():
            if any(kw in mech_text for kw in keywords):
                mechanism = TransferMechanism(mech)
                break
        # Try to find destination country in the recipient text
        to_country = countries_list[0]
        for name, code in country_names.items():
            if name in recipient.lower():
                to_country = code
                break
        for code in countries_found:
            if code in recipient.upper().split():
                to_country = code
                break
        transfers.append(
            Transfer(
                category="any_personal_data",
                from_country=countries_list[0],
                to_country=to_country,
                mechanism=mechanism,
                recipient=recipient,
            )
        )

    # Children
    processes_children = not _negated_children and any(
        kw in text_lower
        for kw in ("children", "minor", "child", "kids", "under 13", "under 16")
    )
    youngest_age = None
    if processes_children:
        m = _re.search(r"under\s+(\d+)", text, _re.I)
        youngest_age = int(m.group(1)) if m else 16
    age_assurance = "none"
    if "verified" in text_lower or "verification" in text_lower:
        age_assurance = "verified"
    elif "self-declared" in text_lower or "self declared" in text_lower:
        age_assurance = "self_declared"
    parental_consent = "none"
    if "verifiable" in text_lower:
        parental_consent = "verifiable"
    elif "parental consent" in text_lower or "parent consent" in text_lower:
        parental_consent = "self_declared"

    # Build sub-models
    processing = [
        DataProcessing(
            category=cat,
            purposes=[],
            includes_children=processes_children and cat == "children_data",
        )
        for cat in categories_found
    ]
    storage = [
        StorageLocation(category=cat, country=countries_list[0], system=None)
        for cat in categories_found
    ]
    retention = [
        RetentionPeriod(category=cat, days=retention_days.get(cat, 365), reason=None)
        for cat in categories_found
    ]
    children_policy = (
        ChildrenPolicy(
            processes_children_data=True,
            youngest_subject_age=youngest_age,
            age_assurance=age_assurance,
            parental_consent=parental_consent,
        )
        if processes_children
        else ChildrenPolicy()
    )

    profile_id = _re.sub(r"[^A-Za-z0-9_\-]", "_", org_name)[:50]
    if len(profile_id) < 3:
        profile_id = "workflow_" + str(int(_time.time()))

    try:
        return Profile(
            profile_id=profile_id,
            created_at=datetime.now(timezone.utc),
            organisation=Organisation(
                name=org_name,
                sector=sector,
                employee_band=employee_band,
                establishment_countries=countries_list,
            ),
            user_countries=countries_list,
            processing=processing,
            storage=storage,
            retention=retention,
            transfers=transfers,
            children=children_policy,
        )
    except Exception:
        return None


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

            elif suffix == ".json":
                text = content_bytes.decode("utf-8")
                if not text.strip():
                    raise HTTPException(status_code=400, detail="file is empty")
                try:
                    profile = _parse_workflow_json(text)
                except Exception as exc:
                    raise HTTPException(
                        status_code=422,
                        detail=f"invalid workflow JSON: {exc}",
                    )
                report = analyse(profile, predicates())
                return {
                    "status": "ok",
                    "type": "workflow",
                    "profile_id": profile.profile_id,
                    "report": report.model_dump(mode="json"),
                }

            elif suffix in (".txt", ".md", ".text"):
                text = content_bytes.decode("utf-8")
                if not text.strip():
                    raise HTTPException(status_code=400, detail="file is empty")

                # Try to interpret as a company workflow description first.
                profile = _parse_workflow_text(text)
                if profile is not None:
                    report = analyse(profile, predicates())
                    return {
                        "status": "ok",
                        "type": "workflow",
                        "profile_id": profile.profile_id,
                        "report": report.model_dump(mode="json"),
                        "extracted": {
                            "organisation": profile.organisation.name,
                            "sector": profile.organisation.sector,
                            "employee_band": profile.organisation.employee_band,
                            "countries": profile.user_countries,
                            "categories": [
                                p.category.value for p in profile.processing
                            ],
                            "transfers": len(profile.transfers),
                            "children": profile.children.processes_children_data,
                        },
                    }

                # Fall back to statute chunking.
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
