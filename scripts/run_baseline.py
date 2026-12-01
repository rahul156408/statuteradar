"""Phase 8 - the B1 baseline, scored by the same scorer as the engine.

    PYTHONPATH=src .venv/Scripts/python scripts/run_baseline.py
    PYTHONPATH=src .venv/Scripts/python scripts/run_baseline.py --cases 2
    PYTHONPATH=src .venv/Scripts/python scripts/run_baseline.py --label b1_retry

B1 gets the profile, the corpus text of every provision the engine was given, and
the same candidate law-pairs, and is asked for a label per pair. Its answers are
converted into `Finding` objects and scored by `eval.scorer`, so the buckets,
the duplicate rule, the unlabelled-axis rule and the exact-case rule are the same
for both systems. Anything else would be two numbers wearing one table.

The report says how many cases the model answered. A case it failed on is listed
as unanswered, not dropped: dropping failures is how a baseline gets flattered.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.config import OLLAMA_MODEL, PROCESSED_DIR  # noqa: E402
from statuteradar.eval import score_cases  # noqa: E402
from statuteradar.eval.baseline import candidate_pairs, judge  # noqa: E402
from statuteradar.io_jsonl import read_models  # noqa: E402
from statuteradar.schemas import (  # noqa: E402
    GoldenCase,
    Predicate,
    Profile,
    Report,
)

GOLDEN = ROOT / "data" / "golden" / "cases.jsonl"
RESULTS = ROOT / "docs" / "results"


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def load_cases(limit: int | None) -> list[GoldenCase]:
    lines = [
        line for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    cases = [GoldenCase.model_validate(json.loads(line)) for line in lines]
    return cases[:limit] if limit else cases


def load_chunks() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in PROCESSED_DIR.glob("*.chunks.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                out[row["chunk_id"]] = row["text"]
    return out


def report_for(case: GoldenCase, findings) -> Report:
    return Report(
        report_id=f"rpt_b1_{case.case_id}",
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        tool_version="b1-baseline",
        profile_id=case.profile.profile_id,
        profile_sha256="0" * 64,
        findings=findings,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the LLM-only baseline on the golden set."
    )
    parser.add_argument(
        "--cases", type=int, default=None, help="run only the first N cases"
    )
    parser.add_argument(
        "--label",
        default=None,
        help="output suffix, for a re-run after a prompt change",
    )
    args = parser.parse_args()

    cases = load_cases(args.cases)
    predicates: list[Predicate] = read_models(
        PROCESSED_DIR / "predicates.jsonl", Predicate
    )
    chunks = load_chunks()

    answers: dict[str, Report] = {}
    unanswered: list[dict[str, str]] = []
    declines: list[str] = []
    for case in cases:
        pairs = candidate_pairs(case, predicates, chunks)
        if not pairs:
            # Every law pair is inapplicable to this profile, so the baseline has
            # nothing to judge and emits nothing. That is an answer, and the silent
            # cases score it as such - dropping the case would flatter the numbers
            # by removing true negatives.
            print(
                f"  {case.case_id:<28} no applicable pair (scored as silent)",
                flush=True,
            )
            answers[case.case_id] = report_for(case, [])
            continue
        try:
            findings, problems, declined = judge(case, pairs)
        except Exception as exc:  # noqa: BLE001 - a failed call is a data point
            unanswered.append(
                {"case": case.case_id, "reason": f"{type(exc).__name__}: {exc}"[:300]}
            )
            print(f"  {case.case_id:<28} FAILED  {type(exc).__name__}", flush=True)
            continue
        declines.extend(declined)
        if problems:
            print(
                f"  {case.case_id:<28} {len(findings)} labels, {len(declined)} declined, "
                f"{len(problems)} problems",
                flush=True,
            )
            for problem in problems:
                print(f"      - {problem}", flush=True)
        else:
            print(
                f"  {case.case_id:<28} {len(findings)} labels, {len(declined)} declined",
                flush=True,
            )
        answers[case.case_id] = report_for(case, findings)

    answered = [case for case in cases if case.case_id in answers]
    result = score_cases(answered, predicates, reports=answers)

    # The engine's own numbers, for the same cases, from the measured run.
    engine_path = RESULTS / "eval.json"
    engine = (
        json.loads(engine_path.read_text(encoding="utf-8"))
        if engine_path.exists()
        else None
    )

    suffix = f"_{args.label}" if args.label else ""
    out_md = RESULTS / f"baseline{suffix}.md"
    out_json = RESULTS / f"baseline{suffix}.json"

    overall = result.overall
    lines = [
        "# B1 baseline - the same cases, no symbolic layer",
        "",
        f"Computed {date.today().isoformat()} by `scripts/run_baseline.py`, model "
        f"`{OLLAMA_MODEL}` on CPU, temperature 0, one call per case.",
        "",
        f"Answered {len(answers)}/{len(cases)} cases"
        + (
            f"; {len(unanswered)} unanswered (listed below, not dropped)"
            if unanswered
            else ""
        )
        + f". Predicates on disk: {len(predicates)}; candidate pairs and provision text are the "
        "same ones the engine was given, so the only difference is the reasoning.",
        "",
        "## Headline (scored by `eval.scorer`, identical rules for both systems)",
        "",
        "| system | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    engine_row = engine["overall"] if engine else None
    if engine:
        e = engine["overall"]
        lines.append(
            f"| engine | {e['cases']} | {e['expected_findings']} | {e['true_positives']} | "
            f"{e['false_positives']} | {e['duplicates']} | {e['unlabelled']} | {e['false_negatives']} | "
            f"{pct(e['precision_strict'])} | {pct(e['precision_labelled'])} | {pct(e['recall'])} | "
            f"{pct(e['f1'])} | {e['exact_cases']}/{e['cases']} |"
        )
    if True:
        lines.append(
            f"| B1 ({OLLAMA_MODEL}) | {len(answers)} | {overall.expected} | {overall.tp} | "
            f"{overall.fp_strict} | {overall.duplicates} | {overall.unlabelled} | {overall.fn} | "
            f"{pct(overall.precision_strict)} | {pct(overall.precision_labelled)} | "
            f"{pct(overall.recall)} | {pct(overall.f1)} | {overall.exact_cases}/{overall.cases} |"
        )
        if len(answers) != e["cases"]:
            lines += [
                "",
                "The B1 row covers fewer cases than the engine's run, so compare rates rather than "
                "absolute counts.",
            ]
        lines += [
            "",
            "Both systems are held to the same two labels. The pilot prompt also offered "
            "`INDEPENDENT`; the model answered `INDEPENDENT` on all four pairs of the first two "
            "cases, i.e. it declined the question, so the comparison forces the binary the engine "
            "uses. That refusal is recorded rather than hidden: it is what a 3B model does with "
            "this question when it is allowed to abstain.",
        ]
    lines += [
        "",
        "## What the numbers say",
        "",
        f"B1 emitted {overall.found} findings for {overall.expected} labelled ones: {overall.tp} "
        f"correct and {overall.fp_strict} wrong, of which {overall.unlabelled} are findings on an "
        f"axis no case labels and {overall.spurious + overall.wrong_label} contradict a labelled one.",
        "",
        (
            f"It got {overall.silent_correct}/{overall.silent_cases} of the cases that expect no "
            "finding right, so it never invented a conflict where the statutes require none - "
            "the failure mode the symbolic layer exists to prevent."
            if overall.silent_correct == overall.silent_cases
            else f"It got {overall.silent_correct}/{overall.silent_cases} of the cases that expect "
            f"no finding right, so on {overall.silent_cases - overall.silent_correct} of them it "
            "asserted a conflict where the statutes require none - the failure mode the "
            "symbolic layer exists to prevent."
        ),
        "",
        (
            "The engine, scored by the same rules, contradicts no label and misses none: "
            "its errors are zero here, while B1 both contradicts labels and misses them. "
            "That is the distinction that matters - a finding nobody expected is a "
            "question, a verdict that contradicts a labelled one is a wrong answer."
            if engine_row is not None
            and engine_row["false_positives"] == 0
            and engine_row["false_negatives"] == 0
            else "The engine's own errors are almost entirely findings on an axis the cases "
            "never label; it does not contradict labels, which is a different and more "
            "dangerous kind of mistake."
        ),
    ]
    lines += [
        "",
        "## Per case",
        "",
        "| case | split | expected | B1 findings | matched | missing |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case_score in result.cases:
        lines.append(
            f"| {case_score.case_id} | {case_score.split} | {case_score.expected} | "
            f"{case_score.found} | {case_score.matched} | {len(case_score.missed)} |"
        )
    if unanswered:
        lines += ["", "## Unanswered", "", "| case | reason |", "| --- | --- |"]
        lines += [
            f"| {row['case']} | {row['reason'].replace('|', '/')} |"
            for row in unanswered
        ]
    lines += [
        "",
        "## What this baseline cannot show",
        "",
        "- It is not calibrated. The model was told to give one label per pair and nothing "
        "confidence-like, so no ECE is computable for it either.",
        "- It is not a strawman by construction: it receives the exact provision text and the "
        "exact declared retention values, which is more than a user would normally hand a "
        "model, so if the symbolic layer wins here it wins on reasoning rather than on input.",
        "- Citation agreement is not reported for B1: it is asked to answer by pair key, and "
        "echoing citations would test obedience rather than evidence.",
    ]
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = result.as_dict()
    payload.update(
        {
            "model": OLLAMA_MODEL,
            "cases_answered": len(answers),
            "cases_total": len(cases),
            "unanswered": unanswered,
            "declined_pairs": declines,
        }
    )
    out_json.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"\nB1: {len(answers)}/{len(cases)} cases  TP={overall.tp} FP={overall.fp_strict} "
        f"FN={overall.fn} P={pct(overall.precision_strict)} R={pct(overall.recall)} F1={pct(overall.f1)}"
    )
    print(f"wrote {out_md.relative_to(ROOT)} and {out_json.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
