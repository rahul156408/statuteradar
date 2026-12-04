# StatuteRadar-r - project plan

Author: solo second-year CSE student. Machine: Windows 11, i5 (4 cores), 8 GB RAM,
CPU only, no GPU. Python 3.12.0 in `.venv` (confirmed), Node 24, Ollama 0.40.15
installed but not yet running. Cost ceiling: zero.

Today: **2026-11-27**. Review: **2026-11-29** (2 days).

---

## 0. Feasibility verdict, stated before any optimism

The brief describes a 9-phase neuro-symbolic system plus a five-screen React
application. That is 3-4 weeks of one person's full-time work. It is not 48 hours.

Two plans follow:

- **Section 1** - the 4-week calendar, kept because your report's plan chapter
  should show a realistic schedule, and because week 5+ work is your "future work".
- **Section 2** - the 48-hour triage, which is the plan you actually execute.

The difference between them is scope, never honesty. Nothing unmeasured gets a
number in either.

---

## 1. Four-week calendar (reference schedule)

Assumes ~5 focused hours/day, 6 days/week, solo. Team split in Appendix A.

### Week 1 - ground truth exists

| Day | Task | Exit criterion |
| --- | --- | --- |
| 1 | Phase 0 scaffold, schemas frozen, CI green | `pytest` passes, schemas committed |
| 2 | Download + hash all four instruments; `SOURCES.md` filled | hashes recorded, no blanks |
| 3 | GDPR + CCPA HTML parsers, hierarchy + offsets | 99 articles, 173 recitals, ss. 1798.100-1798.199.100 in order |
| 4 | DPDP Act PDF (margin column) + Rules PDF (bilingual) | 44 sections, 23 rules, 7 schedules |
| 5 | Chunking rules: sequence labels, long-paragraph splitting, definitions | corpus structure tests pass |
| 6 | Manual spot-check protocol, 20 sampled chunks vs source | spot-check sheet committed |

### Week 2 - retrieval, then extraction

| Day | Task | Exit criterion |
| --- | --- | --- |
| 7 | Build Chroma index; measure real token lengths vs the 256 limit | histogram in `docs/results/` |
| 8 | BM25 + RRF (k=60) + cross-encoder rerank | four configurations runnable from one script |
| 9 | Write 30-50 eval queries **before** tuning, with gold provisions | queries frozen in `data/eval/` |
| 10 | Ablation: dense / BM25 / hybrid / hybrid+rerank / with vs without header | `retrieval_ablation.md` |
| 11 | Extraction prompt + narrow schema + 2 few-shot + grounding check | 20 provisions extracted, all grounded |
| 12 | Disk cache, retry, failure log; compare qwen2.5:3b vs llama3.2:3b | field-level F1 on dev |

### Week 3 - the part that is actually the contribution

| Day | Task | Exit criterion |
| --- | --- | --- |
| 13-14 | Golden dataset: 30-40 cases, ~40% non-conflicts, labelling guide | two annotators complete dev split |
| 15 | Cohen's kappa, adjudication, dev/test split | kappa reported with N |
| 16 | Applicability filter (applies / no / uncertain) with reasons | unit tests on 12 hand-written profiles |
| 17-18 | Constraint engine: group by (category, action, variable), intersect, exceptions, proof trace | 100% on hand-written predicate tests |
| 19 | Confidence = f(extraction, retrieval, applicability); ECE, few bins | `calibration.md` with N |

### Week 4 - surface, evaluate, write

| Day | Task | Exit criterion |
| --- | --- | --- |
| 20-21 | FastAPI (4 routes) + Pydantic response models | `httpx` API test passes |
| 22-24 | Frontend: landing, wizard, results, evidence, banner | mock mode works with no backend |
| 25 | Baselines B1 (LLM-only) and B2 (embedding-only); error attribution | `baselines.md` |
| 26 | Threats to validity, limitations, IEEE references | `references.bib` checked |
| 27 | Demo script + pre-recorded backup + slides + LaTeX skeleton | video plays offline |
| 28 | Buffer: fix whatever broke; freeze `main` | tag `v0.9` |

---

## 2. Forty-eight hour triage (operative plan)

**Target: a defensible v0.9** - pipeline works end to end on a reduced corpus, the
engine is correct and tested, the UI is convincing on real report JSON, and every
number in the report is either measured or marked *planned*.

Non-negotiable core (the four items that earn marks): deterministic engine with
proof traces, one genuine CONFLICT, the "not legal advice" + limitations contract,
and the structured-form-only privacy guard. Those already exist as schemas.

### Day 1 (Nov 27) - data and reasoning

| Slot | Work | Done when |
| --- | --- | --- |
| 0:00-0:30 | Freeze scope (`docs/SCOPE.md`), tag the plan | committed |
| 0:30-2:30 | Phase 1: download 4 files, record hashes, parse GDPR + CCPA | counts match, offsets valid |
| 2:30-4:00 | Phase 1: DPDP Act margin column + Rules Devanagari filter | 44 sections, 23 rules |
| 4:00-5:00 | Chunking + corpus structure tests | tests pass |
| 5:00-6:30 | Phase 2: Chroma index + BM25 + RRF + rerank | one command returns ranked chunks |
| 6:30-7:30 | 25 eval queries written before tuning; Run A (dense only) | `retrieval_ablation.md` started |
| 7:30-9:30 | Phase 3: extraction on the ~20 provisions in scope, cached to disk | `predicates.jsonl`, all grounded |
| 9:30-10:00 | Commit, sleep | - |

### Day 2 (Nov 28) - engine, surface, evidence

| Slot | Work | Done when |
| --- | --- | --- |
| 0:00-2:30 | Phase 5: applicability filter + constraint engine + proof trace | 100% on hand-written predicate tests |
| 2:30-3:30 | Phase 7: FastAPI `/analyze`, `/health`, `/provisions/{id}`, `/laws` | `httpx` test passes |
| 3:30-4:00 | Phase 6: confidence as min/product, band thresholds (already in schema) | one function, tested |
| 4:00-5:00 | Phase 8 (reduced): 12-15 cases, conflict F1 vs B1 LLM-only | `docs/results/baselines.md` with N |
| 5:00-8:30 | Frontend: Vite + Tailwind + shadcn, wizard + results, mock mode | results screen renders the real report JSON |
| 8:30-9:30 | Landing + banner + empty/error/skeleton states | all five screens navigable |
| 9:30-10:30 | Demo script + pre-recorded backup video + slides skeleton | video plays with wifi off |
| 10:30-11:00 | Freeze, tag `v0.9`, write "what is planned" list | committed |

### What will be *planned*, not done, at review - say this out loud

| Item | Honest status |
| --- | --- |
| Cohen's kappa | **not computed** - no second human yet; the blind kit and the script are committed (`docs/ANNOTATION_KIT.md`), and the schema still refuses a value with fewer than 2 annotators |
| ECE / calibration | **planned** - needs more findings than 48h produces |
| B1 LLM-only baseline | **measured** - N = 17 cases / 31 labelled findings; current rates in `docs/results/baseline.md` (numbers from this 48-hour plan are superseded, see the Phase 11 log) |
| B2 retrieval-only baseline | **measured** - same N; current rates, error floor and the fitted-cutoff ceiling are in `docs/results/retrieval.md` |
| Full-corpus extraction (all 99 articles + 44 sections + 23 rules) | **partial** - only in-scope provisions extracted; pipeline is general |
| Retrieval ablation | **partial** - dense / BM25 / hybrid only; no cross-encoder reranker was run |
| Calibrated confidence | **uncalibrated** - thresholds are provisional constants in `schemas.py` |

