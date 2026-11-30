"""Phase 8 - the B1 baseline: the same task, no symbolic layer.

The engine's claim is that placing two provisions on a shared numeric axis beats
asking a model to read them and say "conflict". That claim is worth nothing until
both are asked the same question and scored by the same rules, so this module
gives the model:

* the profile, as the same structured JSON the engine sees;
* the text of every provision the engine was given, quoted from the corpus;
* the list of law-pairs to judge, in the same shape the engine's rule emits.

and asks for one label per pair. The output is converted into `Finding` objects
and handed to `eval.scorer.score_cases`, so precision, recall, the duplicate
bucket and the unlabelled-axis rule are **identical** for both systems. A
different scorer for the baseline would make the comparison meaningless in
exactly the way a reader cannot check.

What this baseline is *not*: it is not "GPT answering a legal question". It is a
3B model on the same CPU, given the same corpus text and the same candidate
pairs, with none of the arithmetic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from statuteradar.config import OLLAMA_MODEL
from statuteradar.extract.llm import call_ollama
from statuteradar.schemas import (
    Action,
    Finding,
    FindingCategory,
    GoldenCase,
    Label,
    LawCode,
    Predicate,
    ProofStep,
    ProvisionRef,
)

SYSTEM_PROMPT = """You are comparing two data-protection provisions for one organisation.

Each pair is an erasure duty and a retention duty. Answer which is true for the
organisation's declared retention:

- CONFLICT: no single retention period satisfies both.
- COMPATIBLE: one retention period satisfies both.

