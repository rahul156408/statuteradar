# Inter-annotator agreement (pipeline check)

**Not a measurement.** This run pairs annotator A with a synthetic copy of annotator A's own labels, flipped at five documented cells (`DEMO_FLIPS` in `scripts/cohen_kappa.py`). It exists to prove the kit and the metric work end to end on the existing 17 cases. The project still has one human annotator, so no agreement between two people has been measured and none should be quoted from this file.

## Headline

| metric | N | agreed | p(observed) | p(expected) | kappa |
| --- | --- | --- | --- | --- | --- |
| item verdict (3 classes) | 26 | 22 | 84.6% | 52.2% | 0.6780 |
| case has a CONFLICT (binary) | 13 | 9 | 69.2% | 52.7% | 0.3500 |

A kappa of 1.0 is perfect agreement, 0 is chance-level, below 0 is worse than chance. With this N the interval is wide; the value is a diagnostic, not a reliability claim.

## Item confusion matrix

Rows are annotator A, columns annotator B.

| A \\ B | CONFLICT | COMPATIBLE | INDEPENDENT | A total |
| --- | --- | --- | --- | --- |
| **CONFLICT** | 7 | 1 | 1 | 9 |
| **COMPATIBLE** | 2 | 15 | 0 | 17 |
| **INDEPENDENT** | 0 | 0 | 0 | 0 |
| **B total** | 9 | 16 | 1 | 26 |

## Coverage

- annotator A: 31 rows over 15 cases
- annotator B: 27 rows over 14 cases
- matched on item id: 27
- excluded as not comparable (no data category in `ExpectedFinding`): 4

UNSURE cells removed before the arithmetic: 1. They are also why the case-level N can be smaller than the item N: a case with an abstention has no decidable 'contains a conflict' value.

Cases left out of the case-level metric because a cell is unlabelled or UNSURE (1): `case_gdpr_withdrawal_credentials_60d`

## Where the files disagree

| case | cell | A | B | B's note |
| --- | --- | --- | --- | --- |
| `case_ccpa_support_90d` | CCPA s. 1798.105(a) vs DPDP Rules 2025, r. 8(3) (contact) | CONFLICT | INDEPENDENT | synthetic flip for the pipeline check |
| `case_traffic_at_floor_365d` | GDPR Art. 17(1)(a) vs DPDP Rules 2025, r. 8(3) (traffic_data) | COMPATIBLE | CONFLICT | synthetic flip for the pipeline check |
| `case_health_2555d` | DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3) (health) | COMPATIBLE | CONFLICT | synthetic flip for the pipeline check |
| `case_boundary_364d` | GDPR Art. 17(1)(a) vs DPDP Rules 2025, r. 8(3) (contact) | CONFLICT | COMPATIBLE | synthetic flip for the pipeline check |
| `case_gdpr_withdrawal_credentials_60d` | DPDP Act 2023, s. 12(1) vs DPDP Rules 2025, r. 8(3) (credentials) | COMPATIBLE | UNSURE | synthetic flip for the pipeline check |

## What this does not measure

- **Correctness.** Two annotators can share a misreading. The three premises in `docs/GOLDEN_GUIDE.md` section 5 (the floor reading, the EU-only carve-out, the Rules' commencement date) need a supervisor or lawyer, not a peer.
- **Axis coverage.** The worksheet lists the axes annotator A already enumerated, so a law pair nobody labelled is still unmeasured - the same gap `docs/results/eval.md` reports as *unlabelled*.
- **Stability.** 26 comparable cells and 13 comparable cases is a small sample; treat the value as a direction, not a grade.
