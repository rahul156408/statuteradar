"""Phase 8b - the B2 baseline: retrieval similarity, with the reasoning removed.

B1 gave the model the texts and asked it to reason; this baseline does not even
ask. It is the retrieval half of RAG on its own: embed each provision, take the
cosine between the two, and call the pair CONFLICT when that similarity clears a
threshold. That is what "embedding-only" means in `docs/PLAN.md`, and it is a
fair representation of a naive pipeline that retrieves two relevant passages and
lets their closeness stand in for a verdict.

The point of measuring it is one sentence: **similarity has no order relation.**
Two provisions can be maximally similar - they are both about erasure, both about
personal data, both about the same subject - and still be incompatible, because
one says "by day 180" and the other says "not before day 365". A cosine cannot
represent that difference, and the numbers here show what that costs.

Three honest guards on the measurement
--------------------------------------
1. **Threshold on dev, report on test.** The threshold is chosen by the same
   case-level F1 the engine is judged by, on the dev split only, then applied
   unchanged. Picking it on all 17 cases would be fitting the test set.
2. **An oracle ceiling.** The best F1 reachable by *any* threshold, both
   directions, chosen on the whole set, is reported alongside. If that ceiling is
   low, the failure is not a tuning artifact - no threshold rescues the signal.
3. **A threshold-free number.** Pair-level AUC over the labelled pairs, so the
   conclusion does not rest on one chosen cutoff. With this few pairs it is
   reported with its N and read as a direction, not a precise quantity.
"""

from __future__ import annotations

import hashlib
import json
import math
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from statuteradar.config import CACHE_DIR, OLLAMA_HOST
from statuteradar.eval.baseline import CandidatePair, candidate_pairs
from statuteradar.schemas import (
    Finding,
    FindingCategory,
    GoldenCase,
    Label,
    Predicate,
    ProofStep,
    ProvisionRef,
    Report,
)

EMBED_MODEL = "nomic-embed-text"
EMBED_CACHE = CACHE_DIR / "embeddings.json"


# --------------------------------------------------------------------------- #
# Embeddings
# --------------------------------------------------------------------------- #
def _load_cache() -> dict[str, list[float]]:
    if not EMBED_CACHE.exists():
        return {}
    try:
        return json.loads(EMBED_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(cache: Mapping[str, list[float]]) -> None:
    EMBED_CACHE.parent.mkdir(parents=True, exist_ok=True)
    EMBED_CACHE.write_text(json.dumps(cache), encoding="utf-8")


def _key(text: str, model: str) -> str:
    return hashlib.sha256(f"{model}\n{text}".encode("utf-8")).hexdigest()


def embed(text: str, *, model: str = EMBED_MODEL) -> list[float]:
    """One embedding, cached on disk by content hash.

    The cache is not an optimisation detail: an embedding baseline whose vectors
    change between runs would make its own numbers unreproducible.
    """
    cache = _load_cache()
    key = _key(text, model)
    if key in cache:
        return cache[key]
    body = json.dumps({"model": model, "prompt": text}).encode("utf-8")
    request = urllib.request.Request(
        f"{OLLAMA_HOST}/api/embeddings",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        vector = json.loads(response.read())["embedding"]
    cache[key] = vector
    _save_cache(cache)
    return vector


def cosine(a: Iterable[float], b: Iterable[float]) -> float:
    a = list(a)
    b = list(b)
    if len(a) != len(b):
        raise ValueError(f"embedding size mismatch: {len(a)} vs {len(b)}")
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    if norm == 0:
        return 0.0
    return dot / norm


def similarity(pair: CandidatePair, *, model: str = EMBED_MODEL) -> float:
    """How alike the two provisions read - the baseline's whole input.

    The profile is deliberately absent. A retrieval system that compared "180
    days" with "365 days" would be doing the symbolic step, which is precisely
    what this baseline must not have.
    """
    return cosine(embed(pair.text_a, model=model), embed(pair.text_b, model=model))


# --------------------------------------------------------------------------- #
# Predicting
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Rule:
    """A threshold and which side of it means conflict."""

    threshold: float
    conflict_when_high: bool = True

    def label(self, score: float) -> Label:
        high = score >= self.threshold
        if high is self.conflict_when_high:
            return Label.CONFLICT
        return Label.COMPATIBLE

    def as_dict(self) -> dict:
        return {
            "threshold": round(self.threshold, 4),
            "conflict_when": (
                "high similarity" if self.conflict_when_high else "low similarity"
            ),
        }


def findings_for(
    pairs: Iterable[CandidatePair], scores: Mapping[str, float], rule: Rule
) -> list[Finding]:
    """One finding per pair, labelled by the rule and nothing else."""
    findings: list[Finding] = []
    for index, pair in enumerate(pairs, start=1):
        score = scores[pair.key]
        label = rule.label(score)
        findings.append(
            Finding(
                finding_id=f"f_b2_{index:03d}",
                category=FindingCategory.ERASURE_VS_RETENTION,
                label=label,
                confidence=round(score, 4),
                confidence_components={"cosine_similarity": round(score, 4)},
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
                            "B2 baseline: this label is the cosine similarity of the two "
                            "provision texts and a threshold. The declared retention was "
                            "never read, so no comparison of the two periods took place."
                        ),
                        values=[label.value, f"similarity={score:.4f}"],
                        citations=[pair.citation_a, pair.citation_b],
                    )
                ],
                explanation=(
                    f"B2 baseline answer for {pair.citation_a} against {pair.citation_b}: "
                    f"cosine similarity {score:.3f}, threshold {rule.threshold:.3f} "
                    f"({'conflict' if rule.conflict_when_high else 'compatible'} above it)."
                ),
                human_review_required=True,
            )
        )
    return findings