The single most damaging thing you can do at review is quote an accuracy figure you
did not compute. Report `N` and the split, always.

---

## 3. Scope contract

Frozen in [`docs/SCOPE.md`](SCOPE.md) - MUST / SHOULD / COULD / WON'T, the cut
order, and the honest correction on cross-border transfer (it resolves to
COMPATIBLE on the statute text, so the CONFLICT showcase is erasure vs retention).

---

## 4. Risk register

| # | Risk | L | I | Mitigation | Cut first |
| --- | --- | --- | --- | --- | --- |
| R1 | 48h < spec; nothing finishes | High | High | Triage above; MUST list is 10 items and 4 already done | frontend Evidence page |
| R2 | Cross-border is not a real CONFLICT (see SCOPE.md) | High | Medium | Report it as COMPATIBLE with reasoning; keep erasure-vs-retention as the CONFLICT | category renamed, not faked |
| R3 | DPDP Rules mostly commence 2027-05-13 | Certain | High | `UNCERTAIN` applicability + "forward-looking" wording + commencement note in every affected trace | never cut - this is integrity |
| R4 | 8 GB RAM: torch + chromadb + 3B model thrash | Medium | High | 200-token chunks, batch size 1, `qwen2.5:3b` not 7B, cache every LLM reply, never run Ollama and Chroma builds simultaneously | B2 baseline |
| R5 | PDF parsing produces interleaved margin text | Medium | High | The two specific traps (x<114pt, Devanagari) + junk-text test + 20-chunk spot check | nothing - bad text poisons everything |
| R6 | 3B model extraction F1 is low | High | Medium | Grounding check + one retry + human-reviewed predicates for the in-scope set | "LLM extracts everything" claim |
| R7 | Frontend eats Day 2 | High | Medium | Mock mode first, wire API last; if 20:00 arrives with no wizard, ship results-only | Evidence page, then charts |
| R8 | Overclaiming in the report | Medium | High | Every table carries N; unmeasured = *planned*; "to the best of our literature review" | nothing |
| R9 | Windows path/venv confusion (3.14 on PATH) | Medium | Medium | Always `py -3.12`; README states it; CI pins 3.12 | nothing |

---

## 5. Cost

| Item | Choice | Cost |
| --- | --- | --- |
| LLM inference | Ollama, qwen2.5:3b local | 0 |
| Embeddings + reranker | sentence-transformers, all-MiniLM-L6-v2, ms-marco-MiniLM-L-6-v2 | 0 |
| Vector store | ChromaDB, local folder | 0 |
| Backend | FastAPI + Uvicorn, localhost | 0 |
| Database | JSONL in git; SQLite optional | 0 |
| Frontend hosting | Vercel/Netlify free tier, mock data | 0 |
| CI | GitHub Actions free minutes (public repo) | 0 |
| Statute documents | Official portals | 0 |
| **Total** | | **0** |

Costs appear only if you scale: paid embedding APIs, a GPU host, or a database with
a free-tier row limit. None are on the path.

## 6. Git workflow

Trunk-based with short-lived feature branches; `main` protected.

```bash
cd statuteradar-r
git init -b main
git add .
git commit -m "chore: Phase 0 scaffold, frozen schemas, CI"
gh repo create statuteradar-r --public --source=. --push   # or add remote manually

git switch -c feat/ingestion-gdpr
# ... work, commit small ...
git push -u origin feat/ingestion-gdpr
gh pr create --fill
```

Rules that matter for a graded project:

1. `main` is protected: no direct pushes, one approval, CI must pass.
2. Branch names: `feat/`, `fix/`, `docs/`, `exp/` (experiments), `eval/`.
3. Commits: imperative subject, one logical change. Never commit `data/raw/`,
   `.env`, `var/`, or a model cache.
4. Every measured result is a committed artefact in `docs/results/` with the script
   that produced it. A number without a script is a rumour.
5. Tag: `v0.9` at freeze, `v1.0` after the review fixes.
6. `data/processed/*.jsonl` **is** committed - the corpus is the experiment.

---

## 7. Frozen interface schemas

Implemented in [`src/statuteradar/schemas.py`](../src/statuteradar/schemas.py);
examples in [`data/fixtures/`](../data/fixtures/). `SCHEMA_VERSION = "1.0.0"`.

| Model | Phase | Key fields |
| --- | --- | --- |
| `Chunk` | 1 | `chunk_id`, `law`, `hierarchy`, `citation`, `sequence_label`, `parent_chunk_id`, `text`, `char_start/end`, `sha256`, `token_estimate`, `topics`; derived `header` |
| `Predicate` | 3 | `modality`, `actor`, `action`, `data_category`, `condition_text`, `trigger`, `exceptions`, `numeric`, `evidence`, `extraction`, `confidence` |
| `Profile` | input | `organisation`, `user_countries`, `processing`, `storage`, `retention`, `transfers`, `children` - PII-rejecting |
| `GoldenCase` | 4 | `split`, `profile`, `expected[]`, `annotators`, `cohen_kappa`, `adjudicated` |
| `Report` | 5/7 | `applicability`, `findings[]`, `provenance`, `limitations`, `disclaimer`; derived `summary` |

Three invariants are enforced by validators, not by convention:

- a chunk whose `text` no longer matches its `sha256` cannot be loaded;
- a `CONFLICT` needs two provisions from two different laws and a proof ending in
  `verdict`;
- `summary` and `confidence_band` are computed, so the API cannot disagree with the
  findings.

## 8. Process model

**Incremental delivery with Agile practices.**

- *Increments*: each phase ends in something runnable and committed. No phase is
  "80% done but untestable".
- *Sprints*: weekly in the 4-week plan; two 10-hour sprints in the 48-hour plan.
- *Backlog*: the MUST/SHOULD/COULD table in `SCOPE.md` is the backlog, ordered.
- *Definition of done*: code + test + a command that reproduces the claim + a line
  in `docs/results/` if it is a measurement.
- *Cadence artefacts*: `docs/DIARY.md` (one entry per working day: what I tried,
  what broke, what I learned), a 5-minute retrospective at each sprint end, and a
  demo of the running system - never a screenshot of code.
- *Change control*: scope changes go through `SCOPE.md` with a date. During the 48
  hours, a change request is answered "after v0.9".

Why incremental here: the riskiest parts (PDF parsing, 3B extraction quality,
8 GB memory) are unknowable until touched. Weekly increments keep the unknown
surface small enough to absorb a bad surprise.

---

## Appendix A - four-person split (if the team option ever returns)

| Person | Owns | Handoff artefact |
| --- | --- | --- |
| A | Phase 1 + 3: ingestion, chunking, extraction | `chunks.jsonl`, `predicates.jsonl` |
| B | Phase 5 + 6: applicability, engine, confidence | `engine.py`, proof traces |
| C | Phase 7 + frontend: API, dashboard | running app, API contract |
| D | Phase 4 + 8: golden data, eval, baselines | `docs/results/`, kappa |

Dependency spine: A -> B -> C, with D feeding B and C. Schema changes require A, B
and C to agree in a PR comment before merge - which is exactly why the schemas were
frozen on day one.

## Phase 1 log (actual, 2026-11-27)

Built and verified against the real documents, not a plan:

