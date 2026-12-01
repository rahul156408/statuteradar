# Hand-reviewed predicates

Seven rows, all hand-written from the corpus text, all marked
`"model": "manual:curated"` and `human_reviewed: true` so they can be excluded
from any "what the model extracted" claim.

| chunk | action | numeric | why it is here |
| --- | --- | --- | --- |
| `dpdp_rules:r_8_3` | RETAIN | `retention_days >= 365` | The single general retention floor in the whole corpus. Without it no erasure/retention conflict can be produced at all. |
| `dpdp_rules:r_6_1_e` | RETAIN | `retention_days >= 365` | The narrower one-year log duty, used by one case to show a second floor provision. |
| `gdpr:art_15_1_e` | NOTICE | none | Art. 15(1)(e) requires the controller to *inform* the subject that a right to rectification or erasure exists. The model labelled it ERASE; because chunk ids sort Art. 15 before Art. 17 it then became the citation of the anchor finding, i.e. the wrong provision on the one finding a reader is most likely to check. |
| `dpdp_act:s_12_1` | ERASE | none | The Act's erasure right, with the qualification its own sentence carries: "in accordance with any requirement or procedure under any law for the time being in force". Confines the India-internal axis to what the statute says. |
| `gdpr:art_8_1` | OBTAIN_PARENTAL_CONSENT | `min_age_years < 16` | The default EU age below which parental consent is required. The member-state option to lower it to 13 is a permission, not a floor, so 16 is the threshold. |
| `dpdp_rules:r_10_1` | OBTAIN_PARENTAL_CONSENT | `min_age_years < 18` | The parental-consent duty. The number is not in this rule's own words: it comes from the definition of "child" in the DPDP Act, so the predicate records 18 and `notes` names the source. |
| `ccpa:s_1798_120_c` | OBTAIN_CONSENT | `min_age_years < 16` | Written as a prohibition, recorded as the consent duty that lifts it: no sale or sharing below 16 without affirmative authorisation. Same threshold as GDPR Art. 8(1). |

The three children's-consent rows were added in Phase 10, because the model left
all three provisions without a `min_age_years` numeric and the two children cases
could not be scored at all (`docs/results/eval.md`, before that phase: 4 blocked
expectations). Their quotes are substrings of the chunk text, copied verbatim and
checked with `ground()`; for r. 10(1) the age is a legal reading of "child" that
the `notes` field attributes to the DPDP Act, not to the rule.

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
- v1.0 labelled `gdpr:art_15_1_e` (a transparency duty: "the existence of the right
  to request ... erasure") as `erase_personal_data`. It is not an erasure duty; it
  is a notice about one.
- v1.0 left `dpdp_act:s_12_1` with no exception, although the same sentence that
  grants the erasure right qualifies it ("...in accordance with any requirement
  or procedure under any law for the time being in force"). Without that
  qualification the engine asserts an India-only conflict the statute does not
  support, and the annotation and the engine disagree on one labelled case.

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
