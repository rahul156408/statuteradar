"""Recompute content hashes inside the JSON fixtures.

Run after editing any fixture's law text, and once after cloning:

    .venv/Scripts/python scripts/fix_fixture_hashes.py

Why a script: a chunk stores the SHA-256 of its own text, and the schema refuses
to load if the two disagree. That is the cheapest possible guard against someone
silently editing quoted law.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.config import FIXTURES_DIR  # noqa: E402
from statuteradar.io_jsonl import read_json, write_json  # noqa: E402
from statuteradar.schemas import Profile, profile_fingerprint, sha256_text  # noqa: E402


def main() -> int:
    changed = 0

    for path in sorted(FIXTURES_DIR.glob("chunk_*.json")):
        payload = read_json(path)
        digest = sha256_text(payload["text"])
        if payload.get("sha256") != digest:
            payload["sha256"] = digest
            write_json(path, payload)
            changed += 1
            print(f"hashed {path.name} -> {digest[:12]}...")

    profile_path = FIXTURES_DIR / "profile_indian_healthtech.json"
    report_paths = sorted(FIXTURES_DIR.glob("report_*.json"))
    if profile_path.exists():
        profile = Profile.model_validate(read_json(profile_path))
        fingerprint = profile_fingerprint(profile)
        for path in report_paths:
            payload = read_json(path)
            if payload.get("profile_sha256") != fingerprint:
                payload["profile_sha256"] = fingerprint
                write_json(path, payload)
                changed += 1
                print(f"fingerprinted {path.name} -> {fingerprint[:12]}...")

    print(f"done: {changed} file(s) updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
