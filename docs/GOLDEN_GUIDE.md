# Golden dataset - labelling guide (Phase 4 draft)

Status: **draft**. 12 cases, one annotator (`annotator_a`), no adjudication, no
kappa. Every case is machine-validated by `tests/test_golden_cases.py`; none has
been labelled twice yet.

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
5. **Write the rationale with the numbers in it.** "180 days against a 365-day
   floor" is checkable by hand; "the laws are incompatible" is not.

The floor is 365 days only because that is what DPDP Rules r. 8(3) says. If a
future extractor changes that number, every expectation in this file whose
rationale mentions 365 must be re-derived - which is why the numbers are written
into the rationales instead of being implied.

---

## 3. Matching rule for evaluation

A prediction matches an expectation when all of these hold:

- same `label`
- same unordered law pair
- same provision citations (normalised: "GDPR Art. 17(1)(a)" == "GDPR Art. 17(1)(a)")
- same `category` (finding category, i.e. the rule)

Score per expectation, then report three numbers separately: **matched**,
**missing** (expected, not emitted) and **extra** (emitted, not expected).
Extras are the precision side and must not be folded into recall.

Two known wrinkles, both real and both to be reported rather than hidden:

- **Duplicates.** Several GDPR Art. 17 sub-provisions are classified ERASE, so
  the engine emits one finding per (erase provision, r. 8(3)) pair. The golden
  set names the canonical provision only; the duplicates are counted in
  `docs/results/` as a duplicate rate. A dedup step (one finding per category
  and law pair) is a Phase 5.1 candidate.
- **No data category in `ExpectedFinding`.** `case_multi_category_mixed` needs a
  CONFLICT and a COMPATIBLE on the same law pair and cannot say *which category*
  each refers to; only the label distinguishes them. That is a schema gap, not a
  labelling decision. Fixing it means bumping `SCHEMA_VERSION`, so it is the
  user's call, not a silent edit.

---

## 4. The cases

| # | Case | Split | Declared retention | Expected | Why it is here |
| --- | --- | --- | --- | --- | --- |
| 1 | `case_anchor_contact_180d` | dev | contact 180 d | CONFLICT (GDPR 17(1)(a) × DPDP r. 8(3)) | the M5 anchor: empty intersection |
| 2 | `case_ccpa_support_90d` | dev | contact 90 d | CONFLICT (CCPA 1798.105(a) × DPDP r. 8(3)) | CCPA isolated by removing the EU |
| 3 | `case_traffic_at_floor_365d` | dev | traffic 365 d | COMPATIBLE, margin 0 | boundary: equality is compatible |
| 4 | `case_health_2555d` | dev | health 2555 d | COMPATIBLE, margin 2190 d | wide margin |
| 5 | `case_india_only_180d` | dev | health 180 d | silence | applicability gate: only one law applies |
| 6 | `case_undeclared_retention` | dev | none | silence | no horizon, no finding (input model) |
| 7 | `case_children_dpdp_vs_ccpa` | dev | children 365 d | COMPATIBLE (r. 10(1) × 1798.120(c)) | 18 vs 16: stricter rule wins |
| 8 | `case_eu_only_180d` | test | contact 180 d | silence | EU only, no second law |
| 9 | `case_multi_category_mixed` | test | health 2555 d + contact 180 d | CONFLICT + COMPATIBLE | same provisions, opposite verdicts per category |
| 10 | `case_boundary_364d` | test | contact 364 d | CONFLICT | one day short; pairs with #3 |
| 11 | `case_children_gdpr_vs_ccpa` | test | children 2555 d | COMPATIBLE (GDPR 8(1) × 1798.120(c)) | equal ages, not merely collapsed |
| 12 | `case_financial_30d` | test | financial 30 d | CONFLICT | widest margin (335 d), different category |

Totals: 12 cases (7 dev, 5 test), 10 expected findings - 5 CONFLICT, 5 COMPATIBLE
- and 3 cases expecting silence.

Ratio honesty: 5 of 12 cases contain a CONFLICT (42%). The plan's target was
about 40% *non*-conflicts, so this starter set is inverted. It was not padded
with near-duplicate conflicts, because five more variations of "180 < 365" add
rows, not information. Phase 4's full build needs roughly five genuinely
different conflict cases (different laws, different exception scope, a floor
with a different number) before the split is used for reporting.

---

## 5. Two annotators and Cohen's kappa

Kappa is a statistic over a *set* of labels, so it cannot be computed for
individual cases. The rule is:

1. The **whole dev split** (cases 1-7, 10 expected findings) is labelled
   independently by `annotator_b`, blind to `annotator_a`'s answers and blind to
   the engine output.
2. Disagreements are adjudicated in writing; the adjudicated label goes into
   `expected`, and the pre-adjudication pair is kept in the notes so kappa stays
   reproducible.
3. `cohen_kappa` is set only after that, and only with both names in
   `annotators` - the schema refuses a kappa with fewer than two annotators, and
   that refusal is the point.

Report two kappas, both with N: a binary *conflict present / not present* per
case (N = 7 for the dev split) and a per-expectation label agreement (N = 10).
N = 7 is far too small for a stable kappa; expect a wide interval and say so.
A defensible number needs ~30 cases; until then the honest line is "kappa
computed on N = 7, not yet meaningful".

**Cases most likely to be disagreed on** - double-label these first:

| Case | Disagreement risk |
| --- | --- |
| `case_traffic_at_floor_365d` | margin 0: is equality compatible or a conflict? |
| `case_boundary_364d` | one day below the floor; invites rounding |
| `case_multi_category_mixed` | one case, two verdicts; an annotator may label the case once |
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

- 12 cases, not 30-40. Two of them (7, 11) cannot be scored yet: r. 10(1) and
  s. 1798.120(c) do not currently carry a `min_age_years` numeric, and neither
  chunk is in the v1.1 extraction subset.
- No dev/test stratification by rule; the test split has 4 conflict-bearing and
  1 silence case.
- No case exercises a *broad* erasure exception ("any other law") against a
  retention floor, so the COMPATIBLE-by-exception path has engine unit tests but
  no golden case. Needs a provision whose extracted exception text is that broad
  - none is committed yet, and inventing one from a fixture would score the
  engine against itself.
- Rationales are one sentence each; they are not yet a lawyer-readable
  annotation record.
