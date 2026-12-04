# Triage: the 276 chunks that produced no predicate in the v1.1 run

Status: analysis of the completed run. No chunk was re-extracted and no predicate was
edited to produce this note. The grouping can be reproduced with the tracked, read-only
script described under Reproduction. The note was derived from these run artefacts:

- `var/extraction_failures_v11_full.jsonl` — 280 failure rows, **276 distinct chunks**
  (four chunks failed on both the first attempt and the retry, so they appear twice)
- `var/extraction_full.log` — the same 280 failures, in order
- `data/processed/chunks.jsonl` — 2,163 chunks, for chunk length and shape

The run ended with `1,886 predicates (111 on retry), 276 failures, 134,134 s`. After the
merge, 2,019 of 2,163 chunks carry a predicate, so **144 chunks are genuinely empty** and
132 of the 276 failures already have a v1.0 predicate sitting on that chunk.

Two things follow from that, before the triage proper:

1. Fixing all 276 failures can raise coverage by at most 144 chunks (to 2019 + 144 = 2163).
2. 132 failures are "we could not improve on v1.0 here", not "this chunk is unrepresented".

## The 276, grouped by failure signature

| # | Signature | Chunks | What it most likely is |
|---|-----------|-------:|------------------------|
| 1 | `model did not return JSON` | 74 | **Prompt / output budget.** The answer is longer than `num_predict`. |
| 2 | `grounding failed: quote not found` — chunk is a fragment | 86 | **Chunking.** There is no self-contained sentence to quote. |
| 3 | `grounding failed: quote not found` — chunk is a long provision | 52 | **Prompt.** The model paraphrases instead of copying. |
| 4 | `grounding failed: quote not found` — clean, quotable chunk | 62 | Neither cleanly; model fidelity, plus a few definition stubs. |
| 5 | `ollama call failed: timed out` | 1 | Infrastructure. Just re-run it. |
| 6 | `numeric constraint needs a classified action` | 1 | **Prompt / schema.** The model attached a number to `action: unclassified`. |

By law: CCPA 128, GDPR 93, DPDP_ACT 29, DPDP_RULES 26.

## 1. `model did not return JSON` — 74 chunks: output budget, not chunking

This is the cleanest signal in the whole set. The 74 chunks have these lengths:

- words: min 47, median 95, max 124
- characters: min 269, median 616, max 720; 69 of 74 are ≥400 characters
- **not one is under 47 words**

Every failure reason begins with a well-formed JSON object (`{\n  "modality": "MUST",\n
"actor": ...`) and none begins with prose or a markdown fence — the model was answering in
the right shape and the answer never closed. Generation is capped at `num_predict: 256`
in `src/statuteradar/extract/llm.py`, while the schema demands sixteen keys, including a
`condition_text`, an `exceptions` array and a verbatim quote. A long provision produces a
long `condition_text`, the array and the quote, and 256 tokens run out mid-string.

Caveat on the evidence: `llm.py` stores only `raw[:200]` in the cached error and in the
failure reason, so the truncated tail itself is not retained and there is no captured
`done_reason: "length"`. The claim is an inference from length correlation — every one of
the 74 is a long provision, and none is short — not from a recorded stop reason.

Verdict: **prompt (configuration) problem**. The chunk is fine; the answer was strangled.

Fix applied: `num_predict` is now 512 in `src/statuteradar/extract/llm.py`.
`num_predict` is not part of the cache key
(`llm.py:_cache_path` hashes model, system prompt, user prompt, temperature and
`PROMPT_VERSION`), so successful responses stay cached and only these 74 chunks would be
re-queried when extraction is deliberately run again. This change does not start or
schedule an extraction.

## 2. `grounding failed` on fragments — 86 chunks: chunking

Split of all 200 grounding failures by chunk shape (non-overlapping):

| Bucket | Definition | Chunks |
|--------|------------|-------:|
| A | under 8 words — shorter than the shortest legal evidence quote (the prompt asks for 8–40 words) | 33 |
| B | under 60 words and cut mid-sentence (no full stop, no terminal punctuation, or starts lowercase) | 53 |
| C | 60+ words — a full, long provision | 52 |
| D | shorter, cleanly punctuated provision | 62 |

Buckets A and B are the chunking problem: 86 chunks where the prompt's own contract —
"copy a verbatim 8–40 word substring" — cannot be met by construction. Examples from A:

```
ccpa:s_1798_145        'Exemptions'
gdpr:art_6_3_a         'Union law; or'
dpdp_act:s_2_o         '"gain" means…'
ccpa:s_1798_105        "Consumers' Right to Delete Personal Information"
gdpr:art_35_7          'The assessment shall contain at least:'
```

