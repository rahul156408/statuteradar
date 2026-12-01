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
# {"status":"ok","predicates":1957,"curated":4,"today":"..."}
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
| labelled findings | 16 | `docs/results/eval.md` |
| engine P / P(labelled axes) / R / F1 | 51.6% / 100.0% / 100.0% / 68.1% | `docs/results/eval.md` |
| engine exact cases | 4/17 | `docs/results/eval.md` |
| citation agreement | 16/16 (100.0%) | `docs/results/eval.md` |
| B1 LLM-only F1 | 18.6% (P 14.8%, R 25.0%) | `docs/results/baseline.md` |
| B2 retrieval-only F1 | 46.5% (P 37.0%, R 62.5%) | `docs/results/retrieval.md` |
| B2 best possible threshold | 51.2% F1 | `docs/results/retrieval.md` |
| B2 pair-level AUC | 0.426 (9 conflict / 3 compatible pairs) | `docs/results/retrieval.md` |
| error floor for any text-only labeler | 2 | `docs/results/retrieval.md` |
| predicates on disk | 1,957 | `docs/results/eval.md` |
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
> statutes once, offline, to turn them into numbers - 1,957 predicates on disk.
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
> 8(3). The golden set does not label that law pair at all. I do not delete it to
> make the table look cleaner and I do not count it as correct either - it is
> reported separately, and 15 of the engine's findings land on axes no case labels.
> That is annotation coverage, not engine error, and it costs me the headline
> precision: 51.6% if you count everything, 100.0% on the axes the cases label."

### 4:15-5:15 - does it work (three rows, N stated)

Switch to the results table (slide or `docs/results/eval.md`).

> "17 labelled cases, 10 dev and 7 test, 16 labelled findings, extraction held
> fixed so this measures the reasoning and not the extraction.
>
> The engine: precision 51.6%, or 100.0% on labelled axes, recall 100.0%, F1 68.1%,
> 4 of 17 cases exactly right. Its citations matched the labelled provision on
> 16 of 16 findings.
>
> The same cases, same pairs, same scorer, given to a 3B model asked directly:
> F1 18.6%. It answered 2 of the 2 silent cases correctly, so it does not invent
> conflicts outright - it just picks the wrong verdict when the arithmetic matters.
>
> And a retrieval-only baseline - embed the two provisions, threshold the cosine,
> never look at the retention: F1 46.5%. That is the important one, because it
> beats the model."

### 5:15-5:45 - why no text-only system can pass (the proof)

> "The candidate rule hands the same two sentences to every case, so a text-only
> labeler gives one verdict per law pair - identical for the 180-day company and
> the 365-day one. The golden set labels that pair CONFLICT in 7 cases and
> COMPATIBLE in 2. One number per pair cannot be both: the structural floor is 2
> errors before any score is computed.
>
> I checked it two other ways so this does not rest on one cutoff. The best
> threshold chosen on the evaluation data itself reaches 51.2% F1 - an upper bound,
> not a result. And the similarity ranks conflicting and compatible pairs at AUC
> 0.426, which is chance. The similarities span 0.086 across every law pair: statute
> text reads alike whatever it says."

### 5:45-6:00 - limitations, then stop talking

> "What is not here: no kappa, single annotator. No ECE, the confidence is not
> calibrated. No labelled finding is missed now, but reaching that needed three
> hand-reviewed consent predicates: the model read no age from those provisions.
> And three of the four rungs a legal team would ask for - breach
> notice, transfers, sectoral regulators - are out of scope by decision, not by
> omission.
>
> The claim is narrow on purpose: on 17 hand-labelled cases, with extraction held
> fixed, F1 is 68.1% here, 46.5% for embedding similarity and 18.6% for the same
> model asked directly - and the engine never contradicts a label."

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

**"Why is precision 51.6%? That looks bad."**
Because it counts findings on law pairs no case labels - 15 of them. On the axes the
cases label it is 100.0%, with no contradiction of a label. Both numbers are in
`eval.md`; I report the strict one as the headline so I am not flattering myself.

**"Why not just prompt GPT-4?"**
I cannot afford it and would not deploy it for this, but the honest answer is that
the measured failure is structural, not a model-size problem: the question needs a
number that is not in the prompt. B1 at 18.6% and B2 at 46.5% both fail that way.
On 17 cases I would not claim a bigger model cannot do better - that is untested.

**"Is 17 cases enough?"**
For a prototype, it is enough to show the mechanism and its failure modes, not
enough for a claim about the world. That is why every number carries its N and split,
why the two baselines exist, and why kappa is not reported - one annotator.

**"How do you know the extraction is right?"**
I don't, completely: 1,957 predicates came from a 3B model with a grounding check,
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
A second annotator for kappa; a per-rule error analysis that 16 findings cannot
support; adjudicating the unlabelled DPDP Act s. 12(1) axis so it is labelled rather than
suppressed; and a calibrated confidence that
earns the word "confidence". All four are named as planned in `docs/PLAN.md`, and
none of them is in a number I have quoted today.

---

## Never say

- "97% accurate", "near-human", "lawyer-level" - nothing measured.
- "It works across GDPR, DPDP and CCPA" as a capability claim: it works on the
  provisions in `data/processed/predicates.jsonl`, and CCPA is out of scope on this
  corpus for the erasure/retention pair in most cases.
- "The model understands the statutes."
- Any number re-derived on the spot by dividing one metric by another.
- "Just a prototype" after showing a real limitation - the limitation is the point.
