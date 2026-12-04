# Field-level extraction F1 (M3) - sample

Computed by `scripts/field_f1.py` from `data/golden/fields.jsonl` (40 provisions sampled every 50th row of `data/processed/predicates.jsonl`) against `data/processed/predicates.jsonl`.

**This is a sample, not a full measurement.** N = 40 predicates, one annotator, no second reviewer, no inter-annotator agreement. It is reported so M3 reads a number instead of `n/a`; it is not a claim that extraction is solved. The 7 curated rows are hand-fixes and are not part of this sample.

Scored 40 of 40 gold rows (0 had no engine predicate; 0 had more than one engine predicate and the first was used).

## Headline (engine vs. human gold)

| field | N | accuracy | macro-F1 |
| --- | --- | --- | --- |
| modality | 40 | 50.0% | 42.6% |
| action | 40 | 50.0% | 43.7% |
| data_category | 40 | 100.0% | 100.0% |
| has_numeric | 40 | 95.0% | 48.7% |

## Per-class detail

### modality

| class | TP | FP | FN | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| MAY | 8 | 3 | 11 | 72.7% | 42.1% | 53.3% |
| MUST | 11 | 11 | 6 | 50.0% | 64.7% | 56.4% |
| MUST_NOT | 1 | 6 | 3 | 14.3% | 25.0% | 18.2% |

### action

| class | TP | FP | FN | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| appoint_dpo | 0 | 0 | 2 | 0.0% | 0.0% | 0.0% |
| collect_personal_data | 0 | 3 | 0 | 0.0% | 0.0% | 0.0% |
| conduct_impact_assessment | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| establish_legal_basis | 0 | 2 | 1 | 0.0% | 0.0% | 0.0% |
| obtain_consent | 0 | 1 | 0 | 0.0% | 0.0% | 0.0% |
| process_personal_data | 4 | 4 | 5 | 50.0% | 44.4% | 47.1% |
| provide_notice | 1 | 2 | 0 | 33.3% | 100.0% | 50.0% |
| respond_to_data_principal_request | 1 | 4 | 2 | 20.0% | 33.3% | 25.0% |
| retain_personal_data | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| transfer_personal_data_cross_border | 2 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| unclassified | 10 | 4 | 10 | 71.4% | 50.0% | 58.8% |

### data_category

| class | TP | FP | FN | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| any_personal_data | 39 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| biometric | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |

### has_numeric

| class | TP | FP | FN | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| False | 38 | 2 | 0 | 95.0% | 100.0% | 97.4% |
| True | 0 | 0 | 2 | 0.0% | 0.0% | 0.0% |

## Baseline: constant `process_personal_data` predictor (action only)

Because `action` uses a closed vocabulary of 17 values, a predictor that always emits `process_personal_data` is the trivial baseline and must be reported next to the engine.

| predictor | N | accuracy | macro-F1 |
| --- | --- | --- | --- |
| constant `process_personal_data` | 40 | 22.5% | 4.1% |

## Majority-class baseline (per field, for context)

| field | majority class | N | accuracy | macro-F1 |
| --- | --- | --- | --- | --- |
| modality | MAY | 40 | 47.5% | 21.5% |
| action | unclassified | 40 | 50.0% | 7.4% |
| data_category | any_personal_data | 40 | 97.5% | 49.4% |
| has_numeric | False | 40 | 95.0% | 48.7% |

## What this does not measure

- Full-corpus extraction quality: 40 of 2,019 predicates (2.0%), sampled every 50th row so the sample is reproducible rather than hand-picked.
- Inter-annotator agreement: single annotator, no kappa.
- Fields outside the four above (actor, object_text, trigger, exceptions, numeric value/op, evidence grounding) - those are out of scope for this sample.
- End-to-end accuracy: retrieval is bypassed and the scorer reads the extracted predicate directly.