def report_for(case: GoldenCase, findings: list[Finding]) -> Report:
    from datetime import datetime, timezone

    return Report(
        report_id=f"rpt_b2_{case.case_id}",
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        tool_version="b2-retrieval-baseline",
        profile_id=case.profile.profile_id,
        profile_sha256="0" * 64,
        findings=findings,
    )


# --------------------------------------------------------------------------- #
# Pair-level truth, for AUC
# --------------------------------------------------------------------------- #
def pair_labels(case: GoldenCase) -> dict[frozenset, Label | None]:
    """The label the annotators gave each law pair, or None where the pair is
    unlabelled or carries contradictory labels.

    Only erasure-vs-retention expectations can label a candidate pair; the
    children-consent family is a different axis and never applies here.
    """
    out: dict[frozenset, set[Label]] = {}
    for expected in case.expected:
        if expected.category is not FindingCategory.ERASURE_VS_RETENTION:
            continue
        out.setdefault(frozenset((expected.law_a, expected.law_b)), set()).add(
            expected.label
        )
    return {key: (next(iter(v)) if len(v) == 1 else None) for key, v in out.items()}


def auc(positives: list[float], negatives: list[float]) -> float | None:
    """Rank AUC with ties counted as half, so no external dependency is needed."""
    if not positives or not negatives:
        return None
    wins = 0.0
    for p in positives:
        for n in negatives:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / (len(positives) * len(negatives))


# --------------------------------------------------------------------------- #
# Choosing the threshold
# --------------------------------------------------------------------------- #
def candidate_rules(scores: Iterable[float]) -> list[Rule]:
    """Every threshold the data can distinguish, in both directions."""
    values = sorted(set(scores))
    if not values:
        return []
    # A threshold above the maximum is reachable too, and means "nothing is
    # conflict" (or, inverted, "everything is").
    edges = [values[0] - 1e-9] + values + [values[-1] + 1e-9]
    return [Rule(t, high) for t in edges for high in (True, False)]


def evaluate_rule(
    cases: Iterable[GoldenCase],
    pairs_by_case: Mapping[str, list[CandidatePair]],
    scores_by_case: Mapping[str, Mapping[str, float]],
    rule: Rule,
) -> dict[str, Report]:
    reports: dict[str, Report] = {}
    for case in cases:
        pairs = pairs_by_case.get(case.case_id, [])
        findings = findings_for(pairs, scores_by_case[case.case_id], rule)
        reports[case.case_id] = report_for(case, findings)
    return reports