One of the two must be chosen; these provisions always interact. Judge every pair you are given, once each, using only the provision texts and the
organisation's declared retention. Do not use outside legal knowledge and do not
add pairs. Return JSON only."""

JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "judgements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string"},
                    "label": {"type": "string", "enum": ["CONFLICT", "COMPATIBLE"]},
                    "reason": {"type": "string"},
                },
                "required": ["pair", "label", "reason"],
            },
        }
    },
    "required": ["judgements"],
}


@dataclass(frozen=True)
class CandidatePair:
    """One question the engine would answer with a rule."""

    key: str
    law_a: LawCode
    citation_a: str
    chunk_a: str
    text_a: str
    law_b: LawCode
    citation_b: str
    chunk_b: str
    text_b: str


def shared_categories(erase: Predicate, retain: Predicate, case: GoldenCase) -> list:
    """Categories on which both provisions bite this profile and retention is declared.

    This is `reason.engine`'s gate, not a looser one. The engine only compares an
    erasure duty with a retention floor when they bind the *same* data category of
    the profile, and only when the organisation declared how long it keeps that
    category. A candidate rule without that gate hands the baselines pairs the
    engine would never emit - e.g. a traffic-data floor against a contact-only
    profile - which inflates their false positives and makes the comparison
    flattering to the engine. Fairness runs the other way here.
    """
    from statuteradar.reason.engine import effective_categories, necessity_horizon_days

    on_retain = effective_categories(case.profile, retain)
    on_erase = set(effective_categories(case.profile, erase))
    return [
        category
        for category in on_retain
        if category in on_erase
        and necessity_horizon_days(case.profile, category) is not None
    ]


def candidate_pairs(
    case: GoldenCase, predicates: list[Predicate], chunks: dict[str, str]
) -> list[CandidatePair]:
    """The pairs the engine can emit for this profile, given these predicates.

    Same selection as `reason.engine`: an ERASE predicate paired with every
    retention floor of a different law, one pair per law combination so the model
    answers each question once, and only where both provisions bind a category the
    profile actually declares a retention period for.
    """
    from statuteradar.reason.applicability import applicability_for
    from statuteradar.schemas import ApplicabilityStatus

    from datetime import date

    today = date(2026, 11, 30)
    status = {
        law: applicability_for(case.profile, law, today).status for law in LawCode
    }
    usable = [
        p for p in predicates if status[p.law] is not ApplicabilityStatus.DOES_NOT_APPLY
    ]
    erasures = [p for p in usable if p.action is Action.ERASE and p.numeric is None]
    floors = [
        p
        for p in usable
        if p.action is Action.RETAIN
        and p.numeric is not None
        and p.numeric.quantity == "retention_days"
        and p.numeric.op in (">=", ">")
    ]
    pairs: dict[tuple[str, str], CandidatePair] = {}
    for erase in sorted(erasures, key=lambda p: (p.law.value, p.chunk_id)):
        for retain in sorted(floors, key=lambda p: (p.law.value, p.chunk_id)):
            if erase.law is retain.law:
                continue
            if not shared_categories(erase, retain, case):
                continue
            key = (erase.law.value, retain.law.value)
            if key in pairs:
                continue
            pairs[key] = CandidatePair(
                key=f"{key[0]}|{key[1]}",
                law_a=erase.law,
                citation_a=erase.citation,
                chunk_a=erase.chunk_id,
                text_a=chunks[erase.chunk_id],
                law_b=retain.law,
                citation_b=retain.citation,
                chunk_b=retain.chunk_id,
                text_b=chunks[retain.chunk_id],
            )
    return list(pairs.values())


def build_user_prompt(case: GoldenCase, pairs: list[CandidatePair]) -> str:
    retention = [
        f"  - {entry.category.value}: {entry.days} days"
        for entry in case.profile.retention
    ]
    blocks = []
    for pair in pairs:
        blocks.append(
            f"PAIR {pair.key}\n"
            f'Provision A ({pair.citation_a}):\n"""{pair.text_a}"""\n'
            f'Provision B ({pair.citation_b}):\n"""{pair.text_b}"""\n'
        )
    keys = ", ".join(pair.key for pair in pairs)
    return (
        "ORGANISATION DECLARED RETENTION (how long it says it needs each category):\n"
        + ("\n".join(retention) or "  - none declared")
        + "\n\nPROVISION PAIRS TO JUDGE:\n\n"
        + "\n".join(blocks)
        + f"\nThere are exactly {len(pairs)} pairs, with these keys: {keys}.\n"
        "Return one entry for EVERY key, copied exactly - no key omitted, no key invented:\n"
        '{"judgements": [{"pair": "<key>", "label": "CONFLICT|COMPATIBLE", '
        '"reason": "<one sentence>"}]}'
    )


def ask(
    case: GoldenCase, pairs: list[CandidatePair], *, model: str = OLLAMA_MODEL
) -> dict:
    user = build_user_prompt(case, pairs)
    return call_ollama(
        model=model,
        system=SYSTEM_PROMPT,
        user=user,
        temperature=0.0,
        json_schema=JSON_SCHEMA,
    )


def findings_from_answer(
    raw: dict, pairs: list[CandidatePair], case: GoldenCase
) -> tuple[list[Finding], list[str]]:
    """Turn the model's labels into the same `Finding` type the engine emits.

    `proof` is a single step recording that the label is the model's assertion and
    nothing else - the baseline has no trace to offer, and pretending otherwise
    would make the two systems look more alike than they are.
    """
    by_key = {pair.key: pair for pair in pairs}
    findings: list[Finding] = []
    problems: list[str] = []
    judgements = raw.get("judgements")
    if not isinstance(judgements, list):
        return [], ["model did not return a 'judgements' array"]

    for index, entry in enumerate(judgements, start=1):
        if not isinstance(entry, dict):
            problems.append(f"judgement {index} is not an object")
            continue
        key = str(entry.get("pair") or "").strip()
        pair = by_key.get(key)
        if pair is None:
            problems.append(f"judgement {index} names an unknown pair {key!r}")
            continue
        try:
            label = Label(str(entry.get("label") or "").strip().upper())
        except ValueError:
            problems.append(f"judgement {index} has no valid label")
            continue
        if label is Label.INDEPENDENT:
            # The engine has no INDEPENDENT output; keeping it would compare an
            # option the other system cannot take.
            continue
        findings.append(
            Finding(
                finding_id=f"f_b1_{index:03d}",
                category=FindingCategory.ERASURE_VS_RETENTION,
                label=label,
                confidence=0.5,
                confidence_components={"note": 0.5},
                provisions=[
                    ProvisionRef(
                        chunk_id=pair.chunk_a,
                        law=pair.law_a,
                        citation=pair.citation_a,
                        quote=pair.text_a[:200],
                        predicate_id=None,
                    ),
                    ProvisionRef(
                        chunk_id=pair.chunk_b,
                        law=pair.law_b,
                        citation=pair.citation_b,
                        quote=pair.text_b[:200],
                        predicate_id=None,
                    ),
                ],
                proof=[
                    ProofStep(
                        step=1,
                        kind="verdict",
                        statement=(
                            "B1 baseline: the model asserted this label directly from the "
                            "provision texts. There is no interval, no arithmetic and no "
                            "trace to check."
                        ),
                        values=[label.value, str(entry.get("reason") or "")[:200]],
                        citations=[pair.citation_a, pair.citation_b],
                    )
                ],
                explanation=(
                    f"B1 baseline answer ({label.value}) for {pair.citation_a} against "
                    f"{pair.citation_b}: {str(entry.get('reason') or 'no reason given')[:400]}"
                ),
                human_review_required=True,
            )
        )
    return findings, problems


def judge(
    case: GoldenCase,
    pairs: list[CandidatePair],
    *,
    attempts: int = 2,
    model: str = OLLAMA_MODEL,
) -> tuple[list[Finding], list[str], list[str]]:
    """Ask, then re-ask only the pairs the model skipped.

    One follow-up for the missed keys is a compliance repair, not a hint: the keys
    are already in the first prompt. Anything still missing is recorded as
    unanswered and stays a miss, because a system that silently ignores a question
    has not answered it.
    """
    answered: list[dict] = []
    problems: list[str] = []
    remaining = list(pairs)
    for attempt in range(1, attempts + 1):
        if not remaining:
            break
        raw = ask(case, pairs if attempt == 1 else remaining, model=model)
        if "_error" in raw:
            problems.append(f"attempt {attempt}: {raw['_error']}")
            continue
        judgements = raw.get("judgements")
        if not isinstance(judgements, list):
            problems.append(f"attempt {attempt}: no 'judgements' array")
            continue
        keys = {pair.key for pair in remaining}
        taken: set[str] = set()
        for entry in judgements:
            if isinstance(entry, dict) and str(entry.get("pair") or "").strip() in keys:
                taken.add(str(entry["pair"]).strip())
        answered.extend(
            entry
            for entry in judgements
            if isinstance(entry, dict) and str(entry.get("pair") or "").strip() in taken
        )
        remaining = [pair for pair in remaining if pair.key not in taken]

    findings, more = findings_from_answer({"judgements": answered}, pairs, case)
    problems.extend(more)
    declined = [
        str(entry.get("pair"))
        for entry in answered
        if str(entry.get("label") or "").strip().upper() == "INDEPENDENT"
    ]
    if remaining:
        problems.append(
            "unanswered pairs: " + ", ".join(pair.key for pair in remaining)
        )
    return findings, problems, declined
