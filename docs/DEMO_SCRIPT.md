# Demo script - StatuteRadar

Six minutes live, plus Q&A. Every performance number in this script is copied from a
file under `docs/results/` and marked with its source; anything not in those files is
either an on-screen observation (say "on screen you can see...") or it is not said.

The one rule that matters: **if a number is not on the slide or in `docs/results/`,
do not say it.** No "about 90%", no "roughly three times better than GPT".

---

## Pre-flight (10 minutes before, not during)

```bash
cd statuteradar-r
PYTHONPATH=src .venv/Scripts/python scripts/run_api.py --port 8010
```

Then, in a second terminal, prove the thing you are about to show:

```bash
curl -s http://127.0.0.1:8010/api/health
# {"status":"ok","predicates":2019,"curated":7,"today":"..."}
```

If that answers, the demo cannot fail for model reasons: **no model is called at
question time.** Predicates are on disk; a request is deterministic and returns in
milliseconds. Ollama does not need to be running. Wifi does not need to be up.

Before you start:

- Browser open at `http://127.0.0.1:8010`, one tab only, zoom ~125% so the cards are readable.
- Terminal 2 open with the `curl` ready, scrolled to the bottom.
- `docs/results/eval.md` open in an editor tab (fallback, and where the numbers come from).
- Phone timer at 6:00 visible to you, not to the audience.
- Close Slack. Nothing kills a demo like a notification over the proof trace.

### The numbers you are allowed to say

| number | value | source |
| --- | --- | --- |
| labelled golden cases | 17 (10 dev / 7 test) | `docs/results/eval.md` |
| labelled findings | 31 | `docs/results/eval.md` |
| engine P / R / F1 | 100.0% / 100.0% / 100.0% | `docs/results/eval.md` |
| engine exact cases | 17/17 | `docs/results/eval.md` |
| citation agreement | 31/31 (100.0%) | `docs/results/eval.md` |
| B1 LLM-only F1 | 24.1% (P 25.9%, R 22.6%) | `docs/results/baseline.md` |
| B2 retrieval-only F1 | 75.9% (P 81.5%, R 71.0%) | `docs/results/retrieval.md` |
| B2 best possible threshold | 75.9% F1 (14 errors) | `docs/results/retrieval.md` |
| B2 pair-level AUC | 0.239 (9 conflict / 17 compatible pairs) | `docs/results/retrieval.md` |
| error floor for any text-only labeler | 3 | `docs/results/retrieval.md` |
| predicates on disk | 2,019 | `docs/results/eval.md` |
| retrieval MRR, N = 25 | bm25 0.751, hybrid 0.722, dense 0.488 | `docs/results/retrieval_ablation.md` |

Not sayable, because nobody measured it: end-to-end accuracy on user questions,
kappa, ECE, "works on any jurisdiction", "lawyer-level".

---

## The script

### 0:00-0:45 - the question, before any tooling

Screen: the empty form. Do not touch it yet.

> "A company keeps support tickets for 180 days. GDPR Article 17 says the customer
> can demand erasure, so that data should be gone by day 180. India's DPDP Rules
> 2025, rule 8(3), obliges the same company to keep it for at least 365 days.
> Two statutes, one retention value, and the two answers cannot both be satisfied.
>
> That is not a retrieval problem. You can find both sentences in a second. The
> question is whether the *interval* 180 to 365 is empty - and that is arithmetic
> on a number that lives in the company's records, not in the statute."

Then the boundary, in one breath:

> "This is decision support, not legal advice. It runs offline on a laptop, and it
> never asks for personal data - the form is organisation structure and retention
> days, nothing else."

### 0:45-1:15 - what it is not

> "No training, no fine-tuning, and no model at question time. A 3B model read the
> statutes once, offline, to turn them into numbers - 2,019 predicates on disk.
> After that this is a constraint solver with a proof trace."

### 1:15-2:00 - run it (first beat)

Actions, in this order:

1. Keep only one category ticked: **Contact details, 180 days** (untick Financial,
   Logs/traffic, Credentials - each ticked category is a separate arithmetic
   question, and one is enough to show it).
2. Jurisdictions: **EU** and **India** ticked. Organisation name stays.
3. Click **Analyse profiles against 3 jurisdictions**.

On screen: two cards, `1 conflict`, `1 compatible`, `2 findings total`.