| Document | Units | Chunks | Structural check |
| --- | --- | --- | --- |
| GDPR (Cellar XHTML) | 946 | 1,107 | 99 articles + 173 recitals, contiguous |
| DPDP Act 2023 (PDF) | 280 | 290 | 44 sections, 1 Hindi line dropped |
| DPDP Rules 2025 (PDF) | 128 | 178 | 23 rules + 7 schedules, 738 Hindi lines dropped |
| CCPA (leginfo, saved by hand) | 541 | 588 | 46 sections, `1798.100` -> `1798.199.100`, strictly increasing |
| **total** | 1,895 | **2,163** | max 200 tokens, none over budget |

Three deviations from the plan, each for a reason:

1. **GDPR comes from the Publications Office (Cellar), not eur-lex.europa.eu.**
   EUR-Lex answers scripted requests with HTTP 202 and a JavaScript challenge; no
   statute text. Cellar returns the same OJ XHTML. Both URLs are in SOURCES.md.
2. **Points do not repeat their lead-in.** Repeating it would break the invariant
   `document[char_start:char_end] == chunk.text`, which is what makes a citation
   re-verifiable from the canonical text. The lead-in is its own chunk and the
   point's `parent_chunk_id` points at it. The "repeat the lead-in" variant stays
   as a Phase 2 ablation.
3. **CCPA needs one manual step.** leginfo serves scripts HTTP 403 (Cloudflare).
   The page was saved from a browser as `data/raw/ccpa.html` (366,041 B) and
   recorded with `--record`, which hashed it without trusting any server reply.
   The container id guessed from an older layout (`codeLawSectionNoHead`) does not
   exist on the live page; the real one is `div#manylawsections`.

Bugs found by the tests, each of which would have shipped silently:

- a `Chunk` computed field (`header`) was written into `chunks.jsonl`, so the file
  could not be read back (extra field forbidden);
- Article 4's definitions all collided on `art_4_a` (three duplicate chunk ids)
  because a numeric enumerator was not opening its own item;
- after the first clause, later clauses lost their sub-rule parent (`r_2_b`);
- a rule heading sharing a line with its first sub-rule swallowed that sub-rule;
- the numbering chain restarted inside the First Schedule, mislabelling list items
  as rules 6-13;
- a fixed y-cut for running headers deleted the first body line of headerless
  pages, which is how rule 6 lost its own heading.

---

## Phase 2 log (actual, 2026-11-28)

Built and measured against the 2,163 chunks from Phase 1. No fine-tuning, no
reranker, CPU only.

### What was built

- `retrieval/{__init__,embed,fusion,metrics,index,search}.py`
- `scripts/build_index.py` (Chroma PersistentClient, ONNX MiniLM, cached embeddings)
- `scripts/eval_retrieval.py` (25 frozen queries, 3 modes, bootstrap CIs)
- `eval/queries.jsonl` (25 queries, labelled before any retrieval code)
- `docs/results/retrieval_ablation.md` (committed, regenerated by the script)

### Index

- 2,163 vectors, 384-dim, cosine space, `all-MiniLM-L6-v2` (ONNX)
- build: 310 s on the target laptop, embeddings cached in `var/embeddings.npy`
- collection size verified == chunk count == 2,163

### Ablation (N = 25, k = 10, RRF k = 60, pool = 50)

| mode | hit@10 | recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- |
| dense | 0.80 | 0.80 | 0.49 | 0.57 |
| bm25 | **0.96** | 0.96 | **0.75** | 0.80 |
| hybrid | 0.96 | 0.96 | 0.72 | 0.78 |

### Findings (and the honesty about them)

1. **BM25 beat the dense retriever on this corpus, by a wide margin.**
   0.75 vs 0.49 MRR. Statute text is full of identifiers ("r. 8(3)",
   "1798.120(c)", "s. 8(5)") that a general-purpose encoder blurs and that
   BM25 matches exactly. This is the expected behaviour, measured rather than
   assumed.
2. **Hybrid did not improve on BM25.** 0.72 vs 0.75 MRR (within the bootstrap
   interval, given N = 25). The RRF fusion diluted BM25's exact matches with
   dense noise. It is reported as *not* an improvement; no tuning was done to
   make it one.
3. **The dense retriever's failures are semantic, not lexical.** q01 (erasure
   because no longer necessary) ranked `art_17_1` first but never `art_17_1_a`;
   q08 (access) and q10 (impact assessment) returned recitals instead of articles.
   q25 (notice at collection) returned nothing relevant in the top 10.
4. **Confounds to state, not hide.** The queries are paraphrases of the statutes,
   which favours lexical overlap; they were written by one author; N = 25. The
   bootstrap intervals (2,000 resamples) are quoted in the report. A difference
   below ~0.10 in MRR is not claimed as real.
5. **Reranker and header ablation are planned, not measured.** No cross-encoder
   (needs torch or an ONNX cross-encoder, deferred); the header switch exists but
   was not ablated on this run.

### Deviations from the plan

- **No torch.** `sentence-transformers` was dropped in favour of chromadb's ONNX
  build of the same model. Same weights, no training, ~80 MB instead of ~1.5 GB.
- **Embeddings cached.** `var/embeddings.npy` + `var/embeddings.json`; a failed
  insert or aborted run no longer costs five minutes of CPU.
- **`requirements.txt` now pulls in `requirements-retrieval.txt`** instead of
  pinning chromadb 0.5/0.7 (the installed version is 1.5.9).
- **`retrieval/__init__.py` loads lazily** so importing `metrics` or `fusion`
  does not require chromadb, numpy or onnxruntime (CI stays cheap).

### Next

Phase 3: predicate extraction with Ollama qwen2.5:3b, grounding check, and the
predicates schema. No numbers to report yet.

---

## Phase 3 log (actual, 2026-11-29)

One predicate per chunk, every evidence quote grounded as an exact substring of
the chunk it cites, one retry on failure. No fine-tuning; qwen2.5:3b on CPU.

### What was built

- `extract/{grounding,prompt,llm,extractor}.py`
- `scripts/extract_predicates.py` (`--limit`, `--model`, `--resume`/`--no-resume`)
- `tests/test_grounding.py` (8 tests: normalisation, whitespace, offsets, misses)

### Run (full corpus)

| quantity | value |
| --- | --- |
| chunks | 2,163 |
| predicates written | 1,957 |
| failed (no predicate) | 206 |
| failure rate | 9.5% |
| first-attempt ok | 1,877 |
| succeeded on retry | 75 |
| wall clock | 155,106 s (43.1 h) |
| model / prompt | qwen2.5:3b / v1.0 |
| sampling | temperature 0, `num_predict` 256, `num_thread` 4 |

The 43 h is wall clock on the target laptop, including periods when the machine
slept; active generation was ~31-40 s/chunk. The 5 smoke predicates were reused
by resume, so 1,877 + 75 + 5 = 1,957. **That table describes the v1.0 run.** The
corpus on disk is now 2,019 rows after the v1.1 merge, so the numbers below, not
this table, are the current statement about what is in `predicates.jsonl`.

### Validation (re-run over every row, merged 2,019-row corpus)

`scripts/verify_corpus.py` re-applies the Phase 3 checks to
`data/processed/predicates.jsonl` as merged, read-only, and writes
`docs/results/extraction_validation.md` + `.json`. Computed 2026-12-04:

