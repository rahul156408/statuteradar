"""Phase 4 add-on - Cohen's kappa from two annotation label files.

    # real second annotator
    PYTHONPATH=src .venv/Scripts/python scripts/cohen_kappa.py \\
        --a data/annotation/annotator_a.jsonl \\
        --b data/annotation/labels_annotator_b.jsonl

    # prove the pipeline on the existing cases (synthetic second annotator)
    PYTHONPATH=src .venv/Scripts/python scripts/cohen_kappa.py --demo

Writes ``docs/results/kappa.md`` and ``kappa.json`` for a real pair of files.
``--demo`` writes ``kappa_demo.md`` / ``kappa_demo.json`` instead, with a title
that says what it is: there is still one human annotator, so the demo measures
the script, not agreement between two people.

The statistic and its limits live in ``statuteradar/eval/agreement.py``; this
file only reads, checks and prints. Every number is printed with its N.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.annotation import UNSURE, read_jsonl, write_jsonl  # noqa: E402
from statuteradar.eval.agreement import AgreementReport, compare  # noqa: E402

A_DEFAULT = ROOT / "data" / "annotation" / "annotator_a.jsonl"
RESULTS = ROOT / "docs" / "results"

#: Documented flips for ``--demo``. Each is a deliberate misreading a second
#: annotator plausibly makes, so the demo exercises every branch of the metric:
#: a flipped verdict on a cell, a flipped verdict that changes the case-level
#: answer, and one abstention.
DEMO_FLIPS = {
    # one day short of the floor: annotator B rounds it up
    "case_boundary_364d|GDPR Art. 17(1)(a)|DPDP Rules 2025, r. 8(3)": "COMPATIBLE",
    # equality with the floor: annotator B reads zero margin as a conflict
    "case_traffic_at_floor_365d|GDPR Art. 17(1)(a)|DPDP Rules 2025, r. 8(3)": "CONFLICT",
    # CCPA deletion duty against the floor: annotator B reads the pair as silent
    "case_ccpa_support_90d|CCPA s. 1798.105(a)|DPDP Rules 2025, r. 8(3)": "INDEPENDENT",
    # the Act's own erasure right: annotator B cannot decide
    "case_gdpr_withdrawal_credentials_60d|DPDP Act 2023, s. 12(1)|DPDP Rules 2025, r. 8(3)": UNSURE,
    # wide margin, still flipped: proves a long margin does not force agreement
    "case_health_2555d|DPDP Act 2023, s. 12(1)|DPDP Rules 2025, r. 8(3)": "CONFLICT",
}


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _kappa_cell(kappa) -> str:
    return "n/a" if kappa.value is None else f"{kappa.value:.4f}"


def markdown(
    report: AgreementReport, *, today: date, demo: bool, a_path: Path, b_path: Path
) -> str:
    items, cases, coverage = report.items, report.cases, report.coverage
    title = (
        "# Inter-annotator agreement (pipeline check)"
        if demo
        else ("# Inter-annotator agreement - Cohen's kappa")
    )
    lines: list[str] = [title, ""]
    if demo:
        lines += [
            "**Not a measurement.** This run pairs annotator A with a synthetic copy of "
            "annotator A's own labels, flipped at five documented cells "
            "(`DEMO_FLIPS` in `scripts/cohen_kappa.py`). It exists to prove the kit and "
            "the metric work end to end on the existing 17 cases. The project still has "
            "one human annotator, so no agreement between two people has been measured "
            "and none should be quoted from this file.",
            "",
        ]
    else:
        lines += [
            f"Computed {today.isoformat()} by `scripts/cohen_kappa.py` from "
            f"`{a_path.name}` and `{b_path.name}`. Two independent label files over the "
            "same cells; agreement is reported, not adjudicated away.",
            "",
        ]

    lines += [
        "## Headline",
        "",
        "| metric | N | agreed | p(observed) | p(expected) | kappa |",
        "| --- | --- | --- | --- | --- | --- |",
        f"| item verdict (3 classes) | {items.n} | {items.agreed} | "
        f"{_pct(items.observed)} | {_pct(items.expected)} | {_kappa_cell(items)} |",
        f"| case has a CONFLICT (binary) | {cases.n} | {cases.agreed} | "
        f"{_pct(cases.observed)} | {_pct(cases.expected)} | {_kappa_cell(cases)} |",
        "",
    ]
    for kappa in (items, cases):
        if kappa.reason:
            lines += [f"- **{kappa.name}**: {kappa.reason}", ""]
    lines += [
        "A kappa of 1.0 is perfect agreement, 0 is chance-level, below 0 is worse than "
        "chance. With this N the interval is wide; the value is a diagnostic, not a "
        "reliability claim.",
        "",
        "## Item confusion matrix",
        "",
        "Rows are annotator A, columns annotator B.",
        "",
        "| A \\\\ B | " + " | ".join(items.labels) + " | A total |",
        "| --- | " + " | ".join("---" for _ in items.labels) + " | --- |",
    ]
    for label in items.labels:
        row = [str(items.matrix[label][other]) for other in items.labels]
        lines.append(
            f"| **{label}** | " + " | ".join(row) + f" | {items.totals_a[label]} |"
        )
    lines.append(
        "| **B total** | "
        + " | ".join(str(items.totals_b[label]) for label in items.labels)
        + f" | {items.n} |"
    )

    lines += [
        "",
        "## Coverage",
        "",
        f"- annotator A: {coverage.items_a} rows over {coverage.cases_a} cases",
        f"- annotator B: {coverage.items_b} rows over {coverage.cases_b} cases",
        f"- matched on item id: {coverage.matched}",
        f"- excluded as not comparable (no data category in `ExpectedFinding`): "
        f"{len(coverage.not_comparable)}",
    ]
    if coverage.only_a:
        lines.append(f"- in A only: {len(coverage.only_a)} - {coverage.only_a}")
    if coverage.only_b:
        lines.append(f"- in B only: {len(coverage.only_b)} - {coverage.only_b}")
    if coverage.unlabelled_b:
        lines.append(f"- unlabelled in B: {len(coverage.unlabelled_b)}")
    lines += [
        "",
        f"UNSURE cells removed before the arithmetic: {items.excluded}. They are also "
        "why the case-level N can be smaller than the item N: a case with an abstention "
        "has no decidable 'contains a conflict' value.",
        "",
    ]
    if report.items_skipped_cases:
        lines += [
            f"Cases left out of the case-level metric because a cell is unlabelled or "
            f"UNSURE ({len(report.items_skipped_cases)}): "
            + ", ".join(f"`{case}`" for case in report.items_skipped_cases),
            "",
        ]
    lines += [
        "## Where the files disagree",
        "",
    ]
    if report.disagreements:
        lines += [
            "| case | cell | A | B | B's note |",
            "| --- | --- | --- | --- | --- |",
        ]
        for row in report.disagreements:
            cell = f"{row['provision_a']} vs {row['provision_b']}"
            if row["data_category"]:
                cell += f" ({row['data_category']})"
            note = (row.get("note_b") or "").replace("|", "/")[:120]
            lines.append(
                f"| `{row['case_id']}` | {cell} | {row['annotator_a']} | "
                f"{row['annotator_b']} | {note or '-'} |"
            )
    else:
        lines.append("None: the two files agree on every comparable cell.")
    lines += [
        "",
        "## What this does not measure",
        "",
        "- **Correctness.** Two annotators can share a misreading. The three premises "
        "in `docs/GOLDEN_GUIDE.md` section 5 (the floor reading, the EU-only carve-out, "
        "the Rules' commencement date) need a supervisor or lawyer, not a peer.",
        "- **Axis coverage.** The worksheet lists the axes annotator A already "
        "enumerated, so a law pair nobody labelled is still unmeasured - the same gap "
        "`docs/results/eval.md` reports as *unlabelled*.",
        f"- **Stability.** {items.n} comparable cells and {cases.n} comparable cases is "
        "a small sample; treat the value as a direction, not a grade.",
        "",
    ]
    return "\n".join(lines)


def demo_b_rows(a_rows: list[dict]) -> list[dict]:
    """Annotator A's labels with the documented flips applied - pipeline test only."""

    rows = []
    for row in a_rows:
        if not row.get("comparable", True) or row.get("label") is None:
            continue
        key = f"{row['case_id']}|{row['provision_a']}|{row['provision_b']}"
        label = DEMO_FLIPS.get(key, row["label"])
        rows.append(
            {
                "annotator": "annotator_b_demo",
                "item_id": row["item_id"],
                "alias": row["alias"],
                "label": label,
                "notes": (
                    "synthetic flip for the pipeline check"
                    if label != row["label"]
                    else ""
                ),
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--a", default=str(A_DEFAULT), help="annotator A label file")
    parser.add_argument("--b", default="", help="annotator B label file")
    parser.add_argument(
        "--demo", action="store_true", help="synthetic second annotator"
    )
    parser.add_argument("--today", default="", help="ISO date for the report header")
    parser.add_argument("--out-dir", default=str(RESULTS))
    args = parser.parse_args(argv)

    a_path = Path(args.a)
    if not a_path.is_absolute():
        a_path = ROOT / a_path
    a_rows = read_jsonl(a_path)

    if args.demo:
        b_rows = demo_b_rows(a_rows)
        b_path = ROOT / "var" / "annotation" / "annotator_b_demo.jsonl"
        write_jsonl(b_path, b_rows)
        names = ("annotator_a", "annotator_b_demo (synthetic)")
    else:
        if not args.b:
            parser.error("--b is required unless --demo is given")
        b_path = Path(args.b)
        if not b_path.is_absolute():
            b_path = ROOT / b_path
        b_rows = read_jsonl(b_path)
        names = (
            a_rows[0].get("annotator", "annotator_a") if a_rows else "annotator_a",
            b_rows[0].get("annotator", "annotator_b") if b_rows else "annotator_b",
        )

    report = compare(a_rows, b_rows, annotators=names)
    today = date.fromisoformat(args.today) if args.today else date.today()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "kappa_demo" if args.demo else "kappa"
    (out_dir / f"{stem}.json").write_text(
        json.dumps(report.as_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (out_dir / f"{stem}.md").write_text(
        markdown(report, today=today, demo=args.demo, a_path=a_path, b_path=b_path),
        encoding="utf-8",
    )

    items, cases = report.items, report.cases
    print(
        f"items: N={items.n} agreed={items.agreed} kappa={_kappa_cell(items)}"
        f"  (UNSURE excluded: {items.excluded})"
    )
    print(
        f"cases: N={cases.n} agreed={cases.agreed} kappa={_kappa_cell(cases)}"
        f"  ({_pct(cases.observed)} observed)"
    )
    print(f"disagreements: {len(report.disagreements)}")
    for kappa in (items, cases):
        if kappa.reason:
            print(f"  {kappa.name}: {kappa.reason}")
    print(f"wrote {out_dir.relative_to(ROOT).as_posix()}/{stem}.md and {stem}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