> "Two findings. The engine looked at the retention floors that apply to contact
> data in the two jurisdictions, intersected them with the 180-day necessity
> horizon, and got an empty interval."

### 2:00-3:00 - read one finding out loud (the actual contribution)

Click nothing. Read the CONFLICT card, top to bottom:

- **GDPR Art. 17(1)** and **DPDP Rules 2025, r. 8(3)**, each with its verbatim text -
  "the quote is not decoration, it is the thing you check me on".
- The proof steps: `select -> normalise -> applicability -> intersect -> verdict`.
  Read the intersect line: *"For contact the profile's necessity horizon is 180 days,
  so GDPR Art. 17(1) requires erasure by day 180. DPDP Rules 2025, r. 8(3) forbids
  erasure before day 365. No retention period satisfies both."*
- Confidence: `60% · medium`.

> "The confidence is a minimum, not a probability - there is no calibrated
> confidence in this prototype and I am not going to pretend there is. The number
> is shown so you can see the uncertainty, not so it can be trusted to two decimals."

### 3:00-3:30 - flip one number (the beat that proves it is reasoning)

Change **Contact details retention 180 -> 365**. Click Analyse again.

On screen: `0 conflicts`, `2 compatible`. Same two provisions, opposite verdict.

> "Same statutes, same text, same model. One number in the profile changed. A system
> that answers from the text cannot do that - and I measured one that can't. Hold
> that thought."

### 3:30-4:15 - the honest beat (the second card)

> "The other card is COMPATIBLE: DPDP Act section 12(1) against DPDP Rules rule
> 8(3). s. 12(1) lets the data principal ask for erasure 'in accordance with any
> requirement or procedure under any law for the time being in force' - and rule
> 8(3) is such a requirement. So the right yields to the floor and the two coexist.
>
> That axis was not labelled in this golden set until today. I adjudicated it and
> wrote the labels down rather than deleting the findings to make a precision number
> look better, and I kept the measurement from before: 51.6% strict precision and
> 68.1% F1 on 16 expectations, against 100.0% on 31 once the axis was labelled. The
> engine did not change between those two runs. Only the annotation did."

### 4:15-5:15 - does it work (three rows, N stated)

Switch to the results table (slide or `docs/results/eval.md`).

> "17 labelled cases, 10 dev and 7 test, 31 labelled findings, extraction held
> fixed so this measures the reasoning and not the extraction.
>
> The engine: precision 100.0%, recall 100.0%, F1 100.0%, 17 of 17 cases exactly
> right. Its citations matched the labelled provision on 31 of 31 findings. Small
> set, and 15 of those labels are mine from today - hold that against me.
>
> The same cases, same pairs, same scorer, given to a 3B model asked directly:
> F1 24.1%. It answered 2 of the 2 silent cases correctly, so it does not invent
> conflicts outright - it just picks the wrong verdict when the arithmetic matters.
>
> And a retrieval-only baseline - embed the two provisions, threshold the cosine,
> never look at the retention: F1 75.9%. That is the important one, because it
> beats the model by a mile."

### 5:15-5:45 - why no text-only system can pass (the proof)

> "That 75.9% is not the interesting number. The candidate rule hands the same two
> sentences to every case, so a text-only labeler gives one verdict per law pair -
> identical for the 180-day company and the 365-day one. The golden set labels the
> GDPR/DPDP pair CONFLICT in 7 cases and COMPATIBLE in 2. One number per pair cannot
> be both: the structural floor is 3 errors before any score is computed, and B2
> makes 14.
>
> I checked it two other ways so this does not rest on one cutoff. The best
> threshold chosen on the evaluation data itself still makes 14 errors - an upper
> bound, not a result. And the cosine points the wrong way: AUC 0.239, because the
> pairs labelled compatible are the ones that read most alike. It is right by base
> rate, not by law."

### 5:45-6:00 - limitations, then stop talking

> "What is not here: no kappa, single annotator. No ECE, the confidence is not
> calibrated. Fifteen of the 31 labels were adjudicated today by me, not by a
> lawyer - that is the biggest threat to the 100% and I would rather say it than
> have you find it. And three of the four rungs a legal team would ask for - breach
> notice, transfers, sectoral regulators - are out of scope by decision, not by
> omission.
>
> The claim is narrow on purpose: on 17 hand-labelled cases, with extraction held
> fixed, F1 is 100.0% here, 75.9% for embedding similarity and 24.1% for the same
> model asked directly - and only the engine gets the pair that flips between 180
> and 365 days right."

