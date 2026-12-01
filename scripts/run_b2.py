"""Phase 8b - the B2 baseline: retrieval similarity alone, scored by the same scorer.

    PYTHONPATH=src .venv/Scripts/python scripts/run_b2.py
    PYTHONPATH=src .venv/Scripts/python scripts/run_b2.py --label b2_nomic

Reads the golden cases, builds the same candidate pairs B1 was given, embeds each
provision with `nomic-embed-text` (cached, so a re-run is offline), and labels each
pair from the cosine similarity of its two texts. The threshold is chosen on dev
and applied unchanged; the whole-set best is reported separately as an upper bound
so nobody mistakes a bad threshold for a bad idea.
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
from statuteradar.eval import score_cases  # noqa: E402
from statuteradar.eval.retrieval import (  # noqa: E402
    EMBED_MODEL,
    auc,
    choose_rule,
    evaluate_rule,
    oracle_ceiling,
    pair_labels,
    score_all,
)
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


def load_chunks() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in PROCESSED_DIR.glob("*.chunks.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                out[row["chunk_id"]] = row["text"]
    return out


def load_json(name: str) -> dict | None:
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the retrieval-only baseline.")
    parser.add_argument("--label", default=None, help="output suffix for a re-run")
    parser.add_argument("--model", default=EMBED_MODEL, help="embedding model")
    args = parser.parse_args()

    cases = load_cases()
    predicates: list[Predicate] = read_models(
        PROCESSED_DIR / "predicates.jsonl", Predicate
    )
    chunks = load_chunks()

    print(f"embedding {len(cases)} cases with {args.model} ...", flush=True)
    pairs_by_case, scores_by_case = score_all(
        cases, predicates, chunks, model=args.model
    )
    pair_count = sum(len(pairs) for pairs in pairs_by_case.values())
    print(f"  {pair_count} candidate pairs across {len(cases)} cases", flush=True)

    dev = [case for case in cases if case.split == "dev"]
    test = [case for case in cases if case.split == "test"]
    rule, sweep = choose_rule(dev, pairs_by_case, scores_by_case, predicates)
    print(f"  dev-chosen rule: {rule.as_dict()}", flush=True)

    reports = evaluate_rule(cases, pairs_by_case, scores_by_case, rule)
    result = score_cases(cases, predicates, reports=reports)
    test_result = score_cases(test, predicates, reports=reports)
    dev_result = score_cases(dev, predicates, reports=reports)

    oracle_rule, oracle = oracle_ceiling(
        cases, pairs_by_case, scores_by_case, predicates
    )

    positives: list[float] = []
    negatives: list[float] = []
    unlabelled_pairs = 0
    ambiguous_pairs = 0
    # What each law pair is expected to be, per case. B2 scores a law pair by the
    # two provision texts alone, so its verdict for that pair cannot vary between
    # organisations - this table is where that becomes visible.
    pair_table: dict[frozenset, dict] = {}
    for case in cases:
        truth = pair_labels(case)
        for pair in pairs_by_case[case.case_id]:
            key = frozenset((pair.law_a, pair.law_b))
            entry = pair_table.setdefault(
                key,
                {
                    "names": f"{pair.law_a.value} vs {pair.law_b.value}",
                    "citations": f"{pair.citation_a} / {pair.citation_b}",
                    "similarity": scores_by_case[case.case_id][pair.key],
                    "conflict_cases": 0,
                    "compatible_cases": 0,
                    "unlabelled_cases": 0,
                    "ambiguous_cases": 0,
                },
            )
            if key not in truth:
                entry["unlabelled_cases"] += 1
                unlabelled_pairs += 1
                continue
            label = truth[key]
            if label is None:
                entry["ambiguous_cases"] += 1
                ambiguous_pairs += 1
                continue
            score = scores_by_case[case.case_id][pair.key]
            if label.value == "CONFLICT":
                entry["conflict_cases"] += 1
                positives.append(score)
            else:
                entry["compatible_cases"] += 1
                negatives.append(score)
    auc_high = auc(positives, negatives)
    # The fewest mistakes any labeler that sees only the two texts can make on
    # this set: for each law pair it must give one label to every case.
    error_floor = sum(
        min(entry["conflict_cases"], entry["compatible_cases"])
        for entry in pair_table.values()
    )
    mixed_pairs = sum(
        1
        for entry in pair_table.values()
        if entry["conflict_cases"] and entry["compatible_cases"]
    )

    engine = load_json("eval.json")
    b1 = load_json("baseline.json")

    suffix = f"_{args.label}" if args.label else ""
    out_md = RESULTS / f"retrieval{suffix}.md"
    out_json = RESULTS / f"retrieval{suffix}.json"

    overall = result.overall
    dev_scores = [row["f1"] for row in sweep]
    distinct_scores = len(
        {s for case_id in scores_by_case for s in scores_by_case[case_id].values()}
    )
    flat = max(dev_scores) - min(dev_scores) if dev_scores else 0.0

    lines = [
        "# B2 baseline - retrieval similarity, no reasoning",
        "",
        f"Computed {date.today().isoformat()} by `scripts/run_b2.py`, embeddings "
        f"`{args.model}` on CPU (768-d, cached in `var/llm_cache/embeddings.json`).",
        "",
        "Each candidate pair is the same erase/retain law pair B1 was asked about. B2 "
        "sees **only the two provision texts**: it embeds them, takes the cosine, and "
        "labels the pair from a threshold. It never reads the declared retention, so it "
        "cannot know whether the organisation keeps contact data for 180 days or 365.",
        "",
        "## Headline (scored by `eval.scorer`, identical rules for every row)",
        "",
        "| system | cases | expected | TP | FP | dup | unlabelled | FN | precision (all) | precision (labelled axes) | recall | F1 | exact cases |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    def row(name: str, score) -> str:
        return (
            f"| {name} | {score.cases} | {score.expected} | {score.tp} | "
            f"{score.fp_strict} | {score.duplicates} | {score.unlabelled} | {score.fn} | "
            f"{pct(score.precision_strict)} | {pct(score.precision_labelled)} | "
            f"{pct(score.recall)} | {pct(score.f1)} | {score.exact_cases}/{score.cases} |"
        )

    if engine:
        e = engine["overall"]
        lines.append(
            f"| engine | {e['cases']} | {e['expected_findings']} | {e['true_positives']} | "
            f"{e['false_positives']} | {e['duplicates']} | {e['unlabelled']} | "
            f"{e['false_negatives']} | {pct(e['precision_strict'])} | "
            f"{pct(e['precision_labelled'])} | {pct(e['recall'])} | {pct(e['f1'])} | "
            f"{e['exact_cases']}/{e['cases']} |"
        )
    if b1:
        b = b1["overall"]
        lines.append(
            f"| B1 (LLM-only, same pairs) | {b['cases']} | {b['expected_findings']} | "
            f"{b['true_positives']} | {b['false_positives']} | {b['duplicates']} | "
            f"{b['unlabelled']} | {b['false_negatives']} | {pct(b['precision_strict'])} | "
            f"{pct(b['precision_labelled'])} | {pct(b['recall'])} | {pct(b['f1'])} | "
            f"{b['exact_cases']}/{b['cases']} |"
        )
    lines.append(row("B2 (retrieval-only, dev threshold)", overall))
    tuned_same = abs((oracle["f1"] or 0.0) - (overall.f1 or 0.0)) < 1e-9
    lines += [
        "",
        f"Threshold `{rule.threshold:.4f}`, conflict when similarity is "
        f"{'at or above' if rule.conflict_when_high else 'below'} it - chosen on the "
        f"{len(dev)} dev cases by F1, then applied unchanged to all {len(cases)}. "
        f"Dev {pct(dev_result.overall.f1)}, test {pct(test_result.overall.f1)} "
        f"(test: TP {test_result.overall.tp}, FP {test_result.overall.fp_strict}, "
        f"FN {test_result.overall.fn}).",
        "",
        "### Why no threshold can help: the same law pair gets one verdict",
        "",
        "The candidate-pair rule picks one erasure provision and one retention floor per "
        "law pair, so a text-only baseline scores the *same two sentences* in every case. "
        "Its answer for a law pair is therefore identical for a company keeping contact "
        "data 180 days and one keeping it 365 - while the golden set expects opposite "
        "labels for exactly that pair. That is not a tuning problem, it is the absence of "
        "the variable the question is about.",
        "",
        "| law pair | similarity | expected CONFLICT (cases) | expected COMPATIBLE (cases) | B2 says | unavoidable errors |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key, entry in sorted(pair_table.items(), key=lambda kv: kv[1]["names"]):
        said = rule.label(entry["similarity"]).value
        floor_here = min(entry["conflict_cases"], entry["compatible_cases"])
        lines.append(
            f"| {entry['names']} ({entry['citations']}) | "
            f"{entry['similarity']:.4f} | {entry['conflict_cases']} | "
            f"{entry['compatible_cases']} | {said} | {floor_here} |"
        )
    lines += [
        "",
        f"**Error floor for any text-only labeler on these labels: {error_floor}."
        f"** That is the sum, over law pairs, of the minority label's case count: "
        f"{mixed_pairs} of {len(pair_table)} law pairs {'is' if mixed_pairs == 1 else 'are'} "
        "expected to be CONFLICT in some cases and COMPATIBLE in others, and one number "
        "per pair cannot be both. B2 "
        f"actually makes {overall.fp_strict + overall.fn} counted errors (FP+FN), so it "
        "loses more than the structural floor on top.",
        "",
        (
            f"The similarities themselves span only "
            f"{max(e['similarity'] for e in pair_table.values()) - min(e['similarity'] for e in pair_table.values()):.3f} "
            "across every law pair: statute text reads alike whatever it says, which is why "
            "the cosine is a blunt instrument even before the missing arithmetic."
            if len(pair_table) > 1
            else ""
        ),
        "",
        "### Two conventional checks, for completeness",
        "",
        f"- **Oracle threshold on the whole set**: `{oracle_rule.threshold:.4f}`, conflict "
        f"when similarity is "
        f"{'high' if oracle_rule.conflict_when_high else 'low'} gives F1 "
        f"**{pct(oracle['f1'])}** (P {pct(oracle['precision'])}, R {pct(oracle['recall'])}, "
        f"TP {oracle['tp']}, FP {oracle['fp']}, FN {oracle['fn']}). Chosen on the evaluation "
        "data itself, so it is an upper bound rather than a result."
        + (
            " The dev-chosen threshold reaches it, so the low score is not a "
            "fitting artifact - the ceiling itself is the problem."
            if tuned_same
            else " It beats the dev-chosen threshold, i.e. some fitting was involved."
        ),
        f"- **Threshold-free**: pair-level AUC of similarity as evidence of conflict is "
        f"**{auc_high if auc_high is None else round(auc_high, 3)}** over "
        f"{len(positives)} conflict-labelled and {len(negatives)} compatible-labelled law "
        f"pairs ({unlabelled_pairs} pairs on axes no case labels, {ambiguous_pairs} with "
        "contradictory labels, both excluded). "
        + (
            "Near 0.5, i.e. the cosine ranks the two kinds about equally well."
            if auc_high is None or 0.4 <= auc_high <= 0.6
            else (
                "Above 0.5, so similarity leans the right way but weakly."
                if auc_high > 0.6
                else "Below 0.5: the ranking points the wrong way. The pairs the labels "
                "call compatible are the ones that read most alike, so a cutoff that "
                "treats low similarity as conflict works only because most pairs are "
                "compatible - it is reading the base rate, not the law."
            )
        )
        + " It is a weaker argument than the table above: with these counts it only "
        "says the signals are not ordered, and the table says why no ordering could "
        "work.",
        "",
        f"### How much does the cutoff matter?" "",
        f"Across {len(sweep)} candidate thresholds the dev F1 spans "
        f"{pct(min(dev_scores) if dev_scores else None)} to "
        f"{pct(max(dev_scores) if dev_scores else None)} "
        f"(range {flat * 100:.1f} points), and the test split scores "
        f"{pct(test_result.overall.f1)} at the dev-chosen threshold. Those thresholds are "
        f"not {len(sweep)} independent settings: the whole set contains only "
        f"{distinct_scores} distinct similarity values, because the candidate rule hands "
        "the same provision pair to every case. Tuning it is therefore picking among a "
        "few discrete verdict tables rather than calibrating a continuous score, and the "
        "best of them is the ceiling above.",
        "",
    ]

    # Edges that round to the same 4-dp threshold are one row to a reader, even
    # when the underlying float differs by 1e-9.
    seen: set[tuple[float, bool]] = set()
    top: list[dict] = []
    for candidate in sorted(
        sweep, key=lambda r: (r["f1"], r["precision"]), reverse=True
    ):
        key = (round(candidate["threshold"], 4), candidate["conflict_when_high"])
        if key in seen:
            continue
        seen.add(key)
        top.append(candidate)
        if len(top) == 5:
            break
    lines += [
        "| dev threshold | conflict when | dev F1 | dev P | dev R |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in top:
        lines.append(
            f"| {r['threshold']:.4f} | "
            f"{'high' if r['conflict_when_high'] else 'low'} | {pct(r['f1'])} | "
            f"{pct(r['precision'])} | {pct(r['recall'])} |"
        )

    lines += [
        "",
        "## Per case",
        "",
        "| case | split | expected | B2 findings | matched | similarity range |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case_score in result.cases:
        sims = sorted(scores_by_case[case_score.case_id].values())
        span = f"{sims[0]:.3f}-{sims[-1]:.3f}" if sims else "-"
        lines.append(
            f"| {case_score.case_id} | {case_score.split} | {case_score.expected} | "
            f"{case_score.found} | {case_score.matched} | {span} |"
        )

    lines += [
        "",
        "## What the numbers say",
        "",
        f"B2 clears {overall.tp} of {overall.expected} labelled findings with "
        f"{overall.fp_strict} wrong ones, and gets {overall.silent_correct}/"
        f"{overall.silent_cases} of the no-finding cases right. Its recall comes from "
        "answering CONFLICT on almost every pair, which is the majority label here; its "
        "precision is what that costs. It does not fail because the embeddings are bad - "
        "it fails because the question is about an *order*: 180 days against 365 cannot "
        "be read off how alike two sentences sound, and the pairs that matter most are "
        "the ones that sound most alike.",
        "",
    ]

    if engine:
        lines += [
            f"For contrast, the engine on the same cases and the same scorer reaches "
            f"{pct(engine['overall']['f1'])} F1 with "
            f"{engine['overall']['true_positives']} correct findings. The gap between "
            f"{pct(overall.f1)} and {pct(engine['overall']['f1'])} is not model quality - "
            "it is whether the system represents the retention period at all.",
            "",
        ]

    lines += [
        "## What this baseline cannot show",
        "",
        "- It is not calibrated either: the cosine is not a probability, so no ECE is "
        "computable for it, and its `confidence` field is the raw similarity.",
        "- It is not a strawman by input: it receives the exact two provisions the engine "
        "compared, chosen by the same candidate-pair rule. A real RAG system would also "
        "have retrieval errors on top of this.",
        "- 17 cases is small. Every rate here moves a long way on one case; read the "
        "comparison as a direction, which is all the set can support.",
    ]

    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = result.as_dict()
    payload.update(
        {
            "embedding_model": args.model,
            "rule": rule.as_dict(),
            "error_floor_text_only": error_floor,
            "law_pairs": {
                ", ".join(sorted(law.value for law in key)): {
                    "citations": entry["citations"],
                    "similarity": round(entry["similarity"], 4),
                    "conflict_cases": entry["conflict_cases"],
                    "compatible_cases": entry["compatible_cases"],
                    "unlabelled_cases": entry["unlabelled_cases"],
                    "b2_label": rule.label(entry["similarity"]).value,
                }
                for key, entry in pair_table.items()
            },
            "dev_sweep": sweep,
            "oracle": {"rule": oracle_rule.as_dict(), **oracle},
            "auc_similarity_as_conflict": auc_high,
            "pair_counts": {
                "candidate_pairs": pair_count,
                "conflict_pairs": len(positives),
                "compatible_pairs": len(negatives),
                "unlabelled_pairs": unlabelled_pairs,
                "ambiguous_pairs": ambiguous_pairs,
            },
            "test_split": {
                "f1": test_result.overall.f1,
                "precision": test_result.overall.precision_strict,
                "recall": test_result.overall.recall,
            },
        }
    )
    out_json.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"\nB2: TP={overall.tp} FP={overall.fp_strict} FN={overall.fn} "
        f"P={pct(overall.precision_strict)} R={pct(overall.recall)} F1={pct(overall.f1)} "
        f"| oracle F1={pct(oracle['f1'])} | AUC={auc_high and round(auc_high, 3)}"
    )
    print(f"wrote {out_md.relative_to(ROOT)} and {out_json.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