- 2,019/2,019 parse as `Predicate` against the frozen schema
- 2,019/2,019 evidence quotes re-grounded against their chunk text: **0 ungrounded**
- **0** bad offsets, **0** duplicate predicate ids, **0** citation mismatches,
  **0** missing chunks, **0** law mismatches against the chunk header
- all 2,163 chunk rows parse and their stored `sha256` matches the text
- coverage reconciles exactly: 2,019 covered + 144 uncovered = 2,163
- composition: 1,881 `v1.1` + 131 `v1.0` + 7 `curated-v1`; 2,012 rows from
  `qwen2.5:3b`, 7 `manual:curated`; no chunk carries more than one predicate

That is integrity of the rows that exist, not extraction quality. It does not say
the right obligation was read out of a provision; field-level extraction F1 is
still **n/a** because no field-level gold set exists.

### Failure breakdown (206)

| reason | count |
| --- | --- |
| grounding failed: quote not found | 199 |
| ollama call timed out | 5 |
| malformed / non-JSON output | 1 |
| no predicate and no recorded failure | 1 |

### Distribution of what was extracted

| law | predicates |
| --- | --- |
| GDPR | 1,061 |
| CCPA | 477 |
| DPDP Act | 262 |
| DPDP Rules | 157 |

Modality: MUST 1,048 / MAY 626 / MUST_NOT 283. Median confidence 0.95; 336 rows
below 0.5. Top actions: `process_personal_data` 286, `provide_notice` 229,
`establish_legal_basis` 182, `respond_to_data_principal_request` 149,
`transfer_personal_data_cross_border` 73, `erase_personal_data` 29.

### Bugs found, and what they mean for Phase 5

1. **Every optional field was silently dropped.** Ollama's schema-constrained
decoding emits only keys in `required`, and the v1.0 schema required just seven
fields. Result: `numeric` = 0, `exceptions` = 0, and all trigger fields absent
across all 1,957 predicates. Fixed by listing every field in `required` (nullable
fields allow `null`, arrays allow `[]`) and bumping the prompt to **v1.1**.
2. **The erasure-vs-retention anchor is extracted but not machine-visible.**
`gdpr:art_17_1_a` (action `erase_personal_data`) and `dpdp_rules:r_8_3` both
have grounded predicates, but r. 8(3) was labelled `erase_personal_data` with
no numeric constraint, even though its text says "retain ... for a minimum
period of one year ... after which ... erased". Phase 5 cannot detect the
CONFLICT until r. 8(3) carries `action=retain_personal_data` and
`numeric.quantity=retention_days, op=">=", value=365`.
3. **Closed vocabularies were not adhered to.** 842/1,957 actions fell back to
`unclassified` (the model also emitted values like "notify", "classified",
"provide_consent"), and 1,905/1,957 data categories collapsed to
`any_personal_data` (including "unclassified"/"unchanged"). Normalisation
kept the schema valid but loses signal; v1.1 tells the model to emit exact
strings only.
4. **The failure log was double-counted.** Two extraction processes ran
concurrently against one Ollama instance, so each appended to the same file:
402 lines for 223 unique chunks. Reconciled to the 206 chunks that genuinely
have no predicate. Only one run at a time from now on.
5. **Predicates were written only at the end of the run.** Fixed: each predicate
is appended the moment it passes grounding, so a crash loses at most one row.

### Deviations from the plan

- **`num_predict` capped at 256 and `num_thread` 4** to bound per-chunk time.
- **On-disk cache keyed by prompt hash**; resume is free for completed chunks.
- **No `ollama` Python package**; a small urllib client keeps the dependency set
  unchanged.

### Next (required before Phase 5)

Re-extract with prompt **v1.1** so numeric/exceptions/triggers are populated.
A full re-run is ~43 h; the cheap first pass is the **82 chunks that mention a
duration** (the numeric candidates) plus the **206 failures**. The anchor chunk
`dpdp_rules:r_8_3` must come out as `retain_personal_data` with
`retention_days >= 365`, or the CONFLICT rule must not be claimed as working.

---

## Phase 5 log (actual, 2026-11-30)

Built the deterministic engine before the v1.1 extraction finished, because it
consumes `Predicate` objects and does not care which prompt produced them.

### What was built

- `reason/{__init__,applicability,engine}.py`
- `tests/test_reason_engine.py` (13 tests: interval arithmetic, exception scope,
  same-law pairs, inapplicable laws, children's consent, determinism, staged
  commencement)
- `scripts/select_v11_chunks.py` - reproducible selection for the v1.1 re-run
- `scripts/merge_predicates.py` - validated, backed-up merge of a patch by chunk_id
- `extract_predicates.py` gains `--chunk-ids-file`, `--output`, `--failures`
  (a targeted run must not overwrite the 1,957-row corpus or the 206-row log)

### The two rules, and why only two

| rule | axis | verdict |
| --- | --- | --- |
| `erasure_vs_retention` | days of retention | empty intersection -> CONFLICT |
| `children_consent` | minimum age for parental consent | stricter age dominates -> COMPATIBLE |

Everything else produces no finding. There is no catch-all that guesses: a finding
exists only where two provisions can be placed on one axis. That keeps M4's
"100% on hand-written predicate tests" claim checkable instead of aspirational.

### Modelling assumption (argue with this, not with the arithmetic)

The necessity horizon of a record is the profile's **declared retention period**
for that category. A category with no declared retention produces no finding.

### The honest surprise: the shipped case study is not a CONFLICT

Running the engine on `data/fixtures/profile_indian_healthtech.json` with the two
fixture predicates returns **2 COMPATIBLE findings, 0 CONFLICT**:

| category | floor | declared retention | verdict |
| --- | --- | --- | --- |
| health | 365 | 2555 | COMPATIBLE, margin 2190 days |
| traffic_data | 365 | 365 | COMPATIBLE, margin 0 days |

Both categories are retained at or above the Indian floor, so the firm *can*
satisfy both provisions. `data/fixtures/report_example.json` shows a CONFLICT
because it reasons about "a record no longer needed for its purpose", which is a
record-level condition, not the profile's declared policy. Both readings are
defensible; they are not the same claim, and the engine must not borrow the
stronger one.

To make M5 concrete the case study needs at least one category whose declared
retention is **below 365 days** (e.g. support-ticket contact data at 180 days).
That is a change to a fictional profile's input, not to a measurement, but it is
a scope decision and is recorded here rather than made quietly. Until then the
COMPATIBLE verdict carries an explicit residual-risk sentence in its explanation.

### Still true of the corpus data

The 2,019-row corpus is mixed-version, and `numeric` is filled on **5 rows only**,
all `manual:curated` (3 `min_age_years`, 2 `retention_days`; 3 DPDP Rules, 1 GDPR,
1 CCPA). No `qwen2.5:3b` row carries a numeric constraint, so rule 1 matches the
curated floor rows and nothing else. That is enough for the erasure/retention
finding on this corpus; it is not evidence that numeric extraction generalises to
unseen provisions. 863 of 2,019 rows are `action: unclassified`.

### Next

The v1.1 subset run started 2026-11-30: 363 chunks (96 duration-bearing, 81
retention/erasure, 206 previously failed), writing to `var/predicates_v11.jsonl`
so the corpus file is untouched until `scripts/merge_predicates.py` validates it.

## Phase 4 log (draft, 2026-11-30)

