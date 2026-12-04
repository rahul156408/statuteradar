# Slide and report outline - StatuteRadar

Ten slides, six minutes. Each slide carries one number and that number's source.
A slide with no number is a slide that could have been an email; a slide with a
number that has no source is a reason to lose the room.

Nothing on these slides is estimated. If a figure is missing it says `n/a` and why.

---

## Slide 1 - Title

**StatuteRadar** - finding regulatory conflicts between data-protection statutes

- Neuro-symbolic: a model reads the statutes once, offline; a constraint solver answers.
- 3 jurisdictions: GDPR, DPDP Act 2023 + DPDP Rules 2025, CCPA/CPRA.
- Decision support, not legal advice. No personal data in, ever.

Number on the slide: none. The title slide earns attention with the question, not a metric.
Speaker note: state the boundary (not legal advice, offline, structured form only) before
anyone has to ask. Source for the scope boundary: `docs/SCOPE.md`.

## Slide 2 - The question

**Two statutes, one retention number, two answers**

- GDPR Art. 17(1): erasure on request.
- DPDP Rules 2025, r. 8(3): retain for at least 365 days.
- A company keeping contact data 180 days cannot satisfy both. Is the interval empty?

Number: 180 vs 365 - a property of the demo profile, not a measurement. Label it as such
on the slide ("the profile used in the demo").
Speaker note: retrieval finds both sentences in a second; the hard part is the arithmetic
on a number that is not in either statute.

## Slide 3 - Why a model is not enough

**Asked to judge the same pairs, a 3B model gets F1 24.1%**

- Same cases, same candidate pairs, same scorer as the engine.
- 7 correct findings out of 27 emitted; 20 contradict a label.
- Offered the option to abstain, it answered INDEPENDENT on all four pairs of the pilot cases.

Number: **F1 24.1%** (P 25.9%, R 22.6%), N = 17 cases / 31 labelled findings, dev 10 / test 7.
Source: `docs/results/baseline.md`.
Speaker note: this is not a strawman - the model got the exact provision text and the exact
declared retention, which is more than a user would hand it.

## Slide 4 - Architecture

**Extraction happens once, offline; the answer is deterministic**

- Parse -> chunk -> retrieve (dense + BM25 + RRF) -> extract predicates -> apply -> intersect -> proof.
- 2,019 predicates on disk (1,881 v1.1, 131 v1.0, 7 curated); 144 of 2,163 chunks still have no predicate.
- Every finding carries both citations, both verbatim quotes, and the arithmetic step.

Number: **2,019 predicates** (`docs/results/eval.md`); retrieval quality **MRR 0.751 bm25 /
0.722 hybrid / 0.488 dense at N = 25 queries** (`docs/results/retrieval_ablation.md`).
Speaker note: the ablation is also a negative result - bm25's and hybrid's MRR intervals
overlap (0.595-0.892 and 0.574-0.864), so no "hybrid wins" claim is made.

## Slide 5 - The two rules

**Only what can be decided exactly is decided**

- Rule 1: erasure duty vs retention floor, on the same data category, with a declared retention.
- Rule 2: the same comparison when the retention is undeclared -> silence, not a guess.
- The modelling assumption: an erasure duty obliges deletion by the end of the necessity
  horizon; where a second law requires retention, only the exception decides.

Number: **2 rules**, 31 labelled findings - the rules are deliberately few, and INDEPENDENT
is never emitted (`docs/results/eval.md`, "What this does not measure").
Speaker note: this is the slide to argue with. A different reading of Art. 17(3) changes
the verdicts; say so before someone else says it.

## Slide 6 - Results

**On 17 labelled cases, with extraction held fixed**

| system | P (all) | P (labelled axes) | R | F1 | exact |
| --- | --- | --- | --- | --- | --- |
| engine | 100.0% | 100.0% | 100.0% | 100.0% | 17/17 |
| retrieval-only (B2) | 81.5% | 81.5% | 71.0% | 75.9% | 11/17 |
| LLM-only (B1) | 25.9% | 25.9% | 22.6% | 24.1% | 4/17 |

Number: the table, with **N = 17 (10 dev / 7 test) and 31 labelled findings**; B2's per-pair
scores cover **9 conflict-labelled and 17 compatible-labelled law pairs**.
Sources: `docs/results/eval.md`, `docs/results/retrieval.md`, `docs/results/baseline.md`.
Speaker note: say out loud that 15 of the 31 labels were adjudicated on 2026-12-01 with the
engine unchanged, and that the pre-adjudication run is archived at 51.6% strict precision and
68.1% F1. The honest headline is "it agrees with every label I wrote", not "it is 100% right".

