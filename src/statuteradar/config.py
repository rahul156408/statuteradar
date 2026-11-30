"""Single source of truth for paths and environment switches.

Analogy: this module is the building's address book. Every other module asks
here for "where is the chunk store?" instead of hard-coding a path, so moving
the project folder (or a CI checkout) never breaks anything.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")


def _path(env_name: str, default: Path) -> Path:
    raw = os.getenv(env_name)
    if not raw:
        return default
    candidate = Path(raw)
    return candidate if candidate.is_absolute() else REPO_ROOT / candidate


DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"  # downloaded statutes - git-ignored
PROCESSED_DIR = DATA_DIR / "processed"  # chunks.jsonl, predicates.jsonl - committed
FIXTURES_DIR = DATA_DIR / "fixtures"
DOCS_DIR = REPO_ROOT / "docs"
RESULTS_DIR = DOCS_DIR / "results"

VAR_DIR = REPO_ROOT / "var"  # git-ignored runtime state
CHROMA_DIR = _path("SR_CHROMA_DIR", VAR_DIR / "chroma")
CACHE_DIR = _path("SR_CACHE_DIR", VAR_DIR / "llm_cache")
SQLITE_PATH = _path("SR_SQLITE_PATH", VAR_DIR / "statuteradar.sqlite3")

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_MODEL_ALT = os.getenv("OLLAMA_MODEL_ALT", "llama3.2:3b")
OLLAMA_TIMEOUT_S = float(os.getenv("OLLAMA_TIMEOUT_S", "120"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

OFFLINE = os.getenv("SR_OFFLINE", "0") == "1"


def ensure_dirs() -> None:
    """Create the writable directories. Safe to call repeatedly."""
    for directory in (
        RAW_DIR,
        PROCESSED_DIR,
        RESULTS_DIR,
        VAR_DIR,
        CHROMA_DIR,
        CACHE_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