Golden dataset started while the v1.1 extraction runs. `data/golden/cases.jsonl`
holds 12 synthetic cases (7 dev, 5 test), 10 expected findings (5 CONFLICT, 5
COMPATIBLE) and 3 cases that expect silence. `docs/GOLDEN_GUIDE.md` is the
labelling procedure; `tests/test_golden_cases.py` refuses a case with a duplicate
id, a missing split, an unexplained silence, or an expectation in a category no
rule implements.

Four things the drafting exercise exposed, all of them now written down rather
than worked around:

1. `INDEPENDENT` is unreachable - no code path emits it. "No interaction" is
   recorded as `"expected": []` (expected silence), and Phase 8 must report that
   as a design limit, not as 0/0 accuracy.
2. The engine pairs *every* erasure predicate with the retention floor, and
   several GDPR Art. 17 sub-provisions are classified ERASE, so one profile emits
   duplicate findings on the same axis. The golden set names the canonical
   provision; duplicates must be counted as a separate rate. Dedup is a Phase 5.1
   candidate.
3. `ExpectedFinding` has no data-category field, so a case with one CONFLICT and
   one COMPATIBLE on the same law pair identifies its rows only by label. Fixing
   that is a `SCHEMA_VERSION` bump, so it waits for a decision.
4. The shipped case study profile still yields COMPATIBLE only, confirming the
   open scope question: without a category retained below 365 days there is no
   reproducible anchor CONFLICT. The draft set supplies that category (contact,
   180 days) in a *new* synthetic profile rather than editing the case study.

Not done: second annotator, adjudication, kappa (N would be 10 - too small to
mean anything).

### Extension (2026-11-30, later the same day)

Five conflict cases added, each differing in what makes it a conflict rather than
in its arithmetic: erasure on consent withdrawal (GDPR 17(1)(b), credentials
60 d), on unlawful processing (17(1)(d), biometric 90 d), against the second
floor provision (r. 6(1)(e), logs 200 d), with the EU-only carve-out present on
the erasing predicate (17(1)(a) x r. 8(3), identity 150 d), and with an exception
that names no law (CCPA 1798.105(d)(8), location 150 d). Every label was checked
by running `reason.engine.analyse` on predicates built from the real chunk text
before it was written down; all five come out CONFLICT.

The set is now 17 cases (10 dev, 7 test), 16 expected findings (10 CONFLICT, 6
COMPATIBLE), 2 silences: 59% conflict, 41% non-conflict, which is the plan's
"about 40% non-conflicts". Two corrections came out of the exercise:

1. **`case_india_only_180d` was wrong.** It expected silence on the reasoning
   that the engine never pairs a law with itself, but the engine pairs
   `DPDP_ACT` with `DPDP_RULES` - they are separate `LawCode` values - and the
   Act's own s. 8(7) is an erasure duty. It is now COMPATIBLE by s. 8(7)'s "any
   law for the time being in force" proviso.
2. **That correction exposed an engine gap, not an annotation one.**
   `exception_absorbs_retention` recognises "any other law" and "other law for
   the time being in force" but not the bare "any law for the time being in
   force", so the engine still emits CONFLICT for case 5. The expectation is
   left as the statutes read; the matcher needs widening before Phase 8.

Also fixed: three CCPA expectations cited "Cal. Civ. Code s. 1798.105(a)" while
the corpus emits "CCPA s. 1798.105(a)", which would have scored as a missed
finding. A new test now refuses any expectation whose citation is not in the
corpus.

The floor's *number* could not be varied. The corpus has one general retention
floor (r. 8(3), one year) and one narrower one-year log duty (r. 6(1)(e)); CCPA
1798.100(a)(3) and GDPR 5(1)(e) are ceilings, the Third Schedule's three years is
an inactivity ceiling, and s. 8(7)(b)'s ten-year bank illustration is banking
law. A 30/90/730-day floor would have been invented, so no such case was added.

## Phase 6 log (actual, 2026-11-30)

The scoring harness exists and the first real numbers exist with it:
`src/statuteradar/eval/scorer.py`, `scripts/run_eval.py`, and the generated
`docs/results/eval.md` + `eval.json` (N is in both; nothing here is a percentage
without its denominator).

### Why the extraction run was stopped

The v1.1 subset was at 131/363 with 61 failures, ~46% against the 9.5% baseline,
and its chunk order put every DPDP Rules provision *last* - the one floor the
corpus has would have arrived after roughly ten more hours. It was stopped and
replaced with a targeted run over the 7 chunks the golden set actually cites
(`var/priority_ids.txt`, 601 s, 6 rows, 1 failure). The remaining ~360 chunks are
still 'planned': a full re-extraction buys coverage the prototype does not need
yet, and on this model it would buy about half a corpus.

### The corpus had no floor, which is why nothing scored

`dpdp_rules:r_8_3` was v1.0-labelled `erase_personal_data`. It is a retention
floor: "shall retain ... for a minimum period of one year ... after which the
Data Fiduciary shall cause such personal data and logs to be erased". With no
floor, no erasure/retention pair exists and the first measured run produced 0
findings on 1,957 predicates - a silent zero, not a wrong answer.

The targeted re-run got the action right but the number wrong
(`response_days: 1.0` for "one year") and failed grounding on the long sentence.
Both DPDP floor rows are therefore **hand-reviewed** in
`data/curated/predicates_curated.jsonl`, marked `manual:curated`, with the quote
copied verbatim from the chunk and the offsets computed by the grounding check.
`data/curated/README.md` records why, and `tests/test_corpus_predicates.py` fails
if a later merge silently replaces them.

### Dedup (Phase 5.1) - what it changed, measured

The first run: precision **3.6%**, recall 81.2%, F1 6.8%. 249 of the 351 false
positives were the same axis reported once per Art. 17 sub-provision. The engine
now reports one finding per (retention floor, data category, erasing law),
citing the lowest-numbered provision and recording the siblings on the finding:

- before: P 3.6% / R 81.2% / F1 6.8%
- after:  P 42.4% / R 87.5% / F1 57.1% (N = 17 cases, 16 expected findings)
- dedup alone, before the matcher fix below: P 39.4% / R 81.2% / F1 53.1%

Recall did not move, which is the point: dedup removed noise and changed no
verdict. Citation agreement is 13/13 once collapsed siblings count as cited, so
collapsing did not lose the labelled ground.

### The matcher gap that cost one labelled case

`case_india_only_180d` expects COMPATIBLE and the engine said CONFLICT.
`exception_absorbs_retention` matched "any **other** law for the time being in
force" but not the bare "any law for the time being in force", which is how the
DPDP Act qualifies its own erasure right in s. 12(1): "in accordance with any
requirement or procedure under any law for the time being in force". Two changes,
both recorded rather than tuned to the label:

1. the marker list now recognises the bare phrase; and
2. `dpdp_act:s_12_1` is hand-reviewed in `data/curated` with that qualification,
   because v1.0 extracted the right with no exception at all.

Recall 81.2% -> 87.5%, F1 53.1% -> 57.1%, exact cases 2/17 -> 3/17. The EU-only
qualification is still narrow, and a test pins that: widening the matcher must not
turn a Member-State obligation into an Indian one.

### Two precisions, and why the second is not a rescue

**precision (all) 39.4%** counts every finding the cases did not ask for.
**precision (labelled axes) 92.9%** excludes findings on a rule+law pair no case
labels. All 17 excluded findings are one axis: the DPDP Act's own erasure right
(s. 12(1)) against the DPDP Rules floor, which is a real conflict for an India
profile and which no golden case enumerates. Scoring it as an error would measure
annotation coverage, not reasoning - but it is still reported, still counted in
the strict number, and still costs the F1 above. `docs/GOLDEN_GUIDE.md` §7 states
the rule.

