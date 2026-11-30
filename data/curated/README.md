# Hand-reviewed predicates

Two rows, both hand-written from the corpus text, both marked
`"model": "manual:curated"` and `human_reviewed: true` so they can be excluded
from any "what the model extracted" claim.

| chunk | action | numeric | why it is here |
| --- | --- | --- | --- |
| `dpdp_rules:r_8_3` | RETAIN | `retention_days >= 365` | The single general retention floor in the whole corpus. Without it no erasure/retention conflict can be produced at all. |
| `dpdp_rules:r_6_1_e` | RETAIN | `retention_days >= 365` | The narrower one-year log duty, used by one case to show a second floor provision. |

## Why they are not model output

`qwen2.5:3b` got both wrong, twice, in different ways:

- v1.0 classified r. 8(3) as `erase_personal_data`. It is a retention floor:
  "shall retain ... for a minimum period of one year ... after which the Data
  Fiduciary shall cause such personal data and logs to be erased". The model
  latched onto the second clause. A corpus with no floors cannot produce the
  project's anchor conflict, which is why the first measured run returned 0
  findings.
- v1.1 (targeted re-run) got the action right but the numeric wrong:
  `{"quantity": "response_days", "value": 1.0}` for "one year", and it failed the
  grounding retry on the long sentence. The rule needs `retention_days >= 365`.

## What is not hand-written

Nothing else. `evidence.quote` is the chunk's own text, copied verbatim and
re-checked with `extract.grounding.ground()` at build time; `char_start` and
`char_end` come from that check, not from a model. The `numeric` and `exceptions`
fields are the legal reading of that quote.

## Precedence

`scripts/merge_predicates.py` replaces rows by `chunk_id`, so whichever patch is
applied last wins. Apply this file **after** any re-extraction patch:

```
.venv/Scripts/python scripts/merge_predicates.py --patch var/predicates_targeted.jsonl
.venv/Scripts/python scripts/merge_predicates.py --patch data/curated/predicates_curated.jsonl
```

`tests/test_corpus_predicates.py` fails if a later merge silently replaces these
rows with a model output that has no usable floor.
