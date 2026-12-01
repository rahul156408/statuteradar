# B2 baseline - retrieval similarity, no reasoning

Computed 2026-12-01 by `scripts/run_b2.py`, embeddings `nomic-embed-text` on CPU (768-d, cached in `var/llm_cache/embeddings.json`).

Each candidate pair is the same erase/retain law pair B1 was asked about. B2 sees **only the two provision texts**: it embeds them, takes the cosine, and labels the pair from a threshold. It never reads the declared retention, so it cannot know whether the organisation keeps contact data for 180 days or 365.

## Headline (scored by `eval.scorer`, identical rules for every row)

| system | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| engine | 17 | 16 | 16 | 15 | 0 | 15 | 0 | 51.6% | 100.0% | 100.0% | 68.1% | 4/17 |
| B1 (LLM-only, same pairs) | 17 | 16 | 4 | 23 | 0 | 14 | 12 | 14.8% | 30.8% | 25.0% | 18.6% | 2/17 |
| B2 (retrieval-only, dev threshold) | 17 | 16 | 10 | 17 | 0 | 14 | 6 | 37.0% | 76.9% | 62.5% | 46.5% | 2/17 |

Threshold `0.7015`, conflict when similarity is at or above it - chosen on the 10 dev cases by F1, then applied unchanged to all 17. Dev 46.2%, test 47.1% (test: TP 4, FP 6, FN 3).

### Why no threshold can help: the same law pair gets one verdict

The candidate-pair rule picks one erasure provision and one retention floor per law pair, so a text-only baseline scores the *same two sentences* in every case. Its answer for a law pair is therefore identical for a company keeping contact data 180 days and one keeping it 365 - while the golden set expects opposite labels for exactly that pair. That is not a tuning problem, it is the absence of the variable the question is about.

| law pair | similarity | expected CONFLICT (cases) | expected COMPATIBLE (cases) | B2 says | unavoidable errors |
| --- | --- | --- | --- | --- | --- |
| CCPA vs DPDP_RULES (CCPA s. 1798.105(a) / DPDP Rules 2025, r. 8(3)) | 0.7015 | 2 | 0 | CONFLICT | 0 |
| DPDP_ACT vs DPDP_RULES (DPDP Act 2023, s. 12(1) / DPDP Rules 2025, r. 8(3)) | 0.7872 | 0 | 1 | CONFLICT | 0 |
| GDPR vs DPDP_RULES (GDPR Art. 17(1) / DPDP Rules 2025, r. 8(3)) | 0.7615 | 7 | 2 | CONFLICT | 2 |

**Error floor for any text-only labeler on these labels: 2.** That is the sum, over law pairs, of the minority label's case count: 1 of 3 law pairs is expected to be CONFLICT in some cases and COMPATIBLE in others, and one number per pair cannot be both. B2 actually makes 23 counted errors (FP+FN), so it loses more than the structural floor on top.

The similarities themselves span only 0.086 across every law pair: statute text reads alike whatever it says, which is why the cosine is a blunt instrument even before the missing arithmetic.

### Two conventional checks, for completeness

- **Oracle threshold on the whole set**: `0.7872`, conflict when similarity is low gives F1 **51.2%** (P 40.7%, R 68.8%, TP 11, FP 16, FN 5). Chosen on the evaluation data itself, so it is an upper bound rather than a result. It beats the dev-chosen threshold, i.e. some fitting was involved.
- **Threshold-free**: pair-level AUC of similarity as evidence of conflict is **0.426** over 9 conflict-labelled and 3 compatible-labelled law pairs (14 pairs on axes no case labels, 1 with contradictory labels, both excluded). Near 0.5 means the cosine ranks the two kinds about equally well. It is a weaker argument than the table above: with these counts it only says the signals are not ordered, and the table says why no ordering could work.

### How much does the cutoff matter?
Across 14 candidate thresholds the dev F1 spans 15.4% to 46.2% (range 30.8 points), and the test split scores 47.1% at the dev-chosen threshold. Those thresholds are not 14 independent settings: the whole set contains only 5 distinct similarity values, because the candidate rule hands the same provision pair to every case. Tuning it is therefore picking among a few discrete verdict tables rather than calibrating a continuous score, and the best of them is the ceiling above.

| dev threshold | conflict when | dev F1 | dev P | dev R |
| --- | --- | --- | --- | --- |
| 0.7015 | high | 46.2% | 35.3% | 66.7% |
| 0.7872 | low | 46.2% | 35.3% | 66.7% |
| 0.6796 | high | 38.5% | 29.4% | 55.6% |
| 0.6799 | high | 38.5% | 29.4% | 55.6% |
| 0.7615 | high | 30.8% | 23.5% | 44.4% |

## Per case

| case | split | expected | B2 findings | matched | similarity range |
| --- | --- | --- | --- | --- | --- |
| case_anchor_contact_180d | dev | 1 | 2 | 1 | 0.761-0.787 |
| case_ccpa_support_90d | dev | 1 | 2 | 1 | 0.702-0.787 |
| case_traffic_at_floor_365d | dev | 1 | 2 | 1 | 0.680-0.680 |
| case_health_2555d | dev | 1 | 2 | 0 | 0.761-0.787 |
| case_india_only_180d | dev | 1 | 1 | 0 | 0.787-0.787 |
| case_undeclared_retention | dev | 0 | 0 | 0 | - |
| case_children_dpdp_vs_ccpa | dev | 1 | 2 | 0 | 0.702-0.787 |
| case_eu_only_180d | test | 0 | 0 | 0 | - |
| case_multi_category_mixed | test | 2 | 2 | 1 | 0.761-0.787 |
| case_boundary_364d | test | 1 | 2 | 1 | 0.761-0.787 |
| case_children_gdpr_vs_ccpa | test | 1 | 0 | 0 | - |
| case_financial_30d | test | 1 | 2 | 1 | 0.761-0.787 |
| case_gdpr_withdrawal_credentials_60d | dev | 1 | 2 | 1 | 0.761-0.787 |
| case_gdpr_17_3_b_eu_only_150d | dev | 1 | 2 | 1 | 0.761-0.787 |
| case_ccpa_legal_obligation_150d | dev | 1 | 2 | 1 | 0.702-0.787 |
| case_gdpr_unlawful_biometric_90d | test | 1 | 2 | 1 | 0.761-0.787 |
| case_gdpr_logs_floor_r6_1_e_200d | test | 1 | 2 | 0 | 0.680-0.680 |

## What the numbers say

B2 clears 10 of 16 labelled findings with 17 wrong ones, and gets 2/2 of the no-finding cases right. Its recall comes from answering CONFLICT on almost every pair, which is the majority label here; its precision is what that costs. It does not fail because the embeddings are bad - it fails because the question is about an *order*: 180 days against 365 cannot be read off how alike two sentences sound, and the pairs that matter most are the ones that sound most alike.

For contrast, the engine on the same cases and the same scorer reaches 68.1% F1 with 16 correct findings. The gap between 46.5% and 68.1% is not model quality - it is whether the system represents the retention period at all.

## What this baseline cannot show

- It is not calibrated either: the cosine is not a probability, so no ECE is computable for it, and its `confidence` field is the raw similarity.
- It is not a strawman by input: it receives the exact two provisions the engine compared, chosen by the same candidate-pair rule. A real RAG system would also have retrieval errors on top of this.
- 17 cases is small. Every rate here moves a long way on one case; read the comparison as a direction, which is all the set can support.
