# Runbook - the work that needs a human or a long run

Everything in the repository that can be produced by a script already has been.
This file is the short list of what is left, why each item cannot be closed by
editing code, and the exact command to close it.

Nothing here should be replaced by an estimate. If a step has not been run, the
README says so; this file is how to change that.

| # | Item | Why it is open | Who | Time | Command |
| --- | --- | --- | --- | --- | --- |
| 1 | Full-corpus v1.1 extraction | 2,163 chunks on CPU, ~31-40 s each | you, unattended | ~21-43 h | §1 |
| 2 | Cohen's kappa | needs a second human, not a script | a second person | ~90 min | §2 |
| 3 | Field-level extraction F1 (M3) | needs a field-level gold set that does not exist | you + one reviewer | ~4 h | §3 |
| 4 | LaTeX report | written; rebuild after any number changes | you | 2 min | §4 |
| 5 | Cross-encoder reranker (M2, optional) | new dependency, new measurement | you | ~1 day | §5 |
| 6 | Calibration / ECE | no calibrated confidence exists to measure | - | blocked | §6 |
| 7 | Demo video | needs a screen recording, not code | you | ~30 min | `docs/DEMO_SCRIPT.md` |

---

## 1. Full-corpus v1.1 extraction

The Phase 3 log records a 43 h hand-run that double-wrote its failure log and had
no way to tell a live process from a dead one. `scripts/run_full_extraction.py`
fixes both and is the only command you need.

```bash
cd statuteradar-r
source .venv/Scripts/activate          # Python 3.12

# 0. is the machine ready? (Ollama up, model pulled, how many chunks remain)
python scripts/run_full_extraction.py --check

# 1. the long run. Writes var/predicates_v11_full.jsonl; never touches the corpus.
nohup python scripts/run_full_extraction.py > var/extraction_full.log 2>&1 &
#   (Git Bash: `nohup ... &` survives the terminal closing. To watch it:
#    tail -f var/extraction_full.log)

# 2. if it stops for any reason, run the same command again: it resumes.
python scripts/run_full_extraction.py

# 3. validate + merge into the committed corpus + re-score the golden set
python scripts/run_full_extraction.py --merge --eval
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
- **No silent corpus change.** The merge goes through `scripts/merge_predicates.py`,
  which backs the old file up to `var/predicates_backup_<stamp>.jsonl` first.

After the merge, `docs/results/eval.md`, `baseline.md` and `retrieval.md` are stale
until re-run. Re-run them and commit the regenerated files:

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