## Slide 7 - What the errors are

**There are none left in the labelled set - which is the limit of the set, not of the tool**

- 0 wrong findings, 0 missed findings, 0 duplicates, 0 blocked expectations.
- 31/31 found findings cite the labelled provision (100.0%).
- The 15 findings that used to sit on an unlabelled axis are now labelled: DPDP Act
  s. 12(1) against a DPDP Rules floor is COMPATIBLE, because s. 12(1)'s own proviso
  yields to "any law for the time being in force".

Numbers: **0**, **0**, **31/31**, **15**, N = 31. Source: `docs/results/eval.md`.
Speaker note: this slide is a confession, not a trophy. A 17-case set that a single annotator
finished against the engine cannot prove the engine right; it can only show it is consistent
with every expectation, which is what a reviewer should ask it to do.

## Slide 8 - Why no text-only system can pass this

**One verdict per law pair cannot answer two different companies**

- The candidate rule gives the same two sentences to every case.
- Golden set labels GDPR vs DPDP Rules CONFLICT in 7 cases, COMPATIBLE in 2.
- Structural floor: 3 errors, before any score. B2 actually makes 14 (FP+FN).

Numbers: **error floor 3**, **14 counted errors**, **AUC 0.239** (9 conflict / 17 compatible
pairs), **oracle threshold 75.9% F1** - the best any cutoff can do when fitted on the
evaluation data. Source: `docs/results/retrieval.md`.
Speaker note: this is the slide that survives a hostile question, because it is a proof
about the information available, not a comparison of scores.

## Slide 9 - What is not measured

**Every gap is named, and none of them is in a number quoted today**

- Kappa: not computed - single annotator (`n/a`).
- ECE: not computable - the confidence is a minimum, not a probability (`n/a`).
- Full-corpus extraction: partial; end-to-end accuracy on open questions: not measured.

Number: none, deliberately. Sources: `docs/results/eval.md` ("What this does not measure"),
`docs/results/baseline.md` ("What this baseline cannot show"), `docs/PLAN.md`.
Speaker note: say "n/a" out loud. An empty cell with a reason reads as rigour; a plausible
number reads as a bluff once one question is asked.

## Slide 10 - The claim

**A small, exact layer beats a general one on the part that is arithmetic**

- F1 100.0% against 24.1% for the same model asked directly, and 75.9% for embedding similarity.
- B2's 75.9% is base rate: its cosine ranks compatible pairs as the most similar (AUC 0.239).
- Never asserts a conflict where the statutes require none (2/2 silent cases).
- Next: second annotator for kappa, independent review of the 15 adjudicated labels, calibrated confidence.

Numbers: 100.0 / 24.1 / 75.9, 2/2 - all on slide 6's sources.
Speaker note: close on the mechanism, not the metric: the engine wins because it carries the
retention period into the comparison, and neither baseline can.

---

## If this becomes a written report

Same order, same numbers, one section per slide group; the report adds what a talk cuts.

| section | content | slides |
| --- | --- | --- |
| Abstract | the claim on slide 10, with N and the three F1 values | 10 |
| 1 Introduction | the 180/365 case, the research question, contributions | 1-2 |
| 2 Scope | jurisdictions, the two rules, what is excluded and why (`docs/SCOPE.md`) | 5 |
| 3 Method | corpus and hashing (`SOURCES.md`), chunking, retrieval, extraction, applicability, engine, proof trace | 4-5 |
| 4 Evaluation | golden set construction (`docs/GOLDEN_GUIDE.md`), scorer, dev/test split, three systems, per-case tables | 6-7 |
| 5 Baselines and the structural argument | B1 and B2 protocols, threshold discipline, error floor, AUC, oracle ceiling | 3, 8 |
| 6 Limitations and threats to validity | the slide-9 list in prose, plus annotation coverage as the main threat | 9 |
| 7 Conclusion and future work | the narrow claim, then the four named gaps | 10 |
| References | the four statutes with snapshot dates (`SOURCES.md`), plus the retrieval and calibration literature the method relies on | - |

Two rules for the write-up, to keep it consistent with the talk:

1. Any number in the report that is not in `docs/results/` must be either `n/a` with a
   reason, or marked *planned* - the README already states this as the project's rule.
2. Tables are copied from the results files, not retyped. If a number changes, the file
   changes and the report is regenerated; a hand-typed table drifts within one revision.
