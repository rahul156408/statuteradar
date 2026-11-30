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

## Status - honest, as of 2026-11-30

| Phase | Scope | State |
| --- | --- | --- |
| 0 | Scaffold, schemas, CI | **done** |
| 1 | Ingestion + chunking (2,163 chunks, 3 jurisdictions) | **done** |
| 2 | Retrieval (dense + BM25 + RRF + rerank) | **done** - ablation in `docs/PLAN.md` (N = 25) |
| 3 | Predicate extraction (Ollama, cached, grounding-checked) | **partial** - 1,957 predicates; full re-run stopped, see Phase 6 log |
| 4 | Golden dataset (17 cases) | **done** - single annotator, so no kappa |
| 5 | Applicability filter + constraint engine (2 rules) | **done** |
| 6 | Scoring harness + measured numbers | **done** - `docs/results/eval.md` |
| 7 | FastAPI + dashboard | planned |
| 8 | Evaluation vs B1 (LLM-only) / B2 (embedding-only) | **B1 measured** - `docs/results/baseline.md`; B2 planned |
| 9 | Demo, report, slides | planned |

No accuracy, retrieval or calibration number is claimed anywhere in this
repository unless it is printed by a committed script into `docs/results/`.
Anything not yet measured is marked *planned*.

## Measured, with N and the rule that produced it

| What | N | Number | Script | Caveat |
| --- | --- | --- | --- | --- |
| Engine vs golden set, precision (all) | 16 labelled findings | 42.4% | `scripts/run_eval.py` | counts findings on axes no case labels |
| Engine vs golden set, precision (labelled axes) | 16 | 100.0% | same | excludes those 17 findings |
| Engine recall | 16 | 87.5% | same | 2 misses, both children cases blocked by missing `min_age_years` |
| Engine F1 / exact cases | 16 / 17 | 57.1% / 3/17 | same | F1 uses the strict precision |
| LLM-only baseline (B1, `qwen2.5:3b`) | 16 | P 13.8% / R 25.0% / F1 17.8% | `scripts/run_baseline.py` | same scorer, same inputs |
| Retrieval ablation (hybrid + rerank) | 25 queries | see `docs/PLAN.md` Phase 2 | `scripts/eval_retrieval.py` | synthetic query set |
| Calibration / ECE | - | **n/a** | - | no calibrated confidence exists |

Read `docs/results/eval.md` and `docs/results/baseline.md` for the per-case
breakdown. The one-line claim the numbers support: *on this golden set, with
extraction held fixed, the symbolic layer reaches 3.2x the F1 of the same model
asked directly, and it never asserts a conflict on a profile where the statutes
require none.*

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

Expected: `159 passed` and a clean formatting check.

## Run the surface

```bash
cd statuteradar-r
PYTHONPATH=src .venv/Scripts/python scripts/run_api.py --port 8000
# open http://127.0.0.1:8000
```

One screen: the structured profile on the left, the report on the right. Each
finding shows both provisions with their verbatim statute text and the arithmetic
step that produced the verdict. No model is called at request time - predicates are
read from disk, so the same profile always returns the same report.

## Repository layout

```
statuteradar-r/
├─ src/statuteradar/        # importable package (folder name has a hyphen, module does not)
│  ├─ schemas.py            # FROZEN contracts: Chunk, Predicate, Profile, GoldenCase, Report
│  ├─ config.py             # every path and env switch in one place
│  ├─ io_jsonl.py           # atomic JSONL/JSON IO
│  ├─ ingest/               # statute -> section -> chunk
│  ├─ retrieval/            # dense + BM25 + RRF + rerank
│  ├─ extract/              # LLM predicates + grounding check
│  ├─ reason/               # applicability filter + constraint engine
│  └─ eval/                 # golden-set scorer + B1 baseline
├─ data/
│  ├─ raw/                  # downloaded statutes - git-ignored, never committed
│  ├─ processed/            # chunks.jsonl, predicates.jsonl - committed
│  ├─ curated/              # the handful of hand-reviewed predicates, with justification
│  ├─ golden/               # 17 labelled cases (dev/test)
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