Stop. Do not add "and we plan to..." - the next question is better than your roadmap.

---

## Fallback ladder

Rehearse all three. The demo is allowed to degrade; it is not allowed to hang.

1. **UI does nothing / request rejected.** Run the same request from the terminal:
   ```bash
   curl -s http://127.0.0.1:8010/api/example > var/anchor.json
   curl -s -X POST http://127.0.0.1:8010/api/analyse \
        -H "Content-Type: application/json" --data @var/anchor.json
   ```
   Read `"summary"` and the two `findings`, then say the verdicts. No JSON viewer needed.
2. **Server is dead.** Restart with the command from pre-flight, wait for `{"status":"ok"}`,
   continue. If it will not start, go to 3.
3. **Nothing runs.** Open `docs/results/eval.md`, `baseline.md`, `retrieval.md` and walk
   the three tables. Say plainly: "the surface is not cooperating; the measurements
   are committed and were produced by the scripts named at the top of each file."
   A judge who sees the numbers and their scripts is not harmed by a dead port.

Screenshots exist only as a last resort and must be dated - a screenshot is evidence
of a past run, not of a working system, and say so if you use one.

---

## Q&A, with the answer you can defend

**"Precision 100%? That looks too good."**
It is, in the only sense that matters: the set is 17 cases, and 15 of the 31 labels
were adjudicated by me on 2026-12-01 with the engine unchanged. Before those labels
the same code scored 51.6% strict precision and 68.1% F1, and that run is still in
the repo at `docs/results/eval_pre_adjudication_2026-12-01.md`. What I will claim is
the narrow thing: the engine contradicts no label, misses no label, and gets the one
pair that flips between 180 and 365 days right, which neither baseline can.

**"Why not just prompt GPT-4?"**
I cannot afford it and would not deploy it for this, but the honest answer is that
the measured failure is structural, not a model-size problem: the question needs a
number that is not in the prompt. B1 at 24.1% and B2 at 75.9% both fail that way,
and B2's 75.9% is base rate, not law. On 17 cases I would not claim a bigger model
cannot do better - that is untested.

**"Is 17 cases enough?"**
For a prototype, it is enough to show the mechanism and its failure modes, not
enough for a claim about the world. That is why every number carries its N and split,
why the two baselines exist, and why kappa is not reported - one annotator.

**"How do you know the extraction is right?"**
I don't, completely: 2,019 predicates are on disk, but the corpus is mixed-version:
1,881 v1.1, 131 v1.0, and 7 curated rows. 144 of 2,163 chunks have no predicate,
so extraction coverage is still partial. The model outputs went through a grounding check,
and 7 rows are hand-reviewed in `data/curated/`. The engine evaluation holds
extraction fixed so a wrong predicate is not scored as a wrong inference. The three
children's-consent rows are hand-reviewed precisely because extraction failed there,
and the gap was reported as a miss until they existed.

**"Two findings look like duplicates."**
Different data categories, same law pair - each category is a separate arithmetic
question. The scorer counts a genuine duplicate separately (0 across the golden set now
that one axis is reported once, floors included);
in the UI I keep one category ticked so the demo does not make you read four cards
to see one verdict.

**"Can it handle a new jurisdiction?"**
The engine is general; the predicates and the two rules are not. Adding a law means
adding grounded predicates and, if it needs a new kind of conflict, a new rule.
Cross-border transfer is deliberately not modelled - `docs/SCOPE.md` says why.

**"What would you do with another month?"**
A second annotator for kappa - the blind worksheet and the kappa script are built
and tested, so this is now a person, not a task (`docs/ANNOTATION_KIT.md`); a
per-rule error analysis that 31 findings cannot support; a calibrated confidence
that earns the word "confidence"; and a review of the 15 labels I adjudicated by
someone who is not me. None of them is in a number I have quoted today.

---

## Never say

- "97% accurate", "near-human", "lawyer-level" - nothing measured.
- "It works across GDPR, DPDP and CCPA" as a capability claim: it works on the
  provisions in `data/processed/predicates.jsonl`, and CCPA is out of scope on this
  corpus for the erasure/retention pair in most cases.
- "The model understands the statutes."
- Any number re-derived on the spot by dividing one metric by another.
- "Just a prototype" after showing a real limitation - the limitation is the point.
