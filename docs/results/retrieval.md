# B2 baseline - retrieval similarity, no reasoning

Computed 2026-12-04 by `scripts/run_b2.py`, embeddings `nomic-embed-text` on CPU (768-d, cached in `var/llm_cache/embeddings.json`).

Each candidate pair is the same erase/retain law pair B1 was asked about. B2 sees **only the two provision texts**: it embeds them, takes the cosine, and labels the pair from a threshold. It never reads the declared retention, so it cannot know whether the organisation keeps contact data for 180 days or 365.

## Headline (scored by `eval.scorer`, identical rules for every row)

| system | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| engine | 17 | 31 | 31 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 17/17 |
| B1 (LLM-only, same pairs) | 17 | 31 | 7 | 20 | 0 | 0 | 24 | 25.9% | 25.9% | 22.6% | 24.1% | 4/17 |
| B2 (retrieval-only, dev threshold) | 17 | 31 | 22 | 5 | 0 | 0 | 9 | 81.5% | 81.5% | 71.0% | 75.9% | 11/17 |

Threshold `0.7872`, conflict when similarity is below it - chosen on the 10 dev cases by F1, then applied unchanged to all 17. Dev 74.3%, test 78.3% (test: TP 9, FP 1, FN 4).

### Why no threshold can help: the same law pair gets one verdict

The candidate-pair rule picks one erasure provision and one retention floor per law pair, so a text-only baseline scores the *same two sentences* in every case. Its answer for a law pair is therefore identical for a company keeping contact data 180 days and one keeping it 365 - while the golden set expects opposite labels for exactly that pair. That is not a tuning problem, it is the absence of the variable the question is about.

| law pair | similarity | expected CONFLICT (cases) | expected COMPATIBLE (cases) | B2 says | unavoidable errors |
| --- | --- | --- | --- | --- | --- |
| CCPA vs DPDP_RULES (CCPA s. 1798.105(a) / DPDP Rules 2025, r. 8(3)) | 0.7015 | 2 | 1 | CONFLICT | 1 |
| DPDP_ACT vs DPDP_RULES (DPDP Act 2023, s. 12(1) / DPDP Rules 2025, r. 8(3)) | 0.7872 | 0 | 14 | COMPATIBLE | 0 |
| GDPR vs DPDP_RULES (GDPR Art. 17(1) / DPDP Rules 2025, r. 8(3)) | 0.7615 | 7 | 2 | CONFLICT | 2 |

**Error floor for any text-only labeler on these labels: 3.** That is the sum, over law pairs, of the minority label's case count: 2 of 3 law pairs are expected to be CONFLICT in some cases and COMPATIBLE in others, and one number per pair cannot be both. B2 actually makes 14 counted errors (FP+FN), so it loses more than the structural floor on top.

The similarities themselves span only 0.086 across every law pair: statute text reads alike whatever it says, which is why the cosine is a blunt instrument even before the missing arithmetic.

### Two conventional checks, for completeness

- **Oracle threshold on the whole set**: `0.7872`, conflict when similarity is low gives F1 **75.9%** (P 81.5%, R 71.0%, TP 22, FP 5, FN 9). Chosen on the evaluation data itself, so it is an upper bound rather than a result. The dev-chosen threshold reaches it, so the low score is not a fitting artifact - the ceiling itself is the problem.
- **Threshold-free**: pair-level AUC of similarity as evidence of conflict is **0.239** over 9 conflict-labelled and 17 compatible-labelled law pairs (0 pairs on axes no case labels, 1 with contradictory labels, both excluded). Below 0.5: the ranking points the wrong way. The pairs the labels call compatible are the ones that read most alike, so a cutoff that treats low similarity as conflict works only because most pairs are compatible - it is reading the base rate, not the law. It is a weaker argument than the table above: with these counts it only says the signals are not ordered, and the table says why no ordering could work.

### How much does the cutoff matter?
Across 14 candidate thresholds the dev F1 spans 22.9% to 74.3% (range 51.4 points), and the test split scores 78.3% at the dev-chosen threshold. Those thresholds are not 14 independent settings: the whole set contains only 5 distinct similarity values, because the candidate rule hands the same provision pair to every case. Tuning it is therefore picking among a few discrete verdict tables rather than calibrating a continuous score, and the best of them is the ceiling above.

| dev threshold | conflict when | dev F1 | dev P | dev R |
| --- | --- | --- | --- | --- |
| 0.7872 | low | 74.3% | 76.5% | 72.2% |
| 0.6796 | low | 68.6% | 70.6% | 66.7% |
| 0.7872 | high | 68.6% | 70.6% | 66.7% |
| 0.6799 | low | 62.9% | 64.7% | 61.1% |
| 0.7615 | low | 62.9% | 64.7% | 61.1% |

## Per case

| case | split | expected | B2 findings | matched | similarity range |
| --- | --- | --- | --- | --- | --- |
| case_anchor_contact_180d | dev | 2 | 2 | 2 | 0.761-0.787 |
| case_ccpa_support_90d | dev | 2 | 2 | 2 | 0.702-0.787 |
| case_traffic_at_floor_365d | dev | 2 | 2 | 0 | 0.680-0.680 |
| case_health_2555d | dev | 2 | 2 | 1 | 0.761-0.787 |
| case_india_only_180d | dev | 1 | 1 | 1 | 0.787-0.787 |
| case_undeclared_retention | dev | 0 | 0 | 0 | - |
| case_children_dpdp_vs_ccpa | dev | 3 | 2 | 1 | 0.702-0.787 |
| case_eu_only_180d | test | 0 | 0 | 0 | - |
| case_multi_category_mixed | test | 4 | 2 | 2 | 0.761-0.787 |
| case_boundary_364d | test | 2 | 2 | 2 | 0.761-0.787 |
| case_children_gdpr_vs_ccpa | test | 1 | 0 | 0 | - |
| case_financial_30d | test | 2 | 2 | 2 | 0.761-0.787 |
| case_gdpr_withdrawal_credentials_60d | dev | 2 | 2 | 2 | 0.761-0.787 |
| case_gdpr_17_3_b_eu_only_150d | dev | 2 | 2 | 2 | 0.761-0.787 |
| case_ccpa_legal_obligation_150d | dev | 2 | 2 | 2 | 0.702-0.787 |
| case_gdpr_unlawful_biometric_90d | test | 2 | 2 | 2 | 0.761-0.787 |
| case_gdpr_logs_floor_r6_1_e_200d | test | 2 | 2 | 1 | 0.680-0.680 |

## What the numbers say

B2 clears 22 of 31 labelled findings with 5 wrong ones, and gets 2/2 of the no-finding cases right. Its recall comes from answering CONFLICT on almost every pair, which is the majority label here; its precision is what that costs. It does not fail because the embeddings are bad - it fails because the question is about an *order*: 180 days against 365 cannot be read off how alike two sentences sound, and the pairs that matter most are the ones that sound most alike.

For contrast, the engine on the same cases and the same scorer reaches 100.0% F1 with 31 correct findings. The gap between 75.9% and 100.0% is not model quality - it is whether the system represents the retention period at all.

## What this baseline cannot show

- It is not calibrated either: the cosine is not a probability, so no ECE is computable for it, and its `confidence` field is the raw similarity.
- It is not a strawman by input: it receives the exact two provisions the engine compared, chosen by the same candidate-pair rule. A real RAG system would also have retrieval errors on top of this.
- 17 cases is small. Every rate here moves a long way on one case; read the comparison as a direction, which is all the set can support.