### What the first numbers say, in order of size

1. **2 of 16 findings are missed**, both children cases: extraction returned
   `min_age_years = null` for r. 10(1), s. 1798.120(c) and Art. 8(1), so those
   cases are *blocked by input* and are reported as such rather than as engine
   failures. The third miss, `case_india_only_180d`, is now found: see below.
2. **17 findings are on unlabelled axes** (the India-internal conflict above).
   The honest fix is more labels, not a quieter engine.
3. **Exact-case rate is 2/17.** That counts a case as exact only when every
   expectation is met and nothing else is emitted; with extra axes reported it
   is the strictest possible reading, and it is kept because it is honest.

### Not done, and now measured rather than assumed

- Calibration/ECE: still impossible - 13 matched findings is not a calibration
  set.
- B1 (LLM-only) baseline: still not run, so "F1 0.53 beats a prompt" is **not**
  claimable yet. That comparison is the one that decides whether the symbolic
  layer earns its place.
- Full-corpus v1.1 extraction: stopped deliberately, see above.

## Phase 8 log (actual, 2026-11-30) - the baseline that decides the claim

The engine's whole justification is that placing two provisions on a shared
numeric axis beats asking a model to read them. That is now measured instead of
asserted.

### Protocol, and why it is not a strawman

`scripts/run_baseline.py` gives `qwen2.5:3b` - the same model on the same CPU -
the profile's declared retention and the **corpus text of every provision the
engine used**, plus the same candidate law-pairs the rule emits, and asks for one
label per pair. Its answers are converted into `Finding` objects and scored by
`eval.scorer`, so precision, recall, the duplicate bucket, the unlabelled-axis
rule and the exact-case rule are identical for both. A separate scorer for the
baseline would produce two numbers nobody can compare.

Two protocol decisions, both recorded:

1. **Binary labels.** The pilot prompt allowed `INDEPENDENT`; over the first two
   cases the model answered `INDEPENDENT` on all four pairs, i.e. it declined.
   The comparison then forces the same two labels the engine emits, so the
   baseline cannot win by abstaining. That refusal is written into the report
   rather than quietly dropped.
2. **Silence is scored.** Three cases have no applicable law pair (EU-only,
   GDPR-vs-CCPA children, and undeclared retention). The baseline emits nothing
   there and is scored as silent-correct, not excluded - dropping true negatives
   would flatter it.

A third decision was forced by re-measuring: `candidate_pairs` originally paired
*every* erasure duty with *every* retention floor of another law, ignoring the
data category. The engine does not: it requires both provisions to bind the same
category of the profile, with a declared retention period for it. The baselines
were therefore being asked questions the engine would never answer - a
traffic-data floor against a contact-only profile - which inflated their false
positives and made the comparison flattering to the engine. The pair rule now
applies the engine's own gate (`shared_categories`), and the numbers below are
post-fix.

### Result (N = 17 cases, 16 labelled findings, 1,957 predicates)

| system | P (all) | P (labelled axes) | R | F1 | exact cases | silent cases correct |
| --- | --- | --- | --- | --- | --- | --- |
| engine | 42.4% | 100.0% | 87.5% | 57.1% | 3/17 | 2/2 |
| B1 (qwen2.5:3b) | 14.8% | 30.8% | 25.0% | 18.6% | 2/17 | 2/2 |
| B2 (retrieval-only) | 37.0% | 76.9% | 62.5% | 46.5% | 2/17 | 2/2 |

The engine's F1 is 3.1x B1's on the same inputs. The interesting part is not the
gap, it is its shape: B1 emitted 27 findings for 16 labelled ones, and the 23
wrong ones are 14 on an axis no case labels plus 9 that actively contradict a
labelled axis. After the pair-gate fix it no longer invents conflicts on the
silent profiles; what remains is the worse error - a wrong verdict on a genuine
pair.

### What this does and does not license

- It licenses: "on this golden set, with extraction held fixed, the symbolic layer
  outperforms the same model asked directly, at 3.1x F1 and 3.5x the recall."
- It does not license any claim about a per-rule breakdown: 16 findings do not
  survive being split by rule. The B2 retrieval-only baseline is measured
  separately (Phase 8b log below).
- The model was given the exact provision texts and exact retention values, which
  is more context than a user would normally supply. If anything that flatters
  B1, so the direction of the result is safe; the magnitude on a retail user's
  question would be worse for both systems.

### Still not done

- ECE: still not computable - no calibrated confidence for either system.
- Full-corpus extraction: stopped deliberately (Phase 6 log).

## Phase 7 log (actual, 2026-11-30) - the surface, and what serving it found

`scripts/run_api.py` serves one screen at 127.0.0.1:8000:

- **Left**: the structured profile - jurisdictions, data categories, declared
  retention days per category, whether children's data is processed. All the
  schema's `Profile` needs, and nothing that invites free text (the PII guard in
  the schema is the backstop, not the design).
- **Right**: the report. Per finding: the label, the confidence and its band, both
  provisions with their verbatim corpus quotes, the proof trace as a timeline, and
  the explanation. Below: the applicability chips, the limitations list and the
  disclaimer.

Two properties are deliberate:

1. **No model call at request time.** Predicates are read from
   `data/processed/predicates.jsonl` once per process, so a request is
   deterministic and takes milliseconds. The LLM ran during extraction; asking it
   again at question time would make the same question produce different answers.
2. **Nothing is recomputed in the browser.** The endpoint returns the engine's
   `Report` unchanged, and the page renders it. A UI that re-derives a verdict is
   a second implementation that can disagree with the one that was measured.

### The bug the screen found in five minutes

The first rendered report cited **GDPR Art. 15(1)(e)** for the anchor conflict.
That provision requires the controller to tell the subject that *a right to
erasure exists* - a transparency duty, not an erasure duty. Extraction had
labelled it `erase_personal_data`, and because dedup picks the lowest chunk id as
the canonical citation, `art_15_1_e` sorted before `art_17_1_a` and won. Every
number in `docs/results/eval.md` was unaffected (the law pair and label were
right), which is exactly why the scorer did not catch it.

It is now hand-reviewed as `provide_notice` in `data/curated`, the finding cites
Art. 17(1), and `tests/test_api.py` fails if the wrong article comes back. This is
the argument for building the surface at all: a citation is the product, and no
aggregate metric was ever going to show that the citation was wrong.

### Not done on this phase

- No PDF/JSON export, no saved history, no authentication. It is a local
  single-user tool; there is no multitenancy to get wrong because there are no
  accounts.
- No accessibility audit beyond semantic HTML (labels, table headers, list markup).
- The 5-screen mock (landing, results, evidence drill-down, compare, settings)
  collapsed to one screen, which is the honest version: there is one question and
  one answer.

## Phase 8b log (actual, 2026-11-30) - the retrieval-only baseline, and a proof it cannot work

`scripts/run_b2.py` gives the same candidate pairs to `nomic-embed-text`
(768-d, CPU, embeddings cached by content hash) and labels each pair from the
cosine similarity of the two provision texts against a threshold. It never reads
the declared retention - it *cannot*, because the profile is not an input. That is
the definition of the rung, not a limitation imposed on it.

### Three guards against measuring it in a way that flatters the engine

