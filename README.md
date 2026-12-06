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

## Status - honest, as of 2026-12-04

| Phase | Scope | State |
| --- | --- | --- |
| 0 | Scaffold, schemas, CI | **done** |
| 1 | Ingestion + chunking (2,163 chunks, 3 jurisdictions) | **done** |
| 2 | Retrieval (dense + BM25 + RRF; cross-encoder rerank **planned**) | **partial** - three modes ablated in `docs/PLAN.md` Phase 2 (N = 25); no reranker was run |
| 3 | Predicate extraction (Ollama, cached, grounding-checked) | **partial** - 2,040 predicates cover 2,040/2,163 chunks (94.3%); mixed prompt versions, 123 chunks still have no predicate, 276 v1.1 failure records remain; field-level F1 measured on a 40-predicate sample (`docs/results/field_f1.md`) |
| 4 | Golden dataset (17 cases) | **done** - single annotator, so no kappa; blind kit + kappa script ready (`docs/ANNOTATION_KIT.md`) |
| 5 | Applicability filter + constraint engine (2 rules) | **done** |
| 6 | Scoring harness + measured numbers | **done** - `docs/results/eval.md` |
| 7 | FastAPI + one screen | **done** - `scripts/run_api.py`, `src/statuteradar/api/` |
| 8 | Evaluation vs B1 (LLM-only) / B2 (retrieval-only) | **both measured** - `docs/results/baseline.md`, `docs/results/retrieval.md` |
| 9 | Demo script, slides and report skeleton | **done as documents** - `docs/DEMO_SCRIPT.md`, `docs/SLIDES.md`; compiled LaTeX skeleton at `docs/report/main.pdf`; no recorded video |
| 10 | Accuracy pass: children's consent scored, one verdict per axis | **done** - recall 100.0%, 0 duplicates, 0 blocked expectations |
| 11 | Annotation pass: DPDP Act s. 12(1) axis adjudicated, UI rebuilt | **done** - 31 labelled findings, 17/17 exact, P/R/F1 100.0% |

No accuracy, retrieval or calibration number is claimed anywhere in this
repository unless it is printed by a committed script into `docs/results/`.
Anything not yet measured is marked *planned*.

## Measured, with N and the rule that produced it

