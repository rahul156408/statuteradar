# Golden dataset - labelling guide (Phase 4 draft)

Status: **draft**. 17 cases, one annotator (`annotator_a`), no adjudication, no
kappa. Every case is machine-validated by `tests/test_golden_cases.py`; none has
been labelled twice yet. The blind kit and the kappa script are built and
committed (`docs/ANNOTATION_KIT.md`) - what is missing is the second person.

Files:

| File | What it is |
| --- | --- |
| `data/golden/cases.jsonl` | one `GoldenCase` JSON object per line |
| `tests/test_golden_cases.py` | parses every case, enforces the rules below |
| this file | the labelling procedure a second annotator must follow |

The cases are **synthetic profiles**. They contain no personal data, and
`Profile` would reject it if they did.

---

## 1. What the engine can decide - read this before labelling anything

`reason/engine.py` implements exactly two rules:

| Rule | Inputs it needs | Labels it can emit |
| --- | --- | --- |
| `erasure_vs_retention` | one ERASE predicate and one RETAIN predicate with a `retention_days` floor, from **two different laws**, sharing a category that the profile declares a retention period for | CONFLICT, COMPATIBLE |
| `children_consent` | two `min_age_years` numerics from two different laws | COMPATIBLE only |

Consequences that decide what may go in the dataset:

1. **INDEPENDENT is unreachable.** No code path produces it. A case whose
   correct answer is "these provisions do not interact" is recorded as
   `"expected": []` - *expected silence* - and never as an INDEPENDENT finding.
   Phase 8 should report "INDEPENDENT: 0 emitted by design", not 0/0 accuracy.
2. **Silence has three legal causes** and they are not the same thing:
   the law does not apply; the two provisions belong to the same law (the engine
   never pairs a law with itself); or no category in the profile declares a
   retention period, so there is no axis to intersect.
3. **A difference in thresholds is not a conflict** for `children_consent`. Two
   ages always resolve to the stricter one, so the only correct label for that
   rule is COMPATIBLE. An annotator who writes CONFLICT there has misunderstood
   the model, and the adjudication step must say so rather than average it away.
4. **No rule exists** for cross-border transfer, breach notification, notice
   content, DPO appointment, or response deadlines. Do not add cases expecting
   those labels. `SCOPE.md` argues cross-border transfers are COMPATIBLE on the
   text; that is a written argument, not a computed finding, and putting it in
   the golden set would score a rule that does not exist.

---

## 2. How to label one case

Work only from the profile and the two provisions, never from what the engine
would say. Five steps, in order:

1. **Applicability.** Does each law bind the profile? GDPR: EU/EEA establishment
   or users. DPDP Act and Rules: `IN` establishment or users. CCPA: `US`
   establishment or users. If fewer than two laws apply, the case is silent.
2. **Is there a shared axis?** Erasure and retention are both about *days*.
   Ages are both about *years*. If the two provisions measure different things,
   they are silent, not compatible.
3. **Get the horizon.** The necessity horizon is the profile's declared
   retention for that category. Undeclared means no horizon and no finding - it
   does not mean zero days.