1. **Threshold chosen on dev, applied unchanged.** The cutoff is picked by the
   same case-level F1 the engine is judged by, on the 10 dev cases, then used for
   all 17. Fitting it on the whole set would be fitting the test set.
2. **An oracle ceiling.** The best F1 reachable by *any* threshold, in either
   direction, chosen on the whole set, is reported next to the honest number. If
   the ceiling is low, the failure is the signal, not the tuning.
3. **A threshold-free number.** Pair-level AUC, so the conclusion does not rest on
   one cutoff. Reported with its counts.

### The pair-gate bug this phase found in the B1 harness

Before re-running, `candidate_pairs` was pairing every erasure duty with every
retention floor of another law, ignoring data categories. The engine has never
done that: it requires both provisions to bind the same category, with a declared
retention period. So the baselines were being asked questions the engine would
never answer - a traffic-data floor (`r. 6(1)(e)`) against a contact-only profile.
That inflated their false positives and quietly flattered the engine. The rule now
calls the engine's own `shared_categories` / `necessity_horizon_days`, and B1 was
re-run on the corrected pairs (its numbers moved 17.8% -> 18.6% F1, and it stopped
inventing findings on the silent profiles).

### Result (N = 17 cases, 16 labelled findings, 27 candidate pairs)

| system | P (all) | P (labelled axes) | R | F1 | exact cases |
| --- | --- | --- | --- | --- | --- |
| engine | 42.4% | 100.0% | 87.5% | 57.1% | 3/17 |
| B2 retrieval-only, dev threshold | 37.0% | 76.9% | 62.5% | 46.5% | 2/17 |
| B2, oracle threshold on the whole set | 40.7% | - | 68.8% | 51.2% | - |
| B1 LLM-only (Phase 8) | 14.8% | 30.8% | 25.0% | 18.6% | 2/17 |

### Why no threshold can reach the engine: it is structural, not statistical

The candidate rule hands the *same two sentences* to every case, so B2's verdict
for a law pair is identical for a company retaining contact data 180 days and one
retaining it 365. The golden set expects CONFLICT and COMPATIBLE respectively for
exactly that pair (7 CONFLICT cases, 2 COMPATIBLE). One number per pair cannot be
both, so the structural floor on this set is 2 errors before any score is
computed - and B2 makes 23 (17 FP + 6 FN). The similarities span only 0.086
across all law pairs: statute text reads alike whatever it says.

### The uncomfortable result, stated rather than buried

**B2 beats B1** - 46.5% F1 against 18.6%. A cosine cutoff outperforms the 3B model
asked to judge the same pairs. That does not weaken the engine's claim; it
sharpens it. The task is arithmetic on intervals, and neither a similarity score
(no interval) nor a small model (unreliable arithmetic) does it: the engine keeps
100% precision on labelled axes and 87.5% recall, and its remaining errors are
findings on axes no case labels, not wrong verdicts.

### Still not done

- ECE: neither B1's labels nor B2's cosine is a probability. B2's `confidence` is
  the raw similarity and is documented as such; no calibration claim is made for
  either baseline.
- The candidate-pair rule is still one pair per law combination, not one per
  (law, category). Splitting it would give the baselines more questions than the
  engine reports answers, so it stays as is and is stated as a limitation.
- Nothing here says how B2 behaves on a corpus it was not tuned against: the
  threshold comes from 10 cases, and 10 is the whole set's dev half.

## Phase 9 log (actual, 2026-11-30) - demo and talk, from committed numbers only

Two documents, no new machinery: `docs/DEMO_SCRIPT.md` (6 minutes, timed, with a
fallback ladder and prepared Q&A) and `docs/SLIDES.md` (10 slides plus the mapping to
a written report). Both are restricted to figures printed under `docs/results/`; each
number carries the file it came from, and anything unmeasured is written `n/a` with a
reason rather than estimated. Derived ratios were removed for this reason - 57.1% vs
18.6% is checkable, "3.1x" invites a reader to check my arithmetic instead of the result.

Rehearsing the script on the live surface exposed two things that would have been said
out loud on stage:

- the empty-state text claimed "3 of 16 golden cases are missed for extraction reasons";
  the measurement is 2 missed findings across 2 cases (`docs/results/eval.md`). A wrong
  number in the product is worse than a wrong number in a slide, because it is the one
  the audience reads for themselves.
- the applicability chips compared against `"APPLIES"` while the schema serialises
  `"applies"`, so every law rendered in the non-applying style - GDPR "applies" was shown
  grey. Cosmetic, but it is the first thing on the results screen.

The demo's strongest beat is now the one that needs no numbers at all: tick only contact
data at 180 days and get 1 CONFLICT; change the retention to 365 and get 0 CONFLICT and
2 COMPATIBLE. Same two provisions, same text, same binary. That is the thesis in one click.

Not done, and named: no recorded video, no deck file (the outline is the deliverable),
no screenshots. A recording is only worth making once the script stops changing, and the
slide layout is a design decision for the person presenting.

## Phase 10 log (actual, 2026-12-01) - two accuracy defects fixed, and their cost paid

This phase changed the engine and the corpus together, so both numbers moved for a
reason that can be checked. Measured on the same 17 cases and the same 1,957 rows:

| | before | after |
| --- | --- | --- |
| TP / FP / FN | 14 / 19 / 2 | 16 / 15 / 0 |
| precision (all) | 42.4% | 51.6% |
| recall | 87.5% | 100.0% |
| F1 | 57.1% | 68.1% |
| exact cases | 3/17 | 4/17 |
| duplicates | 2 | 0 |
| blocked expectations | 4 | 0 |

Source: `docs/results/eval.md` and `eval.json`, regenerated by `scripts/run_eval.py`.

What was actually wrong:

1. **The children's-consent rule could not fire, and would have misfired if it
   could.** All three age provisions (GDPR Art. 8(1), DPDP Rules r. 10(1), CCPA
   s. 1798.120(c)) were extracted with no `min_age_years`, so both children cases
   were unscoreable - 2 of the 2 missing findings. Fixing extraction alone would
   have been worse than leaving it: Rule 2 had no gate on the profile, so two age
   thresholds would have produced a consent finding for every adult-only profile
   where the laws apply. The engine now runs Rule 2 only when
   `children.processes_children_data` is true, and three grounded curated rows
   supply the ages (`data/curated/README.md`). For r. 10(1) the number 18 comes
   from the Act's definition of "child", which the row's `notes` says out loud
   rather than pretending the rule's own text contains it.
2. **Two retention floors from one law made two findings on one axis.** r. 6(1)(e)
   is traffic-specific and r. 8(3) is general, so a traffic-data profile has two
   floors and the erasure duty was paired with each, emitting a duplicate verdict.
   The Phase 5.1 dedup rationale (one axis, one verdict) now applies to the
   retaining side too: the strictest floor is cited and the others are recorded as
   collapsed. This is what took duplicates from 2 to 0.

What did **not** change, and is deliberately not counted as a win: the 15 remaining
"unlabelled" findings are all DPDP Act s. 12(1) against a DPDP Rules floor. They are
COMPATIBLE because s. 12(1)'s own proviso yields to "any law for the time being in
force", and no case labels that axis. They are annotation coverage, not engine
error, which is why `precision (labelled axes)` stays 100.0% and F1 is still reported
on the strict number.

