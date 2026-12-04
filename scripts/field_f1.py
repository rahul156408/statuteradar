"""Field-level extraction F1 on a small gold sample (RUNBOOK section 3, M3).

    PYTHONPATH=src .venv/Scripts/python scripts/field_f1.py

Reads ``data/golden/fields.jsonl`` (40 provisions sampled every 50th row of
``data/processed/predicates.jsonl``) and compares the human labels to the
engine's extracted predicates on four fields: modality, action, data_category,
and whether a numeric constraint exists.

Writes ``docs/results/field_f1.md`` and ``docs/results/field_f1.json``.

The sample is 40 predicates from one annotator and is labelled as a sample in
both files. ``action`` uses a closed vocabulary of 17 values, so a constant
``process_personal_data`` predictor is reported as a baseline next to it.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.io_jsonl import read_models  # noqa: E402
from statuteradar.schemas import Predicate  # noqa: E402

GOLD = ROOT / "data" / "golden" / "fields.jsonl"
PRED_DEFAULT = ROOT / "data" / "processed" / "predicates.jsonl"
RESULTS = ROOT / "docs" / "results"
FIELDS = ["modality", "action", "data_category", "has_numeric"]


def load_gold(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def engine_field(pred: Predicate, field: str):
    if field == "modality":
        return pred.modality.value
    if field == "action":
        return pred.action.value
    if field == "data_category":
        return pred.data_category.value
    if field == "has_numeric":
        return pred.numeric is not None
    raise ValueError(field)


def macro_f1(gold: list, pred: list) -> tuple[float, dict]:
    classes = sorted(set(gold) | set(pred), key=lambda x: str(x))
    f1s = {}
    for c in classes:
        tp = sum(1 for g, p in zip(gold, pred) if g == c and p == c)
        fp = sum(1 for g, p in zip(gold, pred) if g != c and p == c)
        fn = sum(1 for g, p in zip(gold, pred) if g == c and p != c)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        f1s[str(c)] = (prec, rec, f1, tp, fp, fn)
    macro = sum(v[2] for v in f1s.values()) / len(f1s) if f1s else 0.0
    return macro, f1s


def score_field(gold_vals, pred_vals):
    n = len(gold_vals)
    acc = sum(1 for g, p in zip(gold_vals, pred_vals) if g == p) / n if n else 0.0
    macro, per_class = macro_f1(gold_vals, pred_vals)
    return {
        "n": n,
        "accuracy": round(acc, 4),
        "macro_f1": round(macro, 4),
        "per_class": {
            cls: {
                "precision": round(v[0], 4),
                "recall": round(v[1], 4),
                "f1": round(v[2], 4),
                "tp": v[3],
                "fp": v[4],
                "fn": v[5],
            }
            for cls, v in per_class.items()
        },
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", default="", help="gold fields JSONL")
    parser.add_argument("--predicates", default="", help="predicate JSONL")
    args = parser.parse_args(argv)

    gold_path = Path(args.gold) if args.gold else GOLD
    if not gold_path.is_absolute():
        gold_path = ROOT / gold_path
    pred_path = Path(args.predicates) if args.predicates else PRED_DEFAULT
    if not pred_path.is_absolute():
        pred_path = ROOT / pred_path

    gold_rows = load_gold(gold_path)
    preds: list[Predicate] = read_models(pred_path, Predicate)
    by_chunk: dict[str, list[Predicate]] = defaultdict(list)
    for p in preds:
        by_chunk[p.chunk_id].append(p)

    missing = []
    multi = []
    gold_vals = {f: [] for f in FIELDS}
    pred_vals = {f: [] for f in FIELDS}
    details = []
    for g in gold_rows:
        cid = g["chunk_id"]
        cands = by_chunk.get(cid, [])
        if not cands:
            missing.append(cid)
            continue
        if len(cands) > 1:
            multi.append(cid)
        pred = cands[0]
        details.append({"chunk_id": cid, "predicate_id": pred.predicate_id})
        for f in FIELDS:
            gold_vals[f].append(g[f] if f != "has_numeric" else bool(g[f]))
            pred_vals[f].append(engine_field(pred, f))

    # constant baseline for action: process_personal_data
    const_action = ["process_personal_data"] * len(gold_vals["action"])
    const_score = score_field(gold_vals["action"], const_action)

    results = {
        "n_gold": len(gold_rows),
        "n_scored": len(gold_vals["action"]),
        "n_missing_engine": len(missing),
        "n_multi_predicate": len(multi),
        "missing": missing,
        "multi": multi,
        "fields": {f: score_field(gold_vals[f], pred_vals[f]) for f in FIELDS},
        "baseline_constant_action": {
            "predictor": "process_personal_data",
            **const_score,
        },
    }

    # majority-class baseline per field (most common gold label) -- reported for context
    majority = {}
    for f in FIELDS:
        if gold_vals[f]:
            mc = Counter(gold_vals[f]).most_common(1)[0][0]
            maj_preds = [mc] * len(gold_vals[f])
            majority[f] = {
                "majority_class": str(mc),
                **score_field(gold_vals[f], maj_preds),
            }
    results["baseline_majority"] = majority

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "field_f1.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    def pct(x):
        return "n/a" if x is None else f"{x * 100:.1f}%"

    lines = [
        "# Field-level extraction F1 (M3) - sample",
        "",
        "Computed by `scripts/field_f1.py` from `data/golden/fields.jsonl` "
        f"({results['n_gold']} provisions sampled every 50th row of "
        "`data/processed/predicates.jsonl`) against "
        f"`{pred_path.relative_to(ROOT).as_posix()}`.",
        "",
        "**This is a sample, not a full measurement.** N = 40 predicates, one "
        "annotator, no second reviewer, no inter-annotator agreement. It is "
        "reported so M3 reads a number instead of `n/a`; it is not a claim "
        "that extraction is solved. The 7 curated rows are hand-fixes and are "
        "not part of this sample.",
        "",
        f"Scored {results['n_scored']} of {results['n_gold']} gold rows "
        f"({results['n_missing_engine']} had no engine predicate; "
        f"{results['n_multi_predicate']} had more than one engine predicate and "
        "the first was used).",
        "",
        "## Headline (engine vs. human gold)",
        "",
        "| field | N | accuracy | macro-F1 |",
        "| --- | --- | --- | --- |",
    ]
    for f in FIELDS:
        s = results["fields"][f]
        lines.append(
            f"| {f} | {s['n']} | {pct(s['accuracy'])} | {pct(s['macro_f1'])} |"
        )
    lines += [
        "",
        "## Per-class detail",
        "",
    ]
    for f in FIELDS:
        lines.append(f"### {f}")
        lines.append("")
        lines.append("| class | TP | FP | FN | precision | recall | F1 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for cls, v in sorted(results["fields"][f]["per_class"].items()):
            lines.append(
                f"| {cls} | {v['tp']} | {v['fp']} | {v['fn']} | "
                f"{pct(v['precision'])} | {pct(v['recall'])} | {pct(v['f1'])} |"
            )
        lines.append("")

    lines += [
        "## Baseline: constant `process_personal_data` predictor (action only)",
        "",
        "Because `action` uses a closed vocabulary of 17 values, a predictor that "
        "always emits `process_personal_data` is the trivial baseline and must be "
        "reported next to the engine.",
        "",
        f"| predictor | N | accuracy | macro-F1 |",
        f"| --- | --- | --- | --- |",
        f"| constant `process_personal_data` | {const_score['n']} | "
        f"{pct(const_score['accuracy'])} | {pct(const_score['macro_f1'])} |",
        "",
        "## Majority-class baseline (per field, for context)",
        "",
        "| field | majority class | N | accuracy | macro-F1 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for f in FIELDS:
        m = majority[f]
        lines.append(
            f"| {f} | {m['majority_class']} | {m['n']} | "
            f"{pct(m['accuracy'])} | {pct(m['macro_f1'])} |"
        )
    lines += [
        "",
        "## What this does not measure",
        "",
        "- Full-corpus extraction quality: 40 of 2,019 predicates (2.0%), sampled "
        "every 50th row so the sample is reproducible rather than hand-picked.",
        "- Inter-annotator agreement: single annotator, no kappa.",
        "- Fields outside the four above (actor, object_text, trigger, exceptions, "
        "numeric value/op, evidence grounding) - those are out of scope for this "
        "sample.",
        "- End-to-end accuracy: retrieval is bypassed and the scorer reads the "
        "extracted predicate directly.",
        "",
    ]
    (RESULTS / "field_f1.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"n_gold={results['n_gold']} n_scored={results['n_scored']}")
    for f in FIELDS:
        s = results["fields"][f]
        print(f"  {f}: acc={pct(s['accuracy'])} macroF1={pct(s['macro_f1'])}")
    print(
        f"  baseline constant action: acc={pct(const_score['accuracy'])} macroF1={pct(const_score['macro_f1'])}"
    )
    print(f"wrote {RESULTS.relative_to(ROOT).as_posix()}/field_f1.md and .json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
