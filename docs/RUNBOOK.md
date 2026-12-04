# Runbook - the work that needs a human or a long run

Everything in the repository that can be produced by a script already has been.
This file is the short list of what is left, why each item cannot be closed by
editing code, and the exact command to close it.

Nothing here should be replaced by an estimate. If a step has not been run, the
README says so; this file is how to change that.

| # | Item | Why it is open | Who | Time | Command |
| --- | --- | --- | --- | --- | --- |
| 1 | Remaining extraction coverage | 144/2,163 chunks lack predicates; 276 unique v1.1 failure chunk IDs remain | you, unattended | check current run state first; remaining time is not yet measured | §1 |
| 2 | Cohen's kappa | needs a second human, not a script | a second person | ~90 min | §2 |
| 3 | Field-level extraction F1 (M3) | needs a field-level gold set that does not exist | you + one reviewer | ~4 h | §3 |
| 4 | LaTeX report | written; rebuild after any number changes | you | 2 min | §4 |
| 5 | Cross-encoder reranker (M2, optional) | new dependency, new measurement | you | ~1 day | §5 |
| 6 | Calibration / ECE | no calibrated confidence exists to measure | - | blocked | §6 |
| 7 | Demo video | needs a screen recording, not code | you | ~30 min | `docs/DEMO_SCRIPT.md` |

---

## 1. Remaining v1.1 extraction coverage

The 2026-12-04 continuation produced a validated 1,887-row v1.1 output. Six
curated chunk IDs were excluded before merging, leaving a 1,881-row v1.1 patch.
Merging it replaced 1,819 rows and added 62 to the prior 1,957-row corpus. The
current corpus contains 2,019 rows: 1,881 v1.1, 131 v1.0, and 7 curated. It
covers 2,019 of 2,163 chunks; 144 chunks remain without a predicate, and 276
unique chunk IDs remain in the extraction failure report.

Do not rerun extraction just to refresh scores; the engine and baselines were
rerun on the 2,019-row corpus on 2026-12-04. If more coverage is needed,
`scripts/run_full_extraction.py` can resume cached work, but first check its lock
and output state. The generic `--merge` path replaces rows by `chunk_id`, including
curated rows. Preserve the seven curated records when preparing any later patch;
do not merge the unfiltered full-run file directly over them.

```bash
cd statuteradar-r
source .venv/Scripts/activate          # Python 3.12

# 0. Check the lock, output, model and remaining chunks. Do not proceed if a run is live.
python scripts/run_full_extraction.py --check

# 1. Resume only if you intend to process the remaining failures. This writes to var/.
nohup python scripts/run_full_extraction.py > var/extraction_full.log 2>&1 &
#   (Git Bash: `nohup ... &` survives the terminal closing. To watch it:
#    tail -f var/extraction_full.log)

# 2. If interrupted, rerun the same command after confirming the previous process exited.
python scripts/run_full_extraction.py

# 3. Prepare a patch that excludes curated chunk IDs. The helper refuses to
#    overwrite an existing output and verifies curated rows remain in the base.
python scripts/exclude_curated_patch.py --output var/predicates_v11_full.excl_curated.next.jsonl
#    Dry-run first; inspect counts and confirm all 7 curated rows survive.
python scripts/merge_predicates.py --patch var/predicates_v11_full.excl_curated.next.jsonl --dry-run
#    Only after reviewing the dry-run, merge the prepared patch.
python scripts/merge_predicates.py --patch var/predicates_v11_full.excl_curated.next.jsonl
python scripts/run_eval.py
```

What the driver guarantees, and what it prints at the end:

- **Resume.** Rows already in `var/predicates_v11_full.jsonl` are skipped; each
  success is flushed immediately, so Ctrl-C costs at most one chunk.
- **One run at a time.** `var/extraction.lock` holds a pid and a heartbeat; a
  second launch within five minutes refuses to start (Phase 3 double-count).
- **Validation.** Every row is re-parsed against the frozen schema, re-grounded
  against its chunk text, and counted by law, prompt version and field coverage
  (`numeric`, `exceptions`, `condition_text`, `trigger`). The report lands in
  `var/extraction_v11_full_report.json`.
- **Backup.** `scripts/merge_predicates.py` backs the old file up to
  `var/predicates_backup_<stamp>.jsonl` first. Its generic merge replaces every
  matching `chunk_id`; it does not know which rows are hand-curated, so protect
  those rows in the patch before merging.

After any future merge, refresh all metrics and commit the regenerated snapshots:

```bash
python scripts/run_eval.py
python scripts/run_baseline.py        # needs Ollama
python scripts/run_b2.py              # needs `ollama pull nomic-embed-text`
```

Expect the numbers to move. The committed 100.0% is on 31 labelled findings with
extraction held fixed; a bigger, noisier predicate set is allowed to score worse,
and reporting that is the point of running it.

