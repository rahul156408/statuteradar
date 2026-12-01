# Engine evaluation - golden set

Computed 2026-12-01 by `scripts/run_eval.py`, predicates from `data/processed/predicates.jsonl` (1957 rows).

This measures the **reasoning engine** on labelled cases, with extraction held fixed. It is not a claim about end-to-end accuracy over open-ended questions.

## Headline

| split | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all | 17 | 16 | 16 | 15 | 0 | 15 | 0 | 51.6% | 100.0% | 100.0% | 68.1% | 4/17 |
| dev | 10 | 9 | 9 | 9 | 0 | 9 | 0 | 50.0% | 100.0% | 100.0% | 66.7% | 2/10 |
| test | 7 | 7 | 7 | 6 | 0 | 6 | 0 | 53.8% | 100.0% | 100.0% | 70.0% | 2/7 |

Two precisions, because they answer different questions. **precision (all)** counts every finding the cases did not ask for. **precision (labelled axes)** excludes findings on a law pair no case labels at all - for an India profile the DPDP Act's own erasure right against the DPDP Rules floor is a real axis the cases never enumerate (the engine reads s. 12(1)'s own proviso as COMPATIBLE with the floor), so scoring it as an error would measure annotation coverage, not the engine. F1 is computed on the strict number.

Citations matched the labelled provisions on 16/16 of the findings that were found (100.0%).

## Per case

| case | split | expected | found | verdict | notes |
| --- | --- | --- | --- | --- | --- |
| `case_anchor_contact_180d` | dev | 1 | 2 | off | - |
| `case_ccpa_support_90d` | dev | 1 | 2 | off | - |
| `case_traffic_at_floor_365d` | dev | 1 | 2 | off | - |
| `case_health_2555d` | dev | 1 | 2 | off | - |
| `case_india_only_180d` | dev | 1 | 1 | exact | - |
| `case_undeclared_retention` | dev | 0 | 0 | silent | expected silence |
| `case_children_dpdp_vs_ccpa` | dev | 1 | 3 | off | - |
| `case_eu_only_180d` | test | 0 | 0 | silent | expected silence |
| `case_multi_category_mixed` | test | 2 | 4 | off | - |
| `case_boundary_364d` | test | 1 | 2 | off | - |
| `case_children_gdpr_vs_ccpa` | test | 1 | 1 | exact | - |
| `case_financial_30d` | test | 1 | 2 | off | - |
| `case_gdpr_withdrawal_credentials_60d` | dev | 1 | 2 | off | - |
| `case_gdpr_17_3_b_eu_only_150d` | dev | 1 | 2 | off | - |
| `case_ccpa_legal_obligation_150d` | dev | 1 | 2 | off | - |
| `case_gdpr_unlawful_biometric_90d` | test | 1 | 2 | off | - |
| `case_gdpr_logs_floor_r6_1_e_200d` | test | 1 | 2 | off | - |

## Expectations the corpus cannot feed

None - every labelled provision had a usable predicate.

## Findings the engine did not make

None.

## Wrong findings on a labelled axis

None.

## Findings on law pairs no case labels

Not scored as errors, and not silently dropped either: these are findings the engine made on a pair of laws the golden set never enumerates for that case. They are the unmeasured part of the dataset, not evidence of correctness.

- `case_anchor_contact_180d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_ccpa_support_90d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_traffic_at_floor_365d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 6(1)(e)
- `case_health_2555d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_children_dpdp_vs_ccpa`: COMPATIBLE CCPA s. 1798.105(a) vs DPDP Rules 2025, r. 8(3)
- `case_children_dpdp_vs_ccpa`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_multi_category_mixed`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_multi_category_mixed`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_boundary_364d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_financial_30d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_gdpr_withdrawal_credentials_60d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_gdpr_17_3_b_eu_only_150d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_ccpa_legal_obligation_150d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_gdpr_unlawful_biometric_90d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3)
- `case_gdpr_logs_floor_r6_1_e_200d`: COMPATIBLE DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 6(1)(e)

## What this does not measure

- **End-to-end accuracy.** Retrieval is bypassed; the engine is handed the right predicates. A user typing a question also depends on retrieval and extraction.
- **Calibration.** Confidence is a minimum of extraction confidence and an applicability constant; ECE needs more findings than this set has.
- **Inter-annotator agreement.** Single annotator, so no kappa exists and none is reported.
- **Anything outside the two implemented rules.** INDEPENDENT is never emitted, so a silent case is a lack of findings, not a positive assertion of independence.
