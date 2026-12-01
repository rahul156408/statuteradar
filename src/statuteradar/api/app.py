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
from datetime import date
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from statuteradar import __version__
from statuteradar.config import DATA_DIR, PROCESSED_DIR
from statuteradar.io_jsonl import read_models
from statuteradar.reason.engine import analyse
from statuteradar.schemas import Predicate, Profile, Report

STATIC_DIR = Path(__file__).with_name("static")
PREDICATES_PATH = PROCESSED_DIR / "predicates.jsonl"
GOLDEN_PATH = DATA_DIR / "golden" / "cases.jsonl"

DISCLAIMER = (
    "Decision support only - not legal advice. Every finding requires review by a "
    "qualified lawyer."
)


@lru_cache(maxsize=1)
def load_predicates(path: str = str(PREDICATES_PATH)) -> list[Predicate]:
    """Load once per process. 1,957 rows are small enough to keep resident."""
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


def create_app(predicates_path: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="StatuteRadar",
        description="Cross-jurisdictional data-protection conflict detection. Decision support, not legal advice.",
        version=__version__,
    )

    def predicates() -> list[Predicate]:
        return load_predicates(str(predicates_path or PREDICATES_PATH))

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
        }

    @app.get("/api/example")
    def example() -> dict:
        return example_profile()

    @app.post("/api/analyse")
    def run(profile: Profile) -> dict:
        report: Report = analyse(profile, predicates())
        return report.model_dump(mode="json")

    return app


app = create_app()
