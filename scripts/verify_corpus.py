"""Re-verify the merged corpus: schema + evidence grounding over every row.

    PYTHONPATH=src .venv/Scripts/python scripts/verify_corpus.py

Writes ``docs/results/extraction_validation.md`` and ``.json``. Read-only over
``data/processed``: no extraction, no rewriting of predicates.

The checks are the ones Phase 3 ran at extraction time, re-run over the corpus
as it exists after the v1.1 merge, which mixes v1.0, v1.1 and curated rows:

1. every line parses as the frozen ``Predicate`` model;
2. the chunk it names exists and its law/citation agree with the chunk header;
3. the evidence quote is still an exact substring of that chunk (``ground``);
4. the stored char offsets point at that quote, not somewhere else;
5. predicate ids are unique.

A check that cannot be evaluated (the row did not parse, or its chunk is
missing) is counted as *not evaluated*, never as passing.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.extract.grounding import ground  # noqa: E402
from statuteradar.schemas import Chunk, Predicate  # noqa: E402

RESULTS = ROOT / "docs" / "results"
PROCESSED = ROOT / "data" / "processed"
MAX_EXAMPLES = 8


def read_rows(path: Path) -> list[dict]:
    rows: list[dict] = []
    text = path.read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:  # pragma: no cover - defensive
            raise ValueError(f"{path}:{line_no} is not valid JSON: {exc}") from exc
    return rows


class Check:
    """One named check, with its evaluated/failed counts and sample failures."""

    def __init__(self, name: str, note: str) -> None:
        self.name = name
        self.note = note
        self.evaluated = 0
        self.failed = 0
        self.examples: list[str] = []

    def record(self, ok: bool, example: str = "") -> None:
        self.evaluated += 1
        if ok:
            return
        self.failed += 1
        if example and len(self.examples) < MAX_EXAMPLES:
            self.examples.append(example)

    def skip(self) -> None:
        self.evaluated += 0  # explicit: unevaluated is not a pass

    def as_dict(self) -> dict:
        return {
            "check": self.name,
            "note": self.note,
            "evaluated": self.evaluated,
            "failed": self.failed,
            "examples": self.examples,
        }


def load_chunks(path: Path) -> tuple[dict[str, Chunk], Check]:
    check = Check("chunk rows parse and hash", "sha256 of text must match")
    chunks: dict[str, Chunk] = {}
    for row in read_rows(path):
        try:
            chunk = Chunk.model_validate(row)
        except Exception as exc:  # pydantic ValidationError
            check.record(False, f"{row.get('chunk_id', '?')}: {exc}")
            continue
        check.record(True)
        chunks[chunk.chunk_id] = chunk
    return chunks, check


def verify(
    predicate_rows: list[dict], chunks: dict[str, Chunk]
) -> tuple[list[Check], dict]:
    schema = Check("parses as Predicate", "frozen schema, extra keys forbidden")
    duplicate = Check("predicate_id unique", "one id cannot name two rows")
    chunk_ok = Check("chunk_id resolves", "the cited chunk must exist")
    law_ok = Check("law matches chunk", "predicate law == chunk law")
    citation_ok = Check(
        "citation matches chunk", "predicate citation == chunk citation"
    )
    grounded = Check("evidence quote is a substring", "grounding.ground(), exact")
    offsets = Check(
        "stored offsets land on the quote", "recomputed by us, not the model"
    )

    seen_ids: Counter[str] = Counter()
    versions: Counter[str] = Counter()
    models: Counter[str] = Counter()
    per_law: Counter[str] = Counter()
    covered: set[str] = set()
    rows_per_chunk: Counter[str] = Counter()
    reviewed = 0

    for index, row in enumerate(predicate_rows, start=1):
        try:
            pred = Predicate.model_validate(row)
        except Exception as exc:
            schema.record(False, f"line {index}: {exc}")
            # Every downstream check is unevaluated for this row.
            for check in (duplicate, chunk_ok, law_ok, citation_ok, grounded, offsets):
                check.skip()
            continue
        schema.record(True)
        reviewed += int(pred.human_reviewed)
        versions[pred.extraction.prompt_version] += 1
        models[pred.extraction.model] += 1
        per_law[pred.law.value] += 1
        seen_ids[pred.predicate_id] += 1
        rows_per_chunk[pred.chunk_id] += 1

        duplicate.record(seen_ids[pred.predicate_id] == 1, pred.predicate_id)

        chunk = chunks.get(pred.chunk_id)
        chunk_ok.record(chunk is not None, pred.predicate_id)
        if chunk is None:
            law_ok.skip()
            citation_ok.skip()
            grounded.skip()
            offsets.skip()
            continue

        covered.add(chunk.chunk_id)
        law_ok.record(pred.law is chunk.law, f"{pred.predicate_id} vs {chunk.chunk_id}")
        citation_ok.record(
            pred.citation == chunk.citation,
            f"{pred.predicate_id}: '{pred.citation}' != '{chunk.citation}'",
        )

        result = ground(pred.evidence.quote, chunk.text)
        grounded.record(result.ok, f"{pred.predicate_id}: {result.reason}")
        if not result.ok:
            offsets.skip()
            continue
        offsets.record(
            pred.evidence.char_start == result.char_start
            and pred.evidence.char_end == result.char_end,
            f"{pred.predicate_id}: stored "
            f"{pred.evidence.char_start}-{pred.evidence.char_end}, "
            f"found {result.char_start}-{result.char_end}",
        )

    checks = [schema, duplicate, chunk_ok, law_ok, citation_ok, grounded, offsets]
    detail = {
        "rows": len(predicate_rows),
        "prompt_versions": dict(sorted(versions.items())),
        "models": dict(sorted(models.items())),
        "per_law": dict(sorted(per_law.items())),
        "human_reviewed": reviewed,
        "chunks_total": len(chunks),
        "chunks_covered": len(covered),
        "chunks_uncovered": len(chunks) - len(covered),
        "chunks_with_multiple_predicates": sum(
            1 for count in rows_per_chunk.values() if count > 1
        ),
        "max_predicates_per_chunk": max(rows_per_chunk.values(), default=0),
    }
    return checks, detail


def markdown(
    checks: list[Check],
    chunk_check: Check,
    detail: dict,
    *,
    predicates_path: Path,
    chunks_path: Path,
    today: date,
) -> str:
    def rel(path: Path) -> str:
        return path.relative_to(ROOT).as_posix()

    total_failed = sum(c.failed for c in checks) + chunk_check.failed
    rows = detail["rows"]
    lines = [
        "# Corpus verification - merged predicate corpus",
        "",
        f"Computed {today.isoformat()} by `scripts/verify_corpus.py` over "
        f"`{rel(predicates_path)}` ({rows} rows) and `{rel(chunks_path)}` "
        f"({detail['chunks_total']} chunks).",
        "",
        "Read-only: no extraction was run and no predicate row was edited. These are "
        "the Phase 3 checks (schema, evidence substring, offsets) re-applied to the "
        "corpus as merged, which mixes prompt versions. A check that could not be "
        "evaluated is counted as *not evaluated*, never as a pass.",
        "",
        "## Headline",
        "",
        f"**{total_failed} failing checks** across {rows} rows and "
        f"{detail['chunks_total']} chunks.",
        "",
        "| check | rows checked | failed |",
        "| --- | --- | --- |",
    ]
    for check in [chunk_check, *checks]:
        lines.append(f"| {check.name} | {check.evaluated} | {check.failed} |")

    lines += ["", "Notes on each check:", ""]
    for check in [chunk_check, *checks]:
        lines.append(f"- **{check.name}** - {check.note}.")
    lines.append("")

    if total_failed:
        lines += ["## Failures", ""]
        for check in [chunk_check, *checks]:
            if not check.failed:
                continue
            lines.append(f"### {check.name} ({check.failed})")
            lines.append("")
            for example in check.examples:
                lines.append(f"- `{example}`")
            if check.failed > len(check.examples):
                lines.append(f"- ... and {check.failed - len(check.examples)} more")
            lines.append("")
    else:
        lines += [
            "## Failures",
            "",
            "None. Every row that parsed also resolved to an existing chunk, agreed "
            "with that chunk's law and citation, carried an evidence quote that is a "
            "literal substring of the chunk text, and stored offsets pointing at that "
            "quote.",
            "",
        ]

    lines += [
        "## Composition",
        "",
        "| prompt version | rows |",
        "| --- | --- |",
    ]
    for version, count in detail["prompt_versions"].items():
        lines.append(f"| {version} | {count} |")
    lines += ["", "| law | rows |", "| --- | --- |"]
    for law, count in detail["per_law"].items():
        lines.append(f"| {law} | {count} |")
    lines += [
        "",
        "| model | rows |",
        "| --- | --- |",
    ]
    for model, count in detail["models"].items():
        lines.append(f"| `{model}` | {count} |")
    lines += [
        "",
        f"Human-reviewed rows: {detail['human_reviewed']} of {rows}.",
        "",
        "## Coverage",
        "",
        "| quantity | value |",
        "| --- | --- |",
        f"| chunks in corpus | {detail['chunks_total']} |",
        f"| chunks with a predicate | {detail['chunks_covered']} |",
        f"| chunks with none | {detail['chunks_uncovered']} |",
        f"| chunks with more than one predicate | "
        f"{detail['chunks_with_multiple_predicates']} |",
        f"| max predicates on one chunk | {detail['max_predicates_per_chunk']} |",
        "",
        "This is integrity of the rows that exist, not extraction quality: it says "
        "nothing about whether the right obligation was read out of a provision. "
        "Field-level extraction F1 is now measured on a 40-predicate sample: see "
        "`docs/results/field_f1.md` (`scripts/field_f1.py`). It is a sample, not "
        "a full measurement.",
        "",
        "## Reproduce",
        "",
        "```bash",
        "cd statuteradar-r",
        "PYTHONPATH=src .venv/Scripts/python scripts/verify_corpus.py",
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--predicates", type=Path, default=PROCESSED / "predicates.jsonl"
    )
    parser.add_argument("--chunks", type=Path, default=PROCESSED / "chunks.jsonl")
    parser.add_argument("--out-dir", type=Path, default=RESULTS)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    chunks, chunk_check = load_chunks(args.chunks)
    checks, detail = verify(read_rows(args.predicates), chunks)

    failures = sum(c.failed for c in checks) + chunk_check.failed
    payload = {
        "computed_on": args.today.isoformat(),
        "predicates": args.predicates.relative_to(ROOT).as_posix(),
        "chunks": args.chunks.relative_to(ROOT).as_posix(),
        "checks": [chunk_check.as_dict(), *[c.as_dict() for c in checks]],
        "failures": failures,
        **detail,
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    md_path = args.out_dir / "extraction_validation.md"
    json_path = args.out_dir / "extraction_validation.json"
    md_path.write_text(
        markdown(
            checks,
            chunk_check,
            detail,
            predicates_path=args.predicates,
            chunks_path=args.chunks,
            today=args.today,
        ),
        encoding="utf-8",
        newline="\n",
    )
    json_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(f"rows: {detail['rows']}  chunks: {detail['chunks_total']}")
    for check in [chunk_check, *checks]:
        print(
            f"  {check.name:<38} {check.evaluated:>5} checked  {check.failed:>3} failed"
        )
    print(f"  {'TOTAL':<38} {'':>5}          {failures:>3} failed")
    print(f"wrote {md_path.relative_to(ROOT).as_posix()}")
    print(f"wrote {json_path.relative_to(ROOT).as_posix()}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
