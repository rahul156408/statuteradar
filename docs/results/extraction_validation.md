# Corpus verification - merged predicate corpus

Computed 2026-12-06 by `scripts/verify_corpus.py` over `data/processed/predicates.jsonl` (2040 rows) and `data/processed/chunks.jsonl` (2163 chunks).

Read-only: no extraction was run and no predicate row was edited. These are the Phase 3 checks (schema, evidence substring, offsets) re-applied to the corpus as merged, which mixes prompt versions. A check that could not be evaluated is counted as *not evaluated*, never as a pass.

## Headline

**0 failing checks** across 2040 rows and 2163 chunks.

| check | rows checked | failed |
| --- | --- | --- |
| chunk rows parse and hash | 2163 | 0 |
| parses as Predicate | 2040 | 0 |
| predicate_id unique | 2040 | 0 |
| chunk_id resolves | 2040 | 0 |
| law matches chunk | 2040 | 0 |
| citation matches chunk | 2040 | 0 |
| evidence quote is a substring | 2040 | 0 |
| stored offsets land on the quote | 2040 | 0 |

Notes on each check:

- **chunk rows parse and hash** - sha256 of text must match.
- **parses as Predicate** - frozen schema, extra keys forbidden.
- **predicate_id unique** - one id cannot name two rows.
- **chunk_id resolves** - the cited chunk must exist.
- **law matches chunk** - predicate law == chunk law.
- **citation matches chunk** - predicate citation == chunk citation.
- **evidence quote is a substring** - grounding.ground(), exact.
- **stored offsets land on the quote** - recomputed by us, not the model.

## Failures

None. Every row that parsed also resolved to an existing chunk, agreed with that chunk's law and citation, carried an evidence quote that is a literal substring of the chunk text, and stored offsets pointing at that quote.

## Composition

| prompt version | rows |
| --- | --- |
| curated-v1 | 7 |
| v1.0 | 131 |
| v1.1 | 1902 |

| law | rows |
| --- | --- |
| CCPA | 522 |
| DPDP_ACT | 268 |
| DPDP_RULES | 165 |
| GDPR | 1085 |

| model | rows |
| --- | --- |
| `manual:curated` | 7 |
| `qwen2.5:3b` | 2033 |

Human-reviewed rows: 7 of 2040.

## Coverage

| quantity | value |
| --- | --- |
| chunks in corpus | 2163 |
| chunks with a predicate | 2040 |
| chunks with none | 123 |
| chunks with more than one predicate | 0 |
| max predicates on one chunk | 1 |

This is integrity of the rows that exist, not extraction quality: it says nothing about whether the right obligation was read out of a provision. Field-level extraction F1 is now measured on a 40-predicate sample: see `docs/results/field_f1.md` (`scripts/field_f1.py`). It is a sample, not a full measurement.

## Reproduce

```bash
cd statuteradar-r
PYTHONPATH=src .venv/Scripts/python scripts/verify_corpus.py
```
