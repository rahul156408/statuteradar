# StatuteRadar-r

**Cross-jurisdictional regulatory conflict detection for data flows - a
neuro-symbolic prototype.**

Given a structured description of an organisation's data flows, StatuteRadar
finds obligations in the **GDPR** (EU), the **DPDP Act 2023 + DPDP Rules 2025**
(India) and the **CCPA/CPRA statute** (California) that cannot be satisfied at
the same time, and explains why with citations.

> **Decision support only - not legal advice.** Every finding requires review by
> a qualified lawyer. The tool reads statutes, not contracts, and does not model
> sectoral regulators.

## What it does, in one line

Retrieval plus a small local LLM turn statutory text into structured predicates;
a deterministic rule engine decides whether two obligations conflict. **The LLM
never decides a conflict.**

| Label | Meaning |
| --- | --- |
| `CONFLICT` | No single action satisfies both laws. |
| `COMPATIBLE` | The laws differ, but following the stricter rule satisfies both. |
| `INDEPENDENT` | The laws do not touch the same situation. |

## Status - honest, as of 2026-11-27

| Phase | Scope | State |
| --- | --- | --- |
| 0 | Scaffold, schemas, CI | **done** |
| 1 | Ingestion + chunking | planned |
| 2 | Retrieval (dense + BM25 + RRF + rerank) | planned |
| 3 | Predicate extraction (Ollama, cached) | planned |
| 4 | Golden dataset + kappa | planned |
| 5 | Applicability filter + constraint engine | planned |
| 6 | Confidence + calibration | planned |
| 7 | FastAPI + dashboard | planned |
| 8 | Evaluation vs B1/B2 baselines | planned |
| 9 | Demo, report, slides | planned |

No accuracy, retrieval or calibration number is claimed anywhere in this
repository unless it is printed by a committed script into `docs/results/`.
Anything not yet measured is marked *planned*.

## Quickstart (Windows, Git Bash)

```bash
cd statuteradar-r

# Python 3.12 ONLY. `python` on PATH may be 3.14, which breaks chromadb/torch.
py -3.12 -m venv .venv
source .venv/Scripts/activate
python --version          # must print 3.12.x

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt

python scripts/fix_fixture_hashes.py
python -m black --check .
python -m pytest
```

Expected: `19 passed` (schema contract tests) and a clean formatting check.

## Repository layout

```
statuteradar-r/
├─ src/statuteradar/        # importable package (folder name has a hyphen, module does not)
│  ├─ schemas.py            # FROZEN contracts: Chunk, Predicate, Profile, GoldenCase, Report
│  ├─ config.py             # every path and env switch in one place
│  └─ io_jsonl.py           # atomic JSONL/JSON IO
├─ data/
│  ├─ raw/                  # downloaded statutes - git-ignored, never committed
│  ├─ processed/            # chunks.jsonl, predicates.jsonl - committed
│  └─ fixtures/             # schema-shaped examples for tests and mock mode
├─ docs/
│  ├─ SCOPE.md              # MUST / SHOULD / COULD / WON'T
│  ├─ PLAN.md               # 4-week plan + 48-hour triage
│  └─ results/              # every measured number lands here, with its script
├─ scripts/
├─ tests/
└─ .github/workflows/ci.yml
```

## Why the folder and the package differ

A Python package name cannot contain a hyphen: `import statuteradar-r` is a
syntax error. The project is `statuteradar-r`; the import is
`from statuteradar.schemas import Report` - the same split as
`python-dateutil` and `dateutil`.

## Out of scope (stated, not implied)

- Firewall, enterprise deployment, runtime enforcement.
- CPPA regulations; sectoral regulators (RBI, IRDAI, NABH).
- Breach notification.
- Any document upload, free-text policy, or personal data. The input is a
  structured form, and `Profile` actively rejects email addresses and long digit
  runs.

## Data sources

See [SOURCES.md](SOURCES.md). Raw statute files are never committed; only URL,
retrieval date and SHA-256 are recorded.