These are headings, lead-in lines and definition stubs. `src/statuteradar/ingest/chunking.py`
splits on `(?<=[.;])\s+` — semicolons included — and cuts over-budget sentences on word
boundaries into numbered `_p2`/`_p3` parts. Both produce fragments by design. 12 of the
failures start lowercase; 26 are `_p2`/`_p3` continuations; 78 contain no full stop at all.

The law mix confirms it: DPDP_ACT is 24 of its 29 failures in A+B (definitions like
`"loss" means…`), while GDPR is only 17 of 57 there.

Verdict: **chunking problem**. Two fixes, cheapest first:

- Do not send sub-8-word chunks at all. They can only produce a fabricated quote. 33 chunks
  become honestly "no predicate" instead of "failed".
- For `_p2`/`_p3` and lead-in-adjacent chunks, pass the parent chunk's text as *context* in
  the user prompt while still grounding the quote against the chunk's own text. This needs
  no re-chunk and no re-embedding; it is a prompt-assembly change.

The real fix — stop splitting on `;`, and let a lead-in stay with its point — changes
`chunk_id`s, invalidates the whole embedding index and the entire LLM cache, and would cost
another full run. Not worth the 86 chunks unless the corpus is rebuilt for other reasons.

## 3. `grounding failed` on long provisions — 52 chunks: prompt

Bucket C. These are 60–121 word provisions where the model had every opportunity to quote
and still produced something that is not a substring. Representative ids:
`gdpr:rct_39_p3`, `gdpr:art_89_1`, `gdpr:art_65_6`, `dpdp_rules:r_8_3`. The likely behaviour
is stitching two clauses together, or "fixing" the statute's own punctuation and casing while
copying — the prompt tells it to copy word-for-word but the quote field is only constrained
to be 8–40 words, so a model that wants 45 words trims a word out of the middle.

Verdict: **prompt problem**. Fix in prompt v1.2: require the quote to be one contiguous span
from a single sentence, and tell the model that if no 8–40 word span fits, quote the whole
sentence even if it is shorter or longer. GDPR is 33 of these 52, so a prompt tweak pays
mostly on GDPR recitals.

## 4. `grounding failed` on clean chunks — 62 chunks: residual

Bucket D. Short, well-punctuated provisions that *should* have been quotable, e.g.
`ccpa:s_1798_145_m_2_A` (18 words, a definition), `dpdp_rules:r_19_9` (57 words, a
six-month deadline). No structural excuse here: the model paraphrased or miscopied. This is
model fidelity at 3B parameters, and it is the bucket that a different prompt will move
least. It is also the only bucket where a bigger model (or a second-pass verifier that
re-asks with "your quote was not found; quote it exactly") would plausibly help.

Verdict: **neither** cleanly. Leave it out of the first fix round; count it as the honest
ceiling of the current model.

## 5 and 6. The two singletons

- `dpdp_rules:sch_3_p4` — a timeout. Re-run only.
- `ccpa:s_1798_199_90_a` — the model produced a `numeric` block with
  `action: unclassified`, which `schemas.py` rejects. That is the prompt's dual instruction
  ("no obligation ⇒ unclassified" and "never omit `numeric`") colliding. One line in the
  prompt ("`numeric` must be null when action is `unclassified`") settles it.

## What to do next, in order

1. **Done in code, not run:** `num_predict: 512` in `llm.py`. It targets 74 chunks (27% of
   all failures); cached successes remain untouched because the generation cap is not in
   the cache key. No extraction was started as part of this change.
2. Prompt v1.2: quote must be a contiguous span from one sentence; allow the whole sentence
   when 8–40 words does not fit; `numeric` is null when action is `unclassified`. Affects 52
   (+1) chunks.
3. Skip sub-8-word chunks, and give `_p2`/`_p3` chunks their parent text as context. Affects
   33 + a share of the 53.
4. Re-run only the 276 failed chunk ids — never the whole corpus — and compare the failure
   list before and after. At temperature 0 and a fixed prompt the model is near-deterministic,
   so anything that fails identically twice is not a flake and should not be retried a third
   time.
5. Do not expect 276 → 0. Bucket D (62) plus the fragment share that has no real obligation
   behind it are the honest floor; a realistic target after (1)–(3) is roughly half the list,
   and the coverage gain is capped at 144 chunks because 132 of the 276 already have a v1.0
   predicate.

## Reproduction

Reproduce the failure groups, length summaries, law totals, retry-row count, and the number
of failed chunks already covered by a predicate with the tracked read-only script:

```bash
.venv/Scripts/python scripts/triage_extraction_failures.py
```

It reads `var/extraction_failures_v11_full.jsonl`, `data/processed/chunks.jsonl`, and
`data/processed/predicates.jsonl`; it writes nothing and never calls Ollama. The A/B/C/D
boundaries are a heuristic (word count 8 and 60, terminal punctuation), not measured ground
truth. The raw failure file is a local run artefact under ignored `var/`, so preserve it from
the completed run to reproduce the same counts on another machine.
