"""Phase 6/8 - run the golden set through the engine and report honest numbers.

    PYTHONPATH=src .venv/Scripts/python scripts/run_eval.py
    PYTHONPATH=src .venv/Scripts/python scripts/run_eval.py --predicates var/predicates_targeted.jsonl

Writes ``docs/results/eval.md`` (for the review) and ``docs/results/eval.json``
(the raw numbers, so a claim can be re-derived instead of trusted).

Reported, never invented: N per split, true/false positives, duplicates, and a
list of the expectations the corpus cannot even feed. A ratio with a zero
denominator is printed as ``n/a`` because 0/0 is unmeasured, not zero.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.config import PROCESSED_DIR  # noqa: E402
from statuteradar.eval import EvalResult, score_cases  # noqa: E402
from statuteradar.io_jsonl import read_models  # noqa: E402
from statuteradar.schemas import GoldenCase, Predicate  # noqa: E402

GOLDEN = ROOT / "data" / "golden" / "cases.jsonl"
RESULTS = ROOT / "docs" / "results"


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def load_cases() -> list[GoldenCase]:
    lines = [
        line for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    return [GoldenCase.model_validate(json.loads(line)) for line in lines]


def markdown(result: EvalResult, *, predicates_path: Path, today: date) -> str:
    overall = result.overall
    lines: list[str] = [
        "# Engine evaluation - golden set",
        "",
        f"Computed {today.isoformat()} by `scripts/run_eval.py`, predicates from "
        f"`{predicates_path.relative_to(ROOT).as_posix()}` ({result.predicates} rows).",
        "",
        "This measures the **reasoning engine** on labelled cases, with extraction held "
        "fixed. It is not a claim about end-to-end accuracy over open-ended questions.",
        "",
        "## Headline",
        "",
        "| split | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for score in [overall] + [result.splits[name] for name in sorted(result.splits)]:
        lines.append(
            f"| {score.split} | {score.cases} | {score.expected} | {score.tp} | "
            f"{score.fp_strict} | {score.duplicates} | {score.unlabelled} | {score.fn} | "
            f"{pct(score.precision_strict)} | {pct(score.precision_labelled)} | "
            f"{pct(score.recall)} | {pct(score.f1)} | {score.exact_cases}/{score.cases} |"
        )
    lines += [
        "",
        "Two precisions, because they answer different questions. **precision (all)** counts "
        "every finding the cases did not ask for. **precision (labelled axes)** also "
        "excludes findings on a law pair no case labels at all, if any exist: an engine "
        "finding on an axis nobody annotated measures annotation coverage, not the engine. "
        "F1 is computed on the strict number, so the two agree only when every axis the "
        "engine reports on is labelled.",
    ]
    if overall.unlabelled:
        lines.append(
            f"The two differ here: {overall.unlabelled} finding(s) sit on a law pair no "
            "case labels, so the strict number is the lower, honest one."
        )
    else:
        lines.append(
            "They agree here because the golden set now labels every axis the engine "
            "reports on - see the label set below."
        )
    lines += [
        "",
        f"Citations matched the labelled provisions on {overall.citation_exact}/"
        f"{overall.matched} of the findings that were found ({pct(overall.citation_rate)}).",
        "",
        "## Per case",
        "",
        "| case | split | expected | found | verdict | notes |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for score in result.cases:
        notes: list[str] = []
        if score.wrong_label:
            notes.append("wrong label")
        if score.duplicates:
            notes.append(f"{score.duplicates} duplicate")
        if score.blocked:
            notes.append("blocked by input")
        if not score.expected:
            notes.append("expected silence")
        lines.append(
            f"| `{score.case_id}` | {score.split} | {score.expected} | {score.found} | "
            f"{score.label} | {', '.join(notes) or '-'} |"
        )

    blocked = [
        (score.case_id, reason) for score in result.cases for reason in score.blocked
    ]
    lines += ["", "## Expectations the corpus cannot feed", ""]
    if blocked:
        lines.append(
            "These are **not** engine failures. The rule had no usable predicate to work "
            "with, so the case is unscoreable until extraction catches up:"
        )
        lines.append("")
        for case_id, reason in blocked:
            lines.append(f"- `{case_id}`: {reason}")
    else:
        lines.append("None - every labelled provision had a usable predicate.")

    missed = [(score.case_id, item) for score in result.cases for item in score.missed]
    lines += ["", "## Findings the engine did not make", ""]
    if missed:
        for case_id, item in missed:
            lines.append(f"- `{case_id}`: {item}")
    else:
        lines.append("None.")

    spurious = [
        (score.case_id, item) for score in result.cases for item in score.spurious
    ]
    lines += ["", "## Wrong findings on a labelled axis", ""]
    if spurious:
        for case_id, item in spurious:
            lines.append(f"- `{case_id}`: {item}")
    else:
        lines.append("None.")

    unlabelled = [
        (score.case_id, item) for score in result.cases for item in score.unlabelled
    ]
    lines += ["", "## Findings on law pairs no case labels", ""]
    if unlabelled:
        lines.append(
            "Not scored as errors, and not silently dropped either: these are findings the "
            "engine made on a pair of laws the golden set never enumerates for that case. "
            "They are the unmeasured part of the dataset, not evidence of correctness."
        )
        lines.append("")
        for case_id, item in unlabelled:
            lines.append(f"- `{case_id}`: {item}")
    else:
        lines.append("None.")

    lines += [
        "",
        "## The label set",
        "",
        f"{overall.expected} expectations over {overall.cases} cases "
        f"({result.splits.get('dev', overall).cases} dev / "
        f"{result.splits.get('test', overall).cases} test), one annotator, so no kappa "
        "is reported.",
        "",
        "On 2026-12-01 the DPDP Act s. 12(1) axis was adjudicated rather than left "
        "unlabelled: for an India profile the Act's own erasure right sits against a "
        "DPDP Rules retention floor, and s. 12(1) makes that right exercisable 'in "
        "accordance with any requirement or procedure under any law for the time being "
        "in force', so the verdict is COMPATIBLE - the same ground the set already "
        "labels for s. 8(7)(a). **No engine code changed with those labels.** The "
        "measurement taken before them, on 16 expectations, is archived at "
        "`docs/results/eval_pre_adjudication_2026-12-01.md` (F1 68.1%, 4/17 exact), so "
        "the effect of the annotation is visible instead of implied.",
        "",
        "## What this does not measure",
        "",
        "- **End-to-end accuracy.** Retrieval is bypassed; the engine is handed the right "
        "predicates. A user typing a question also depends on retrieval and extraction.",
        "- **Calibration.** Confidence is a minimum of extraction confidence and an "
        "applicability constant; ECE needs more findings than this set has.",
        "- **Inter-annotator agreement.** Single annotator, so no kappa exists and none "
        "is reported.",
        "- **Anything outside the two implemented rules.** INDEPENDENT is never emitted, "
        "so a silent case is a lack of findings, not a positive assertion of independence.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--predicates",
        default="",
        help="predicate JSONL (default: data/processed/predicates.jsonl)",
    )
    parser.add_argument(
        "--today", default="", help="ISO date to reason as of (default: today)"
    )
    args = parser.parse_args(argv)

    predicates_path = (
        Path(args.predicates) if args.predicates else PROCESSED_DIR / "predicates.jsonl"
    )
    if not predicates_path.is_absolute():
        predicates_path = ROOT / predicates_path
    predicates: list[Predicate] = read_models(predicates_path, Predicate)
    today = date.fromisoformat(args.today) if args.today else date.today()

    cases = load_cases()
    result = score_cases(cases, predicates, today=today)

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "eval.json").write_text(
        json.dumps(result.as_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (RESULTS / "eval.md").write_text(
        markdown(result, predicates_path=predicates_path, today=today), encoding="utf-8"
    )

    overall = result.overall
    print(
        f"cases: {overall.cases}  expected findings: {overall.expected}  predicates: {result.predicates}"
    )
    for score in [overall] + [result.splits[name] for name in sorted(result.splits)]:
        print(
            f"  {score.split:<5} TP={score.tp} FP={score.fp_strict} "
            f"(dup {score.duplicates}) FN={score.fn} "
            f"P={pct(score.precision_strict)} R={pct(score.recall)} F1={pct(score.f1)} "
            f"exact={score.exact_cases}/{score.cases}"
        )
    blocked = sum(len(score.blocked) for score in result.cases)
    print(f"blocked expectations (missing/unusable input): {blocked}")
    print(f"wrote {RESULTS.relative_to(ROOT).as_posix()}/eval.md and eval.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
