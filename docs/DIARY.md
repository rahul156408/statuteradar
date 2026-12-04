# Diary

The plan (`docs/PLAN.md`, section 8) asks for one entry per working day: what was
tried, what broke, what was learned. The detailed version already lives in the
phase logs; this file is the index so a reader can find a day without reading
1,000 lines of log first.

Entries are working days, not commit dates: the first three days were committed
together on 2026-11-30.

| Day | What was tried | What broke, and what it taught | Recorded in |
| --- | --- | --- | --- |
| 2026-11-27 | Froze scope and schemas; began ingestion of four instruments | EUR-Lex answered scripts with a JS challenge; CCPA served 403. Fixed by using the EU Publications Office and one browser-saved CCPA page, both hashed. | `PLAN.md` Phase 1 log, `SOURCES.md` |
| 2026-11-28 | Finished the corpus (2,163 chunks); built the Chroma index and the 25-query ablation | BM25 beat dense retrieval (MRR 0.75 vs 0.49) and hybrid did not improve on BM25. Statute text is identifier-heavy; reported as measured, not tuned away. | `PLAN.md` Phase 2 log, `docs/results/retrieval_ablation.md` |
| 2026-11-29 | Full-corpus predicate extraction with `qwen2.5:3b` | 9.5% failed; more importantly, schema-constrained decoding silently dropped every optional field, so `numeric` and `exceptions` were empty corpus-wide. Prompt v1.1 and a required-fields schema followed. | `PLAN.md` Phase 3 log |
| 2026-11-30 | Deterministic engine, golden set, scorer, both baselines, the API screen, demo docs | The shipped case study turned out COMPATIBLE, not CONFLICT, under the profile's declared retention. Kept the weaker claim rather than borrowing a record-level reading. Dedup and a matcher gap moved F1 6.8% -> 57.1%. | `PLAN.md` Phases 4-9 logs, `docs/results/` |
| 2026-12-01 | Accuracy pass, then annotation pass | Children's consent could not fire (no extracted age) and would have misfired on adult profiles (no gate). 15 findings sat on an unlabelled DPDP Act s. 12(1) axis; adjudicated with the arithmetic written out, engine unchanged, pre-adjudication run archived. | `PLAN.md` Phases 10-11 logs, `docs/results/eval_pre_adjudication_2026-12-01.md` |
| 2026-12-02 | Blind annotation kit and kappa script; release audit | The kit works and the demo kappa runs, but there is still no second human, so no real kappa exists. The audit also found the README claiming a reranker that was never run, and a MUST exit criterion (field-level extraction F1) never measured; both are now stated instead of implied. | `docs/ANNOTATION_KIT.md`, `PLAN.md` Phase 12 log |
| 2026-12-02 (later) | Closing pass: extraction driver, runbook, report skeleton | The 43 h run had no lock and could double-write its failure log; the driver now refuses a second launch and resumes from disk. The report skeleton compiles, which surfaced nothing new because every table already named its source; the human-only items got a runbook instead of a promise. | `scripts/run_full_extraction.py`, `docs/RUNBOOK.md`, `docs/report/main.tex` |
| 2026-12-04 | Merged the validated v1.1 patch and refreshed result snapshots | Excluding curated IDs preserved all 7 hand-reviewed rows. The corpus grew from 1,957 to 2,019 predicates (1,881 v1.1, 131 v1.0, 7 curated), covering 93.3% of chunks. Engine, B1 and B2 headline numbers were unchanged; 144 chunks remain uncovered and 276 v1.1 failures remain. | `data/processed/predicates.jsonl`, `docs/results/`, `docs/RUNBOOK.md` |
| 2026-12-04 (later) | Re-verified the merged corpus instead of trusting the v1.0 validation | `scripts/verify_corpus.py` re-ran the Phase 3 checks over all 2,019 merged rows: 0 schema, grounding, offset, citation or law failures, and 2,019 + 144 = 2,163 still reconciles. The older "1,957/1,957" claim was a statement about a corpus that no longer exists; `PLAN.md` now points at the measured file. Numeric fields remain filled on only the 5 curated rows, so rule 1 still has nothing model-extracted to match. | `docs/results/extraction_validation.md`, `docs/PLAN.md` Phase 3 log |