The honest reading: recall is now 100% **on 16 labelled findings**, which is a small
set, and that is a ceiling of the corpus, not a claim about the tool. Precision on
the strict count is limited by an unlabelled axis that would need a fourth annotator
decision (label it CONFLICT, COMPATIBLE or out of scope) to move by reasoning rather
than by suppression. Adjudicating that axis is the next accuracy step, not a third
rule.

---

## Phase 11 - annotation coverage, UI rebuild, release (2026-12-01)

Phase 10 closed the two engine defects and left one number held down by the dataset:
15 findings sat on DPDP Act s. 12(1) against a DPDP Rules retention floor, and no case
labelled that law pair, so the strict precision counted them as errors. That was
annotation coverage wearing an error's clothes. This phase adjudicates the axis
instead of suppressing it.

### What changed

1. **The DPDP Act s. 12(1) axis is labelled, not deleted.** s. 12(1) makes the data
   principal's erasure right exercisable "in accordance with any requirement or
   procedure under any law for the time being in force", and the DPDP Rules are such a
   requirement, so the verdict is COMPATIBLE - the same ground the set already labels
   for s. 8(7)(a) in `case_india_only_180d`. 15 expectations were added across 13 cases
   with the arithmetic written out per case (`var/adjudicate_dpdp_axis.py` is the
   one-off that wrote them; the rationales live in `data/golden/cases.jsonl`).
   **No engine code changed.**
2. **The measurement before the labels is kept.** `docs/results/eval.md` and `eval.json`
   as they stood are archived at `eval_pre_adjudication_2026-12-01.md`/`.json`, so the
   difference between annotation work and reasoning work is auditable. `run_eval.py`
   now prints the label set and its provenance on every run.
3. **Both baselines were re-run against the same labels**, because a comparison table
   with one stale row is worse than no table.
4. **The surface was rebuilt** (`src/statuteradar/api/static/index.html`): four preset
   scenarios, a verdict summary, per-finding proof traces, report download/copy/print,
   keyboard run, and a light-on-dark layout that prints. No new dependency, no build
   step - the API still serves one file.
5. **Version 1.0.0**, and `app.py` now reads `__version__` instead of hardcoding it.

### Result (N = 17 cases, 31 labelled findings, 1,957 predicates)

| system | P | R | F1 | exact cases |
| --- | --- | --- | --- | --- |
| engine | 100.0% | 100.0% | 100.0% | 17/17 |
| B2 retrieval-only | 81.5% | 71.0% | 75.9% | 11/17 |
| B1 LLM-only | 25.9% | 22.6% | 24.1% | 4/17 |

Before the label pass, on the same code: engine P 51.6% / R 100.0% / F1 68.1%, 4/17
exact, 15 unlabelled findings.

### How to read that 100%, and how not to

It means the engine agrees with 31 written expectations on 17 cases. It does **not**
mean the tool is right about the law, and three things keep that honest:

- 15 of the 31 labels were adjudicated by the author of the engine, on the same day,
  with the engine's behaviour known. That is a conflict of interest, and the fix is a
  second annotator, not a bigger table.
- 17 cases cannot support a rate to one decimal. One case is worth 5.9 points of F1.
- The pre-adjudication run sits in the repo next to this one, so a reader can see
  exactly how much of the movement was labels.

The structural claim is unchanged and does not depend on those 31 labels: a text-only
labeler gives one verdict per law pair, so it cannot answer both the 180-day and the
365-day profile. Its floor is 3 errors, it makes 14, and its similarity ranking points
the wrong way (AUC 0.239).

Still not measured, and named as such: Cohen's kappa (one annotator), ECE (no calibrated confidence), end-to-end accuracy on open questions (retrieval bypassed).

---

## Phase 12 - release audit against the plan (2026-12-02)

A read-only pass over `SCOPE.md` and this plan, checking every MUST/SHOULD item and
every exit criterion against the repository rather than against memory. Result: the
four non-negotiable items (M4 engine + traces, M5 CONFLICT, M8 notice, M10 PII guard)
are present and tested, and the phases the README calls done reproduce their numbers.
Four things did not match, and are corrected here:

1. **M2 was marked done with a reranker that does not exist.** The ablation table is
dense / BM25 / hybrid; the Phase 2 log itself says the cross-encoder is *planned*.
   The README now says `partial` and names the missing mode. No new reranker was
   added: that would be a new measurement, not a release fix.
2. **M3's exit criterion is field-level extraction F1, which was never measured.**
   There is no field-level gold set, so the number cannot be produced by re-running
   a script. It is listed as `n/a` with that reason; the 7 curated rows are a
   correctness fix, not a sample.
3. **No release tag existed** although `__version__` has been `1.0.0` since Phase 11.
   `v1.0.0` now points at the release commit.
4. **Two cadence artefacts named by this plan were missing**: `docs/DIARY.md` and
   `references.bib`. Both now exist; the diary only indexes what the phase logs and
   `git log` already record.
5. **Phase 9 is documents, not a recording.** The script and the slide outline exist
   and every figure in them is sourced, but there is no recorded video and no LaTeX
   report skeleton. Both are named in the README rather than implied by a `done`.

Genuinely blocked, not skipped: a real kappa needs a second human to label
`data/annotation/sheet.html`; ECE needs a calibrated confidence and more findings
than 31; and a full-corpus v1.1 extraction is ~43 h of CPU for coverage the
prototype does not use. Those stay *planned* and are stated as such in the README.

### Closing pass, later the same day

Three things were finishable without inventing a measurement, and are now done:

6. **The 43-hour run has a safe driver.** `scripts/run_full_extraction.py` wraps the
   same `extract_one` call with a pid+heartbeat lock (the Phase 3 double-count), a
   resume, per-chunk flush, and a validation pass over schema, grounding, citation
   and field coverage. It writes to `var/`, never to the committed corpus, and
   merges only through `merge_predicates.py`. Four unit tests cover the planning,
   validation and lock logic without needing Ollama.
7. **`docs/RUNBOOK.md` says which step is which.** Every open item now has either a
   copy-paste command or a written reason it cannot be computed: the long run, the
   second annotator, the field-level gold set, the PDF rebuild, the reranker, ECE.
8. **Phase 9's missing skeleton exists and compiles.** `docs/report/main.tex`
   carries the committed numbers with the artefact each came from, and
   `docs/report/main.pdf` is built by `pdflatex` + `bibtex` from `references.bib`.
   It is a skeleton: the author block is a TODO and the demo video is still absent.

### Corpus refresh, 2026-12-04

The validated v1.1 extraction patch was filtered to keep the seven curated
chunk IDs in the base corpus, then merged: 1,819 existing rows were replaced and
62 were added, taking the corpus from 1,957 to 2,019 predicates. The resulting
mix is 1,881 v1.1, 131 v1.0, and 7 curated rows. Coverage is 2,019/2,163 chunks
(93.3%); 144 chunks remain uncovered and 276 unique v1.1 failure IDs remain.

The engine, B1 and B2 reports were regenerated against this corpus. Headline
metrics were unchanged: engine F1 100.0% (31 findings, 17/17 exact), B1 F1
24.1%, and B2 F1 75.9%. `docs/report/main.pdf` was rebuilt from the updated
report source. A tracked `scripts/exclude_curated_patch.py` now makes the safe
patch preparation reproducible and refuses to overwrite an existing output.
The v1.1 extraction itself was not rerun during this refresh. The 201/201 test
result for the earlier closeout was reported by the project operator; tests were
not rerun for this corpus refresh.