| What | N | Number | Script | Caveat |
| --- | --- | --- | --- | --- |
| Engine vs golden set, precision | 31 labelled findings | 100.0% | `scripts/run_eval.py` | every axis the engine reports on is labelled as of 2026-12-01 |
| Engine recall | 31 | 100.0% | same | 0 misses; 3 children's-consent rows and 7 curated rows are hand-reviewed |
| Engine F1 / exact cases | 31 / 17 | 100.0% / 17/17 | same | 15 expectations were added by adjudication; the engine was unchanged |
| Predicate corpus used for the 2026-12-04 refresh | 2,040 rows | 94.3% chunk coverage | `scripts/run_eval.py` | 1,881 v1.1 + 131 v1.0 + 7 curated; 123/2,163 chunks unrepresented |
| LLM-only baseline (B1, `qwen2.5:3b`) | 31 | P 25.9% / R 22.6% / F1 24.1% | `scripts/run_baseline.py` | same pairs, same scorer; 4/17 exact |
| Retrieval-only baseline (B2, `nomic-embed-text`) | 31 | P 81.5% / R 71.0% / F1 75.9% | `scripts/run_b2.py` | same pairs, same scorer; text-only, never reads the retention |
| B2 error floor, any text-only labeler | 31 | 3 unavoidable errors | `docs/results/retrieval.md` | one verdict per law pair cannot fit opposite labels |
| Retrieval ablation (dense / BM25 / hybrid; **no rerank**) | 25 queries | see `docs/PLAN.md` Phase 2 | `scripts/eval_retrieval.py` | synthetic query set |
| Extraction field-level F1 | 40 (sample) | modality 42.6% / action 43.7% / data_category 100.0% / has_numeric 48.7% (macro-F1) | `scripts/field_f1.py` | sample of 40 predicates (every 50th row), one annotator; see `docs/results/field_f1.md`; constant `process_personal_data` baseline 4.1% macro-F1 on action |
| Inter-annotator agreement (Cohen's kappa) | - | **not measured** | `scripts/cohen_kappa.py` | needs a second human; `--demo` output is synthetic and says so |
| Calibration / ECE | - | **n/a** | - | no calibrated confidence exists |

The 2026-12-04 v1.1 continuation merged 62 additional predicates into the prior
1,957-row corpus. It did not complete extraction: 123 of 2,163 chunks still have
no predicate, and 276 unique chunk IDs remain in the v1.1 failure report. The
current 2,040-row corpus is mixed-version (1,881 v1.1, 131 v1.0, 7 curated).
The second annotator and full extraction coverage remain open; a 40-predicate
field-level gold set now exists (`data/golden/fields.jsonl`) and its F1 is
reported in `docs/results/field_f1.md`. `docs/RUNBOOK.md` records the remaining
status and safe next steps.

The engine and both baselines were re-run on 2026-12-04 against the 2,040-row
corpus. Their headline metrics did not change; the result files now identify the
new corpus size. Read `docs/results/eval.md`, `docs/results/baseline.md` and
`docs/results/retrieval.md` for the per-case breakdown. The one-line claim the
numbers support: *on this golden set, with extraction held fixed, the symbolic
layer reaches F1 100.0% on 31 labelled findings, against 24.1% for the same model
asked directly and 75.9% for embedding similarity alone, with 100.0% recall
against 22.6% and 71.0%.*

Read that the right way. 17 cases is a small set, and 100% means the engine agrees
with 31 written expectations - 15 of them adjudicated on 2026-12-01, with the
engine unchanged before and after. It is not a claim that the tool is right about
the law. The pre-adjudication measurement is kept at
`docs/results/eval_pre_adjudication_2026-12-01.md` (F1 68.1%, 4/17 exact) so the
difference between labelling work and reasoning work is visible rather than
implied.

B2's F1 rose on the completed labels for a reason worth stating: most pairs in the
set are COMPATIBLE, and a cosine cutoff that calls most things compatible is right
for that reason alone. Its **structural** result is unchanged, and it is the
sharper argument. A baseline that sees only the two provision texts gives the
*same* verdict to every organisation for a given law pair, so it must be wrong for
either the 180-day or the 365-day profile - the golden set expects opposite labels
for exactly that pair. No threshold repairs that: the best threshold chosen on the
evaluation data itself still leaves 14 errors (error floor 3, F1 75.9%), and the
similarity ranking points the *wrong way* - the pairs labelled compatible are the
ones that read most alike (AUC 0.24). It is right by base rate, not by law.

Worth stating plainly, because it is not flattering to the 3B model: **B2 beats
B1** - 75.9% F1 against 24.1%. Asked to judge the same pairs, the model is worse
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

Expected: `201 passed` and a clean formatting check.

Re-running the B2 baseline also needs the embedding model (274 MB, once):

```bash
ollama pull nomic-embed-text
```

Its cosine values are cached in `var/llm_cache/embeddings.json`, so a second run is
offline and gives byte-identical numbers.

## Run the surface

The surface needs only the web layer. `requirements-dev.txt` is enough for the
tests but not for this: it does not install `uvicorn`. The heavy ingest and
retrieval stack (`requirements.txt`: chromadb, ollama) is only needed to
re-extract predicates or re-run the baselines - the demo reads
`data/processed/predicates.jsonl` from disk and calls no model at request time.

```bash
cd statuteradar-r
# Use the Python 3.12 venv from the Quickstart above (python on PATH may be 3.14,
# which breaks lxml/chromadb). If you skipped the Quickstart, create it first:
#   py -3.12 -m venv .venv && source .venv/Scripts/activate
python -m pip install fastapi "uvicorn[standard]" python-multipart
PYTHONPATH=src .venv/Scripts/python scripts/run_api.py --port 8000
# open http://127.0.0.1:8000
```

On macOS or Linux the interpreter is `.venv/bin/python` instead of
`.venv/Scripts/python`. If the page loads but the form hangs, check
`/api/health`: it should report `2040` predicates - if it reports 0, the corpus
file is missing.

One screen: the structured profile on the left, the report on the right. Four
preset scenarios load with one click (180-day conflict, 365-day compatible,
children's consent, EU-only) so the arithmetic can be flipped live. Each finding
shows both provisions with their verbatim statute text and the arithmetic step that
produced the verdict, and the report can be downloaded as JSON or printed.
No model is called at request time - predicates are read from disk, so the same
profile always returns the same report. A captured screen is at
`docs/results/ui_2026-12-01.png` (screenshots are evidence of a past run, not of a
working server).

## Repository layout

```
statuteradar-r/
├─ src/statuteradar/        # importable package (folder name has a hyphen, module does not)
│  ├─ schemas.py            # FROZEN contracts: Chunk, Predicate, Profile, GoldenCase, Report
│  ├─ config.py             # every path and env switch in one place
│  ├─ io_jsonl.py           # atomic JSONL/JSON IO
│  ├─ ingest/               # statute -> section -> chunk
│  ├─ retrieval/            # dense + BM25 + RRF (rerank planned)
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
│  ├─ PLAN.md               # 4-week plan + 48-hour triage + phase logs
│  ├─ DIARY.md              # dated index of what was tried, and what broke
│  ├─ DEMO_SCRIPT.md        # 6-minute live demo, every number sourced
│  ├─ SLIDES.md             # 10-slide outline + written-report structure
│  ├─ ANNOTATION_KIT.md     # blind labelling kit and the kappa procedure
│  ├─ RUNBOOK.md            # the long run and the human-only steps, with commands
│  ├─ report/               # LaTeX report skeleton + compiled PDF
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
retrieval date and SHA-256 are recorded. BibTeX entries for the four instruments
and the local models are in [references.bib](references.bib).
