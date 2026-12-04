# B1 baseline - the same cases, no symbolic layer

Computed 2026-12-04 by `scripts/run_baseline.py`, model `qwen2.5:3b` on CPU, temperature 0, one call per case.

Answered 17/17 cases. Predicates on disk: 2019; candidate pairs and provision text are the same ones the engine was given, so the only difference is the reasoning.

## Headline (scored by `eval.scorer`, identical rules for both systems)

| system | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| engine | 17 | 31 | 31 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 17/17 |
| B1 (qwen2.5:3b) | 17 | 31 | 7 | 20 | 0 | 0 | 24 | 25.9% | 25.9% | 22.6% | 24.1% | 4/17 |

Both systems are held to the same two labels. The pilot prompt also offered `INDEPENDENT`; the model answered `INDEPENDENT` on all four pairs of the first two cases, i.e. it declined the question, so the comparison forces the binary the engine uses. That refusal is recorded rather than hidden: it is what a 3B model does with this question when it is allowed to abstain.

## What the numbers say

B1 emitted 27 findings for 31 labelled ones: 7 correct and 20 wrong, of which 0 are findings on an axis no case labels and 20 contradict a labelled one.

It got 2/2 of the cases that expect no finding right, so it never invented a conflict where the statutes require none - the failure mode the symbolic layer exists to prevent.

The engine, scored by the same rules, contradicts no label and misses none: its errors are zero here, while B1 both contradicts labels and misses them. That is the distinction that matters - a finding nobody expected is a question, a verdict that contradicts a labelled one is a wrong answer.

## Per case

| case | split | expected | B1 findings | matched | missing |
| --- | --- | --- | --- | --- | --- |
| case_anchor_contact_180d | dev | 2 | 2 | 0 | 2 |
| case_ccpa_support_90d | dev | 2 | 2 | 2 | 0 |
| case_traffic_at_floor_365d | dev | 2 | 2 | 1 | 1 |
| case_health_2555d | dev | 2 | 2 | 1 | 1 |
| case_india_only_180d | dev | 1 | 1 | 0 | 1 |
| case_undeclared_retention | dev | 0 | 0 | 0 | 0 |
| case_children_dpdp_vs_ccpa | dev | 3 | 2 | 1 | 2 |
| case_eu_only_180d | test | 0 | 0 | 0 | 0 |
| case_multi_category_mixed | test | 4 | 2 | 0 | 4 |
| case_boundary_364d | test | 2 | 2 | 0 | 2 |
| case_children_gdpr_vs_ccpa | test | 1 | 0 | 0 | 1 |
| case_financial_30d | test | 2 | 2 | 0 | 2 |
| case_gdpr_withdrawal_credentials_60d | dev | 2 | 2 | 0 | 2 |
| case_gdpr_17_3_b_eu_only_150d | dev | 2 | 2 | 0 | 2 |
| case_ccpa_legal_obligation_150d | dev | 2 | 2 | 2 | 0 |
| case_gdpr_unlawful_biometric_90d | test | 2 | 2 | 0 | 2 |
| case_gdpr_logs_floor_r6_1_e_200d | test | 2 | 2 | 0 | 2 |

## What this baseline cannot show

- It is not calibrated. The model was told to give one label per pair and nothing confidence-like, so no ECE is computable for it either.
- It is not a strawman by construction: it receives the exact provision text and the exact declared retention values, which is more than a user would normally hand a model, so if the symbolic layer wins here it wins on reasoning rather than on input.
- Citation agreement is not reported for B1: it is asked to answer by pair key, and echoing citations would test obedience rather than evidence.
