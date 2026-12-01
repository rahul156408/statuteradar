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

## Status - honest, as of 2026-12-01

| Phase | Scope | State |
| --- | --- | --- |
| 0 | Scaffold, schemas, CI | **done** |
| 1 | Ingestion + chunking (2,163 chunks, 3 jurisdictions) | **done** |
| 2 | Retrieval (dense + BM25 + RRF + rerank) | **done** - ablation in `docs/PLAN.md` (N = 25) |
| 3 | Predicate extraction (Ollama, cached, grounding-checked) | **partial** - 1,957 predicates; full re-run stopped, see Phase 6 log |
| 4 | Golden dataset (17 cases) | **done** - single annotator, so no kappa |
| 5 | Applicability filter + constraint engine (2 rules) | **done** |
| 6 | Scoring harness + measured numbers | **done** - `docs/results/eval.md` |
| 7 | FastAPI + one screen | **done** - `scripts/run_api.py`, `src/statuteradar/api/` |
| 8 | Evaluation vs B1 (LLM-only) / B2 (retrieval-only) | **both measured** - `docs/results/baseline.md`, `docs/results/retrieval.md` |
| 9 | Demo, report, slides | **done** - `docs/DEMO_SCRIPT.md`, `docs/SLIDES.md` |
| 10 | Accuracy pass: children's consent scored, one verdict per axis | **done** - recall 100.0%, F1 68.1%, 0 duplicates, 0 blocked expectations |

No accuracy, retrieval or calibration number is claimed anywhere in this
repository unless it is printed by a committed script into `docs/results/`.
Anything not yet measured is marked *planned*.

## Measured, with N and the rule that produced it

| What | N | Number | Script | Caveat |
| --- | --- | --- | --- | --- |
| Engine vs golden set, precision (all) | 16 labelled findings | 51.6% | `scripts/run_eval.py` | counts findings on axes no case labels |
| Engine vs golden set, precision (labelled axes) | 16 | 100.0% | same | excludes those 15 findings |
| Engine recall | 16 | 100.0% | same | 0 misses; 3 children's-consent rows are hand-reviewed |
| Engine F1 / exact cases | 16 / 17 | 68.1% / 4/17 | same | F1 uses the strict precision |
| LLM-only baseline (B1, `qwen2.5:3b`) | 16 | P 14.8% / R 25.0% / F1 18.6% | `scripts/run_baseline.py` | same pairs, same scorer; 9 of its 23 false positives contradict a label |
| Retrieval-only baseline (B2, `nomic-embed-text`) | 16 | P 37.0% / R 62.5% / F1 46.5% | `scripts/run_b2.py` | same pairs, same scorer; text-only, never reads the retention |
| Retrieval ablation (hybrid + rerank) | 25 queries | see `docs/PLAN.md` Phase 2 | `scripts/eval_retrieval.py` | synthetic query set |
| Calibration / ECE | - | **n/a** | - | no calibrated confidence exists |

Read `docs/results/eval.md`, `docs/results/baseline.md` and
`docs/results/retrieval.md` for the per-case breakdown. The one-line claim the
numbers support: *on this golden set, with extraction held fixed, the symbolic
layer reaches F1 68.1%, against 18.6% for the same model asked directly and 46.5%
for embedding similarity alone, with 100.0% recall against 25.0% and 62.5%.*

The B2 result is the sharper of the two, because it is a proof rather than a
score. A baseline that sees only the two provision texts gives the *same* verdict
to every organisation for a given law pair, so it must be wrong for either the
180-day or the 365-day profile - the golden set expects opposite labels for
exactly that pair. No threshold repairs that: the best threshold chosen on the
data itself still reaches only 51.2% F1, and the similarity score ranks
conflicting and compatible pairs no better than chance (AUC 0.43).

Worth stating plainly, because it is not flattering to the 3B model: **B2 beats
B1** - 46.5% F1 against 18.6%. Asked to judge the same pairs, the model is worse
than a cosine cutoff. That is the honest reason the engine's own layer matters:
not that models are useless, but that this task is arithmetic, and neither a
similarity score nor a small model does arithmetic reliably.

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

Expected: `168 passed` and a clean formatting check.

Re-running the B2 baseline also needs the embedding model (274 MB, once):

```bash
ollama pull nomic-embed-text
```

Its cosine values are cached in `var/llm_cache/embeddings.json`, so a second run is
offline and gives byte-identical numbers.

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
│  └─ eval/                 # golden-set scorer, B1 and B2 baselines
├─ data/
│  ├─ raw/                  # downloaded statutes - git-ignored, never committed
│  ├─ processed/            # chunks.jsonl, predicates.jsonl - committed
│  ├─ curated/              # the handful of hand-reviewed predicates, with justification
│  ├─ golden/               # 17 labelled cases (dev/test)
│  └─ fixtures/             # schema-shaped examples for tests and mock mode
├─ docs/
│  ├─ SCOPE.md              # MUST / SHOULD / COULD / WON'T
│  ├─ PLAN.md               # 4-week plan + 48-hour triage
│  ├─ DEMO_SCRIPT.md        # 6-minute live demo, every number sourced
│  ├─ SLIDES.md             # 10-slide outline + written-report structure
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
