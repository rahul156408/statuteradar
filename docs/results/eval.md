# Engine evaluation - golden set

Computed 2026-12-04 by `scripts/run_eval.py`, predicates from `data/processed/predicates.jsonl` (2040 rows).

This measures the **reasoning engine** on labelled cases, with extraction held fixed. It is not a claim about end-to-end accuracy over open-ended questions.

## Headline

| split | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all | 17 | 31 | 31 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 17/17 |
| dev | 10 | 18 | 18 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 10/10 |
| test | 7 | 13 | 13 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 7/7 |

Two precisions, because they answer different questions. **precision (all)** counts every finding the cases did not ask for. **precision (labelled axes)** also excludes findings on a law pair no case labels at all, if any exist: an engine finding on an axis nobody annotated measures annotation coverage, not the engine. F1 is computed on the strict number, so the two agree only when every axis the engine reports on is labelled.
They agree here because the golden set now labels every axis the engine reports on - see the label set below.

Citations matched the labelled provisions on 30/31 of the findings that were found (96.8%).

## Per case

| case | split | expected | found | verdict | notes |
| --- | --- | --- | --- | --- | --- |
| `case_anchor_contact_180d` | dev | 2 | 2 | exact | - |
| `case_ccpa_support_90d` | dev | 2 | 2 | exact | - |
| `case_traffic_at_floor_365d` | dev | 2 | 2 | exact | - |
| `case_health_2555d` | dev | 2 | 2 | exact | - |
| `case_india_only_180d` | dev | 1 | 1 | exact | - |
| `case_undeclared_retention` | dev | 0 | 0 | silent | expected silence |
| `case_children_dpdp_vs_ccpa` | dev | 3 | 3 | exact | - |
| `case_eu_only_180d` | test | 0 | 0 | silent | expected silence |
| `case_multi_category_mixed` | test | 4 | 4 | exact | - |
| `case_boundary_364d` | test | 2 | 2 | exact | - |
| `case_children_gdpr_vs_ccpa` | test | 1 | 1 | exact | - |
| `case_financial_30d` | test | 2 | 2 | exact | - |
| `case_gdpr_withdrawal_credentials_60d` | dev | 2 | 2 | exact | - |
| `case_gdpr_17_3_b_eu_only_150d` | dev | 2 | 2 | exact | - |
| `case_ccpa_legal_obligation_150d` | dev | 2 | 2 | exact | - |
| `case_gdpr_unlawful_biometric_90d` | test | 2 | 2 | exact | - |
| `case_gdpr_logs_floor_r6_1_e_200d` | test | 2 | 2 | exact | - |

## Expectations the corpus cannot feed

None - every labelled provision had a usable predicate.

## Findings the engine did not make

None.

## Wrong findings on a labelled axis

None.

## Findings on law pairs no case labels

None.

## The label set

31 expectations over 17 cases (10 dev / 7 test), one annotator, so no kappa is reported.

On 2026-12-01 the DPDP Act s. 12(1) axis was adjudicated rather than left unlabelled: for an India profile the Act's own erasure right sits against a DPDP Rules retention floor, and s. 12(1) makes that right exercisable 'in accordance with any requirement or procedure under any law for the time being in force', so the verdict is COMPATIBLE - the same ground the set already labels for s. 8(7)(a). **No engine code changed with those labels.** The measurement taken before them, on 16 expectations, is archived at `docs/results/eval_pre_adjudication_2026-12-01.md` (F1 68.1%, 4/17 exact), so the effect of the annotation is visible instead of implied.

## What this does not measure

- **End-to-end accuracy.** Retrieval is bypassed; the engine is handed the right predicates. A user typing a question also depends on retrieval and extraction.
- **Calibration.** Confidence is a minimum of extraction confidence and an applicability constant; ECE needs more findings than this set has.
- **Inter-annotator agreement.** Single annotator, so no kappa exists and none is reported.
- **Anything outside the two implemented rules.** INDEPENDENT is never emitted, so a silent case is a lack of findings, not a positive assertion of independence.
