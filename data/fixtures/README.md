# Fixtures

Schema-shaped example data, used by the test suite and by the frontend's
mock-data mode.

**These are not the corpus.** The law text in `chunk_*.json` is a short, verified
quotation kept only so the schema can be tested before Phase 1 exists. Phase 1
replaces it with ingested, offset-verified chunks in `data/processed/chunks.jsonl`
and the fixtures stay frozen as contract examples.

`sha256` in a chunk fixture is the SHA-256 of that chunk's own `text`, and the
schema refuses to load a mismatch. After editing any quoted text run:

```bash
.venv/Scripts/python scripts/fix_fixture_hashes.py
```

`report_*.json` carries `profile_sha256`, a fingerprint of
`profile_indian_healthtech.json`. Same script fixes it. Never hand-write either
hash - if it were hand-written it would not prove anything.