## 2. Cohen's kappa (needs a second human)

The kit is committed at `data/annotation/sheet.html`; it is blind (no engine
labels visible) and the procedure is `docs/ANNOTATION_KIT.md`.

1. Open `data/annotation/sheet.html` in a browser and send it to a second person
   who has not seen the engine's answers. They label all 15 cases and save
   `labels_<name>.jsonl` from the page (or hand-edit the JSON it exports).
2. Drop that file in `data/annotation/` and run:

```bash
PYTHONPATH=src python scripts/cohen_kappa.py \
  --a data/annotation/annotator_a.jsonl \
  --b data/annotation/labels_<name>.jsonl
```

3. The result is written to `docs/results/kappa.md` (item-level and case-level,
   each with N). Commit it. If the two of you disagree, adjudicate in writing and
   then record `expected`, `annotators`, `adjudicated` and `cohen_kappa` in
   `data/golden/cases.jsonl`; the schema refuses a kappa with fewer than two
   annotators, which is deliberate.

The `--demo` mode prints a synthetic kappa (0.6780 item / 0.3500 case) and says so
in its own output. It is a smoke test of the arithmetic, never a result.

If the save button misbehaves in your browser, the fallback is to copy the table
out of the page and write the JSONL by hand - the format is one object per line
with `case_id`, `item_id`, `label`.

## 3. Field-level extraction F1 (M3)

The MUST item asks for field-level F1 on dev. It cannot be computed from the
current repository because there is no field-level gold set - the 7 curated rows
are hand-fixes, not a sample. It is listed as `n/a` rather than invented.

The smallest honest version, about 4 hours:

1. Sample 40 predicates **by rule, not by eye** (e.g. every 50th row of
   `data/processed/predicates.jsonl`), so the sample can be reproduced.
2. For each, read the chunk text and write the fields you believe are correct -
   `modality`, `action`, `data_category`, and whether a numeric constraint exists
   - into `data/golden/fields.jsonl`, without looking at the engine's row.
3. Score with a small script modelled on `src/statuteradar/eval/scorer.py`:
   per-field accuracy and macro-F1, with N in every number. Commit the gold file,
   the script and `docs/results/field_f1.md`.

Two things to write down with the result: the sample is 40 predicates from one
annotator, and `action` uses a closed vocabulary of 17 values, so a constant
`process_personal_data` predictor is a baseline that must be reported next to it.

## 4. Rebuild the report PDF

`docs/report/main.tex` compiles against the committed numbers. Rebuild after any
result changes:

```bash
cd docs/report
pdflatex -interaction=nonstopmode main.tex
bibtex main
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex
```

The PDF is committed as `docs/report/main.pdf`. `docs/report/.gitignore` keeps the
auxiliary files out of the repository.

## 5. Cross-encoder reranker (M2, optional)

The ablation is dense / BM25 / hybrid because no reranker was ever run; the README
says `partial` instead of implying one. If you want to close it:

```bash
python -m pip install "sentence-transformers>=3"   # ~1.5 GB with torch
```

then add a rerank mode to `scripts/eval_retrieval.py` using
`cross-encoder/ms-marco-MiniLM-L-6-v2`, rerun the 25-query ablation, and write the
fourth row into `docs/results/retrieval_ablation.md`. On 8 GB of RAM, run it alone.

The risk is the reason it was not done here: torch plus chromadb plus a 3B model is
exactly the memory profile the plan's R4 warns about, and a 25-query ablation is
weak evidence for a fourth configuration. Report the interval with the number.

## 6. Calibration / ECE - blocked, not pending

ECE needs a probability and enough findings to bin. The engine's `confidence` is
`min(extraction confidence, applicability constant)`, so it is not a calibrated
probability, and the golden set has 31 findings. Fitting a calibrator on 31 points
and reporting ECE would be worse than reporting nothing.

What would make it possible: an end-to-end run over many profiles' worth of
findings, with a held-out split, and a confidence that is a function of the
retrieval and extraction evidence rather than a constant. Until then the README
says `n/a` and `docs/results/eval.md` says why.

## 7. Troubleshooting the long run

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Ollama is not answering` | server not running | `ollama serve` in another terminal |
| `model 'qwen2.5:3b' is not pulled` | fresh install | `ollama pull qwen2.5:3b` |
| `another extraction looks live` | a previous run is alive, or died <5 min ago | wait, or delete `var/extraction.lock` if the pid is gone |
| progress stalls for minutes | model swapping under memory pressure | close Chrome/other apps; the run resumes where it stopped |
| `refusing to merge` | the output file failed validation | open `var/extraction_v11_full_report.json`; do not merge until it is clean |
| row count lower than chunks | failures are recorded, not faked | read the failure reasons; a second pass retries them for free from the prompt cache |
