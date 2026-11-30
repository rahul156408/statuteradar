# Scope contract (frozen 2026-11-27)

Any request that is not in MUST or SHOULD is answered with "out of scope" and a
pointer to this file. The purpose of freezing it on day one is that a two-day
deadline makes scope creep fatal.

## MUST

| # | Item | Done when |
| --- | --- | --- |
| M1 | Ingest GDPR, DPDP Act, DPDP Rules, CCPA into offset-verified chunks | corpus structure test passes |
| M2 | Retrieval: dense + BM25 + RRF + cross-encoder rerank, with a citation header | ablation table in `docs/results/` |
| M3 | Extraction: one provision per call, temperature 0, grounding check, disk cache | field-level F1 reported on the dev split |
| M4 | Deterministic engine with proof traces | unit tests on hand-written predicates pass 100% |
| M5 | **CONFLICT**: erasure vs retention (GDPR Art. 17(1)(a) vs DPDP Rules r. 8(3)) | one finding on the case study with a full trace |
| M6 | **COMPATIBLE** showcase: children's consent (DPDP r. 10 vs CCPA s. 1798.120(c)) | stricter-rule reasoning visible in the trace |
| M7 | Applicability filter (applies / does not apply / uncertain) | every law in a report carries a reason |
| M8 | Report carries the "not legal advice" notice and a limitations list | asserted in a test |
| M9 | Case study: Indian health-tech, EU + US users | one end-to-end run, cached |
| M10 | Structured form only; `Profile` rejects PII | schema test |

## The cross-border question - an honest correction to the brief

The brief lists *cross-border transfer* as a second CONFLICT category. Working
through the statutes, it does not survive as a conflict:

- GDPR Arts. 44-46 require an adequacy decision or appropriate safeguards for an
  EU-to-India transfer.
- DPDP Act s. 16 permits transfer subject to restrictions the Central Government
  may notify (a negative list), not a safeguard requirement.
- CCPA imposes no transfer restriction; it imposes contract terms.

Applying the GDPR mechanism (SCCs) also satisfies India's conditional permission.
That is the definition of **COMPATIBLE**, and forcing it into CONFLICT would be a
fabricated finding - exactly the failure mode this project exists to avoid.

Decision: `cross_border_transfer` stays as a **category in the schema** and in the
UI, and the engine reports whatever the facts support. On the case study it is
expected to report COMPATIBLE with a transfer-safeguards explanation. The
CONFLICT showcase is erasure vs retention, which is defensible on the text.

Keep this paragraph in the report. "We expected a conflict, modelled it, and the
text says otherwise" is a stronger result than a forced label.

## SHOULD

| # | Item | Why it may slip |
| --- | --- | --- |
| S1 | Calibration (ECE, few bins) | needs enough findings to bin; report N honestly |
| S2 | Baseline B1 (LLM-only) comparison | needs extra cached generations |
| S3 | Baseline B2 (embedding similarity only) | a weekend-level job, not a 2-hour job |
| S4 | Evidence/methodology page with ablation + reliability charts | cheapest to cut from the UI |
| S5 | Saved reports in SQLite | JSON files are enough for the demo |

## COULD

- Second reranker for comparison. Multi-language UI. A `--law` filter in search.
  A PDF export with embedded citation appendix. Independently written prompts per
  law to test prompt sensitivity.

## WON'T (stated, not implied)

- SMT / SAT solver, constraint programming, or any solver dependency.
- Knowledge graph, ontology, or a legal-norms formalism.
- Fine-tuning, training, or any gradient step. Pretrained only; "training" in this
  project means indexing.
- Breach notification (GDPR Art. 33 / DPDP r. 7) as a conflict category.
- CPPA regulations, sectoral regulators (RBI, IRDAI, NABH, HIPAA), member-state
  GDPR implementations.
- Firewall, enterprise deployment, runtime enforcement, data-flow discovery.
- Document upload, OCR, free-text policy parsing, or accepting personal data.
- Legal advice. Ever. The notice is not removable by configuration.

## Cut order (when the clock runs out)

1. S4 charts, then S5 SQLite, then S3 B2 baseline.
2. Frontend Evidence page before the wizard or the results screen - the demo
   cannot survive without those two.
3. Reduce corpus scope to the provisions in the three MUST categories, keeping the
   ingestion pipeline general, and say so explicitly in the report.
4. Never cut: M4, M5, M8, M10. Those four are the project's actual contribution.