def choose_rule(
    dev_cases: Iterable[GoldenCase],
    pairs_by_case: Mapping[str, list[CandidatePair]],
    scores_by_case: Mapping[str, Mapping[str, float]],
    predicates: list[Predicate],
) -> tuple[Rule, list[dict]]:
    """Pick the dev-best rule, tie-broken toward precision.

    Returned with the full sweep so the report can show how flat or spiky the
    surface is: a baseline that only works at one magic threshold is not a
    baseline, it is a lottery ticket.
    """
    from statuteradar.eval.scorer import score_cases

    dev = list(dev_cases)
    best: tuple[tuple[float, float, int], Rule] | None = None
    sweep: list[dict] = []
    all_scores = [
        s for case_id in scores_by_case for s in scores_by_case[case_id].values()
    ]
    for rule in candidate_rules(all_scores):
        reports = evaluate_rule(dev, pairs_by_case, scores_by_case, rule)
        result = score_cases(dev, predicates, reports=reports)
        overall = result.overall
        f1 = overall.f1 or 0.0
        precision = overall.precision_strict or 0.0
        rank = (f1, precision, -overall.found)
        sweep.append(
            {
                "threshold": round(rule.threshold, 4),
                "conflict_when_high": rule.conflict_when_high,
                "f1": f1,
                "precision": precision,
                "recall": overall.recall or 0.0,
            }
        )
        if best is None or rank > best[0]:
            best = (rank, rule)
    assert best is not None, "no thresholds to choose between"
    return best[1], sweep


def oracle_ceiling(
    cases: Iterable[GoldenCase],
    pairs_by_case: Mapping[str, list[CandidatePair]],
    scores_by_case: Mapping[str, Mapping[str, float]],
    predicates: list[Predicate],
) -> tuple[Rule, dict]:
    """The best rule on the evaluation set itself - an upper bound, not a result.

    Reported so a reader can see the difference between "we picked a bad
    threshold" and "no threshold works".
    """
    from statuteradar.eval.scorer import score_cases

    cases = list(cases)
    best: tuple[tuple[float, float, int], Rule, dict] | None = None
    all_scores = [
        s for case_id in scores_by_case for s in scores_by_case[case_id].values()
    ]
    for rule in candidate_rules(all_scores):
        reports = evaluate_rule(cases, pairs_by_case, scores_by_case, rule)
        result = score_cases(cases, predicates, reports=reports)
        overall = result.overall
        rank = (
            overall.f1 or 0.0,
            overall.precision_strict or 0.0,
            -overall.found,
        )
        rows = {
            "f1": overall.f1 or 0.0,
            "precision": overall.precision_strict or 0.0,
            "recall": overall.recall or 0.0,
            "tp": overall.tp,
            "fp": overall.fp_strict,
            "fn": overall.fn,
        }
        if best is None or rank > best[0]:
            best = (rank, rule, rows)
    assert best is not None, "no thresholds to choose between"
    return best[1], best[2]


# --------------------------------------------------------------------------- #
# Convenience
# --------------------------------------------------------------------------- #
def score_all(
    cases: Iterable[GoldenCase],
    predicates: list[Predicate],
    chunks: Mapping[str, str],
    *,
    model: str = EMBED_MODEL,
) -> tuple[dict[str, list[CandidatePair]], dict[str, dict[str, float]]]:
    """Candidate pairs and their similarities for every case, once each."""
    pairs_by_case: dict[str, list[CandidatePair]] = {}
    scores_by_case: dict[str, dict[str, float]] = {}
    for case in cases:
        pairs = candidate_pairs(case, predicates, dict(chunks))
        pairs_by_case[case.case_id] = pairs
        scores_by_case[case.case_id] = {
            pair.key: similarity(pair, model=model) for pair in pairs
        }
    return pairs_by_case, scores_by_case


def label_path(path: Path | None = None) -> str:
    return str(path or EMBED_CACHE)