4. **Intersect.**
   - horizon `<` floor → **CONFLICT** (no period satisfies both)
   - horizon `>=` floor → **COMPATIBLE**, margin = horizon − floor
   - erasure exception that covers "any other law" → **COMPATIBLE** (the
     erasing duty yields); an exception limited to "Union or Member State law"
     does not cover an Indian floor, so the conflict survives.
   - an exception that does **not name a class of law** (e.g. "comply with a
     legal obligation") does not absorb the floor either. `exception_absorbs_retention`
     looks for a named scope, and a bare legal-obligation clause names none. That
     is a deliberate, arguable rule: an annotator who reads "a legal obligation"
     as covering r. 8(3) will label `case_ccpa_legal_obligation_150d` COMPATIBLE,
     and the disagreement is exactly what adjudication is for.
5. **Write the rationale with the numbers in it.** "180 days against a 365-day
   floor" is checkable by hand; "the laws are incompatible" is not.

The floor is 365 days only because that is what DPDP Rules r. 8(3) says. If a
future extractor changes that number, every expectation in this file whose
rationale mentions 365 must be re-derived - which is why the numbers are written
into the rationales instead of being implied.

---

## 3. Matching rule for evaluation (as implemented in `eval/scorer.py`)

A prediction matches an expectation when all of these hold:

- same `category` (the finding category, i.e. the rule)
- same `label`
- same unordered law pair

Provisions are **scored separately, not used to match**, because the engine
collapses sibling sub-provisions of one article into a single finding (see
"Duplicates" below). The rate of findings that name both labelled provisions is
reported as `citation_exact` / `citation_rate`. A citation counts as named if it
is the finding's own provision *or* one of the siblings the finding records as
collapsed - the engine did name the ground, so pretending otherwise would
overstate a citation defect.

Citations must be written **verbatim as the corpus `citation` field** ("CCPA s.
1798.105(a)", not "Cal. Civ. Code s. 1798.105(a)"; the earlier draft used the
statute's formal name and would never have matched a finding).
`tests/test_golden_cases.py` refuses any citation that is not in
`data/processed/*.chunks.jsonl`.

Score per expectation, then report the buckets separately: **matched**,
**missing** (expected, not emitted), **wrong label** (the law pair was found but
the verdict contradicts the label - a false positive *and* a miss), **duplicate**
(a second finding on an axis that was already matched), **unlabelled** (a finding
on a rule+law pair this case never enumerates) and **spurious** (a finding the
case did not ask for on an axis it does label). Extras are the precision side and
must not be folded into recall.

Two wrinkles, both real:

- **Duplicates - now handled in the engine, not the scorer.** Several GDPR
  Art. 17 sub-provisions are classified ERASE, so the original engine emitted one
  finding per (erasure provision, r. 8(3)) pair: five verdicts identical except
  for which sub-provision they cited. Phase 5.1 dedup reports one finding per
  (floor, data category, erasing law), cites the lowest-numbered sub-provision and
  records the rest as `collapsed: <citation>` in the proof trace. Measured effect:
  precision 3.6% -> 39.4%, recall unchanged at 81.2% (N = 16 expected findings).
- **No data category in `ExpectedFinding`.** `case_multi_category_mixed` needs a
  CONFLICT and a COMPATIBLE on the same law pair and cannot say *which category*
  each refers to; only the label distinguishes them. That is a schema gap, not a
  labelling decision. Fixing it means bumping `SCHEMA_VERSION`, so it stays open.

---

## 4. The cases

| # | Case | Split | Declared retention | Expected | Why it is here |
| --- | --- | --- | --- | --- | --- |
| 1 | `case_anchor_contact_180d` | dev | contact 180 d | CONFLICT (GDPR 17(1)(a) × DPDP r. 8(3)) | the M5 anchor: empty intersection |
| 2 | `case_ccpa_support_90d` | dev | contact 90 d | CONFLICT (CCPA 1798.105(a) × DPDP r. 8(3)) | CCPA isolated by removing the EU |
| 3 | `case_traffic_at_floor_365d` | dev | traffic 365 d | COMPATIBLE, margin 0 | boundary: equality is compatible |
| 4 | `case_health_2555d` | dev | health 2555 d | COMPATIBLE, margin 2190 d | wide margin |
| 5 | `case_india_only_180d` | dev | health 180 d | COMPATIBLE (s. 8(7)(a) × r. 8(3)) | India only: the Act's own "any law" proviso absorbs the Rules' floor |
| 6 | `case_undeclared_retention` | dev | none | silence | no horizon, no finding (input model) |
| 7 | `case_children_dpdp_vs_ccpa` | dev | children 365 d | COMPATIBLE (r. 10(1) × 1798.120(c)) | 18 vs 16: stricter rule wins |
| 8 | `case_eu_only_180d` | test | contact 180 d | silence | EU only, no second law |
| 9 | `case_multi_category_mixed` | test | health 2555 d + contact 180 d | CONFLICT + COMPATIBLE | same provisions, opposite verdicts per category |
| 10 | `case_boundary_364d` | test | contact 364 d | CONFLICT | one day short; pairs with #3 |
| 11 | `case_children_gdpr_vs_ccpa` | test | children 2555 d | COMPATIBLE (GDPR 8(1) × 1798.120(c)) | equal ages, not merely collapsed |
| 12 | `case_financial_30d` | test | financial 30 d | CONFLICT | widest margin (335 d), different category |
| 13 | `case_gdpr_withdrawal_credentials_60d` | dev | credentials 60 d | CONFLICT (17(1)(b) × r. 8(3)) | erasure ground is consent withdrawal, not necessity |
| 14 | `case_gdpr_17_3_b_eu_only_150d` | dev | identity 150 d | CONFLICT (17(1)(a) × r. 8(3)) | the EU-only carve-out is present and does not reach Indian law |
| 15 | `case_ccpa_legal_obligation_150d` | dev | location 150 d | CONFLICT (1798.105(a) × r. 8(3)) | exception names no law; highest adjudication risk |
| 16 | `case_gdpr_unlawful_biometric_90d` | test | biometric 90 d | CONFLICT (17(1)(d) × r. 8(3)) | floor demands keeping unlawfully processed data |
| 17 | `case_gdpr_logs_floor_r6_1_e_200d` | test | traffic 200 d | CONFLICT (17(1)(a) × r. 6(1)(e)) | second floor provision, narrower object, proviso on the retaining side |

Totals: 17 cases (10 dev, 7 test), 16 expected findings - 10 CONFLICT, 6
COMPATIBLE - and 2 cases expecting silence.

Ratio honesty: 10 of 17 cases contain a CONFLICT (59%), i.e. 41% non-conflict,
which is the plan's "about 40% non-conflicts" target. The five added cases are
genetically different in *what makes them conflict*, not in their arithmetic:

| Dimension | Covered by |
| --- | --- |
| erasure ground | necessity (#1), consumer request (#2, #15), withdrawal (#13), unlawful processing (#16) |
| erasing law | GDPR (#1, #13, #14, #16, #17), CCPA (#2, #15) |
| retention floor | r. 8(3) (most), r. 6(1)(e) (#17) |
| exception scope | absent (#1), EU-only named scope (#14), unnamed legal obligation (#15), broad "any law" (#5, resolved COMPATIBLE) |

One thing this set **cannot** do, and should not pretend to: vary the floor's
*number*. The corpus contains exactly one general retention floor - r. 8(3) at
one year - plus the narrower one-year log duty in r. 6(1)(e). Nothing else in
GDPR, the DPDP Act or the CCPA states a numeric minimum retention: CCPA
s. 1798.100(a)(3) and GDPR Art. 5(1)(e) are *ceilings*, the Third Schedule's
three years is an inactivity ceiling under r. 8(1), and s. 8(7)(b) Illustration
II's ten years comes from banking law, not from DPDP. Labelling a 30-, 90- or
730-day floor would mean inventing a provision and then scoring the engine
against the invention.

---

## 5. Two annotators and Cohen's kappa

Kappa is a statistic over a *set* of labels, so it cannot be computed for
individual cases. The rule is:

1. The **whole set** (all 17 cases, since kappa needs the same items on both
   sides and the test labels are only used for agreement, never merged into a
   tuned model) is labelled independently by `annotator_b`, blind to
   `annotator_a`'s answers and blind to the engine output.
2. Disagreements are adjudicated in writing; the adjudicated label goes into
   `expected`, and the pre-adjudication pair is kept in the notes so kappa stays
   reproducible.
3. `cohen_kappa` is set only after that, and only with both names in
   `annotators` - the schema refuses a kappa with fewer than two annotators, and
   that refusal is the point.

**The kit that makes step 1 possible** (`docs/ANNOTATION_KIT.md`):

```bash
PYTHONPATH=src .venv/Scripts/python scripts/build_annotation_kit.py
# send data/annotation/sheet.html to annotator B, get labels_<name>.jsonl back
PYTHONPATH=src .venv/Scripts/python scripts/cohen_kappa.py \
    --a data/annotation/annotator_a.jsonl --b data/annotation/labels_<name>.jsonl
```

The worksheet strips the verdict, the rationale, the case notes and the case id
(several name their answer), and quotes each provision from the ingested corpus.
It covers 15 labelable cases and 31 cells; the two cases that expect silence have
no cell to judge and are not shown. Four of A's 31 rows - the multi-category
case - cannot be keyed to a cell because `ExpectedFinding` has no `data_category`
field, so they are excluded from the metric and kept for adjudication rather than
guessed at.

Report two kappas, both with N: a binary *conflict present / not present* per
case and a cell-by-cell verdict agreement. With the current set that is N = 26
cells and N = 13 cases (a case with an abstention is dropped from the case-level
metric). Both are far too small for a stable kappa; expect a wide interval and
say so. A defensible number needs ~30 cases per class; until then the honest line
is "kappa computed on N = 26, not yet meaningful". `--demo` runs the whole
pipeline against a synthetic copy of A's labels and prints in its own report that
it is not a measurement - useful exactly once, to prove the scripts work.

**Cases most likely to be disagreed on** - double-label these first:

| Case | Disagreement risk |
| --- | --- |
| `case_traffic_at_floor_365d` | margin 0: is equality compatible or a conflict? |
| `case_boundary_364d` | one day below the floor; invites rounding |
| `case_multi_category_mixed` | one case, two verdicts; an annotator may label the case once |
| `case_ccpa_legal_obligation_150d` | does "a legal obligation" include r. 8(3)? |
| `case_gdpr_logs_floor_r6_1_e_200d` | is the log duty a floor at all, or a maximum? |
| `case_undeclared_retention` | silence vs "unknown, so flag it" |
| `case_india_only_180d` | silence vs "the floor is still breached by DPDP" |
| both `children_*` cases | annotators often call any age difference a conflict |

The last row is not a grey area. The project's position is that a difference
which collapses to the stricter rule is COMPATIBLE, and `SCOPE.md`/M6 depend on
it. If `annotator_b` disagrees there, the correct handling is to record the
disagreement and defend the position in the report - not to relabel to reach
agreement.

**What a second annotator cannot validate.** Kappa measures whether two people
read the same statute the same way; it does not make the reading correct. Three
premises here are legal interpretation and need a supervisor or lawyer, not a
peer:

- that r. 8(3) is a *floor* of 365 days rather than a purpose-limited window;
- that Art. 17(3)(b)'s "Union or Member State law" excludes Indian law, which is
  what keeps the anchor a conflict;
- that rr. 7, 8 and 10 commence on 2027-05-13, which is why every rules-based
  finding is reported with `uncertain` applicability and confidence 0.6.

Those three are stated as assumptions in `SCOPE.md` and the engine docstring.
They are not scored by the golden set, and no kappa value should be presented as
if they were.

---

## 6. What is missing from this draft

- 17 cases, not 30-40. Two of them (7, 11) cannot be scored yet: r. 10(1) and
  s. 1798.120(c) do not currently carry a `min_age_years` numeric, and neither
  chunk is in the v1.1 extraction subset. **No erasure case is scorable yet
either** - r. 8(3) only becomes a floor once the v1.1 extraction is merged.
- The test split holds 5 conflict-bearing cases and 1 silence case; the dev
  split holds 5 and 1. Neither is stratified by rule beyond that.
- The broad-exception case (case #5, s. 8(7)'s "any law for the time being in
  force" proviso, committed corpus text) exposed an engine gap that is now
  **fixed**: `exception_absorbs_retention` matched "any other law" and "other
  law for the time being in force" but not the bare "any law for the time being
  in force". The bare phrase is how the DPDP Act qualifies its own erasure right
  in s. 12(1) ("in accordance with any requirement or procedure under any law
  for the time being in force"), so the marker list recognises it, and
  `dpdp_act:s_12_1` is hand-reviewed in `data/curated` with that qualification
  because v1.0 had extracted the right with no exception. The expectation was
  never changed to fit the engine; the engine was changed to read the text. The
  EU-only reading stays narrow, and a test pins it.
- Rationales are one sentence each; they are not yet a lawyer-readable
  annotation record.

---

## 7. How the numbers are reported

`scripts/run_eval.py` writes `docs/results/eval.md` and `eval.json`. The rules it
follows, so a reader can check the arithmetic instead of trusting it:

- **N is always printed.** 17 cases (10 dev, 7 test), 16 expected findings, 2
  cases that expect silence. No ratio appears without its counts.
- **Two precisions.** `precision (all)` counts every finding the cases did not
  ask for. `precision (labelled axes)` excludes findings on a rule+law pair no
  case labels - currently the DPDP Act's own erasure right (s. 12(1)) against the
  DPDP Rules floor, a real conflict for an India profile that the cases never
  enumerate. The exclusion is stated with its count; it is not a repair of the
  engine. F1 uses the strict number.
- **Unlabelled is not "extra".** A finding on an axis nobody labelled is the
  unmeasured part of the dataset. Counting it as an engine error measures
  annotation coverage; counting it as free inflates precision. It is reported as
  its own bucket and counted in the strict precision, which is the only way both
  statements stay true at once.
- **Blocked by input is not a failure.** An expectation whose provision has no
  predicate, or whose predicate lacks the numeric the rule needs, is listed under
  "expectations the corpus cannot feed" with the reason. It still counts as a
  miss - because recall is a property of the system, extraction included - but the
  cause is named so it is not attributed to reasoning.
- **Exact-case rate is the strictest reading.** A case is exact only when every
  expectation is met *and* nothing else is emitted. Extra axes count. It is
  reported as `x/y`, never as a percentage alone.
- **`n/a` means unmeasured.** A zero denominator prints `n/a`, not `0%`.
- **Confidence is not accuracy.** The band on a finding is a minimum of extraction
  confidence and an applicability constant. Nothing in `eval.md` is calibrated,
  and the report says so.
