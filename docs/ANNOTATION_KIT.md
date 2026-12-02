# Blind annotation kit and Cohen's kappa

Status: **the flow works end to end; no second human has used it yet.** The kit,
the label files and the kappa script are committed and tested, and the pipeline
is exercised with a synthetic second annotator (`--demo`). Until a real person
labels the worksheet, the project still has one annotator and **no kappa**.

What this exists for: `docs/GOLDEN_GUIDE.md` section 5 asks for a second
annotator and a kappa, but a kappa needs two *files of labels over the same
items*. Handing someone `data/golden/cases.jsonl` cannot produce that - every
line contains the expected label, the rationale, and a case id that sometimes
names the answer (`case_traffic_at_floor_365d`).

---

## 1. The three files

| File | Who gets it | Contains | Does **not** contain |
| --- | --- | --- | --- |
| `data/annotation/sheet.html` | annotator B | profile facts, verbatim provision text, one question per cell | verdicts, rationales, case ids, engine output |
| `data/annotation/sheet.jsonl` | the coordinator | the same data, machine-readable | the same three things |
| `data/annotation/annotator_a.jsonl` | the kappa script | annotator A's committed labels, keyed by item id | - |

The sheet says `Case 01`..`Case 15`, not `case_anchor_contact_180d`: several case
ids are hints, and the annotator should judge the facts. The mapping exists only
in `annotator_a.jsonl`, which is why that file never goes to annotator B.

**Cells.** One cell is (case, data category, two provisions). A case that
declares two retention periods gets two cells on the same law pair, because the
horizon differs - that is the `case_multi_category_mixed` design. A case whose
correct answer is silence is not shown at all: with no cell to judge, the only
thing an annotator could do is invent one.

Current counts, from `scripts/build_annotation_kit.py`:

- 15 labelable cases, 2 cases expect silence and have no cells;
- 31 worksheet cells;
- 27 of annotator A's 31 rows are comparable with the worksheet. The four that
  are not are the multi-category case: `ExpectedFinding` has no `data_category`
  field, so A's two verdicts on one law pair cannot be keyed to the worksheet's
  `contact` and `health` cells. They stay in both files for adjudication and are
  excluded from the metric rather than guessed at.

---

## 2. What the annotator is asked

The worksheet states the method, because a blind annotator still needs the rule
they are applying:

1. **Applicability.** GDPR binds an EU/EEA establishment or users; the DPDP Act
   and Rules bind `IN`; the CCPA binds `US`. Fewer than two laws, no finding.
2. **Shared axis.** Erasure and retention are days; consent ages are years.
3. **Horizon.** The profile's declared retention for that category; undeclared
   means no horizon.
4. **Intersect.** Below the floor → CONFLICT; at or above → COMPATIBLE with the
   margin as the difference; an erasure exception naming "any law for the time
   being in force" absorbs the floor, one limited to "Union or Member State law"
   does not.
5. **Note the numbers.** "180 against 365" is checkable; "incompatible" is not.

Verdicts: `CONFLICT`, `COMPATIBLE`, `INDEPENDENT`, plus `UNSURE`. UNSURE is an
abstention, not a label: it is removed before the kappa arithmetic and reported
as its own count, so "I could not decide" never counts as agreement with another
abstention.

The worksheet saves in the browser as the annotator clicks and exports
`labels_<name>.jsonl` - one JSON object per cell, `{annotator, item_id, alias,
label, notes}`. No server, no network, no dependency.

---

## 3. Running it

Regenerate the kit after any change to `data/golden/cases.jsonl` (item ids are
hashes of the cell, so stale ids silently stop joining):

```bash
cd statuteradar-r
PYTHONPATH=src .venv/Scripts/python scripts/build_annotation_kit.py
```

Send `data/annotation/sheet.html` to the second annotator. Ask them for the
downloaded label file and the note box contents. Then:

```bash
PYTHONPATH=src .venv/Scripts/python scripts/cohen_kappa.py \
    --a data/annotation/annotator_a.jsonl \
    --b data/annotation/labels_annotator_b.jsonl
```

That writes `docs/results/kappa.md` and `kappa.json` and prints both kappas with
their N. `--today YYYY-MM-DD` fixes the report header date.

To prove the pipeline without a second person:

```bash
PYTHONPATH=src .venv/Scripts/python scripts/cohen_kappa.py --demo
```

`--demo` pairs annotator A with a synthetic copy of A's own labels, flipped at
the five cells listed in `DEMO_FLIPS` (`scripts/cohen_kappa.py`): a one-day
rounding error, equality read as conflict, a CCPA pair read as silent, an
abstention, and a flip on a wide margin. It writes `kappa_demo.md`/`.json`, which
say in their first paragraph that they are **not a measurement**. Current demo
result: item kappa 0.6780 on N = 26, case kappa 0.3500 on N = 13 - the arithmetic
the five flips imply.

---

## 4. What the two numbers mean

| Metric | Question | N now |
| --- | --- | --- |
| item verdict | do the two files agree cell by cell? | 26 |
| case has a CONFLICT | does each case contain a conflict at all? | 13 |

Both are printed with N, observed agreement and expected agreement, plus a 3×3
confusion matrix that keeps the direction of each disagreement. 1.0 is perfect,
0 is chance, below 0 is worse than chance. With N = 26 the interval is wide: the
value is a diagnostic, not a reliability claim.

Two honesty rules are enforced in code, not in prose:

- **A constant label is unmeasured.** If both files use one class, p_expected = 1
  and kappa is 0/0; the script reports `None` with the reason, never 1.0.
- **A case with a hole is dropped.** The case-level metric includes a case only
  when both annotators decided every comparable cell; otherwise "no conflict"
  would be an artefact of the missing cell. Those cases are listed in the report.

---

## 5. What this cannot establish

- **Correctness.** Kappa measures whether two people read the same statute the
  same way. The three premises in `docs/GOLDEN_GUIDE.md` section 5 - r. 8(3) is a
  365-day floor, Art. 17(3)(b)'s "Union or Member State law" excludes Indian
  law, and rr. 7/8/10 commence on 2027-05-13 - need a supervisor or lawyer.
- **Axis coverage.** The worksheet lists the axes annotator A already enumerated.
  A law pair nobody labelled is unmeasured here too, exactly as the *unlabelled*
  bucket in `docs/results/eval.md` says. The annotator's note box can record a
  missing axis, but it is not comparable to A's file and is not scored.
- **Stability.** 26 cells and 13 cases is a small sample. A defensible value
  needs roughly 30 cases per class.
- **That the labels were merged.** Kappa alone does not change
  `data/golden/cases.jsonl`. Adjudication does: after disagreements are resolved
  in writing, the adjudicated label goes into `expected`, both names go into
  `annotators`, `adjudicated` becomes true, and only then may `cohen_kappa` be
  set - the schema refuses a kappa with fewer than two names, and that refusal
  is the point.
