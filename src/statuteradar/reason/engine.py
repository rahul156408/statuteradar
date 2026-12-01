"""Phase 5 - the constraint engine. Deterministic, no model calls.

The engine answers one question: can two applicable obligations, addressing the
same data category, be satisfied by the same processing? It does this by turning
each obligation into an interval or a bound on one axis, intersecting them, and
writing down every step that led to the verdict.

Two rules exist, because these are the two the corpus actually supports:

``erasure_vs_retention``
    Erasure at the end of necessity is an **upper** bound; a statutory retention
    floor is a **lower** bound. Intersect on the days axis.

``children_consent``
    Two minimum ages for parental consent. The stricter age satisfies the looser
    one, which is COMPATIBLE - a difference that collapses is not a conflict.

Everything else returns INDEPENDENT or no finding at all. There is deliberately no
"everything else" catch-all that guesses: a finding exists only where two
provisions can be placed on a shared axis.

Modelling assumption, stated so it can be argued with
-----------------------------------------------------
The necessity horizon of a record is taken from the profile's declared retention
period for that category: the organisation says how long it needs the data. If a
category has no declared retention, no erasure/retention finding is produced -
the profile has said nothing to reason about. This is a modelling choice about
*inputs*, not a claim about what GDPR means.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone

from statuteradar import __version__
from statuteradar.reason.applicability import applicability_for
from statuteradar.schemas import (
    Action,
    ApplicabilityStatus,
    DataCategory,
    Finding,
    FindingCategory,
    Label,
    LawCode,
    LawApplicability,
    Modality,
    Predicate,
    Profile,
    ProofStep,
    ProvisionRef,
    Report,
    profile_fingerprint,
)

CONSENT_ACTIONS = frozenset(
    {Action.OBTAIN_PARENTAL_CONSENT, Action.OBTAIN_CONSENT, Action.VERIFY_AGE}
)
FLOOR_OPS = frozenset({">=", ">"})


# --------------------------------------------------------------------------- #
# Profile helpers
# --------------------------------------------------------------------------- #
def profile_categories(profile: Profile) -> list[DataCategory]:
    """Every category the profile actually touches, in a stable order."""
    seen = {entry.category for entry in profile.processing}
    seen |= {entry.category for entry in profile.storage}
    seen |= {entry.category for entry in profile.retention}
    return sorted(seen, key=lambda category: category.value)


def effective_categories(profile: Profile, predicate: Predicate) -> list[DataCategory]:
    """A predicate about ``any_personal_data`` bites every category in the profile;
    a specific one bites only that category, and only if the profile has it."""
    categories = profile_categories(profile)
    if predicate.data_category is DataCategory.ANY:
        return categories
    return [c for c in categories if c is predicate.data_category]


def necessity_horizon_days(profile: Profile, category: DataCategory) -> int | None:
    """Longest declared retention for ``category``; ``None`` when undeclared."""
    days: int | None = None
    for entry in profile.retention:
        if (
            entry.category in (category, DataCategory.ANY)
            or category is DataCategory.ANY
        ):
            days = entry.days if days is None else max(days, entry.days)
    return days


def citation_family(citation: str) -> str:
    """The provision a citation belongs to, ignoring sub-paragraphs.

    ``GDPR Art. 17(1)(a)`` and ``GDPR Art. 17(3)`` are both ``GDPR Art. 17``;
    ``GDPR Recital 65 (part 2)`` is ``GDPR Recital 65``.

    Used to keep the collapsed list honest. Every ERASE predicate in a law is a
    candidate sibling, but extraction also labels Art. 30(1)(f) (records of
    processing) and recitals as ERASE, and those are not further statements of
    the same erasure duty. Listing them under "further provision(s) cover this
    axis" asserts something false about the statute, so the collapsed list is
    restricted to siblings of the cited provision.
    """
    head = citation.split("(", 1)[0]
    return " ".join(head.split())


def exception_absorbs_retention(text: str, retaining_law: LawCode) -> bool:
    """Does this exception clause let the erasing duty yield to a retention duty?

    The clause must (a) be about a *retention* obligation imposed by another law
    and (b) be broad enough to cover the law doing the imposing:

    * "Union or Member State law" covers only EU law, so an Indian retention floor
      is not absorbed. This is the whole reason the anchor conflict survives.
    * "any other law for the time being in force" / "notified by the Government"
      is broad enough to cover the retaining law, whatever it is.

    The bare phrase "any law for the time being in force" (no "other") is the
    same qualification - the DPDP Act's own erasure right in s. 12(1) is
    exercisable "in accordance with any requirement or procedure under any law
    for the time being in force" - so it is treated as broad rather than narrow.
    Matching only the "other law" phrasing made the engine assert a conflict the
    statute's own words do not support, which is how `case_india_only_180d` came
    out CONFLICT against an annotation that had read s. 8(7) properly.
    """
    low = " ".join(text.lower().split())
    if "union or member state law" in low:
        return retaining_law is LawCode.GDPR
    return any(
        marker in low
        for marker in (
            "any other law",
            "other law for the time being in force",
            "any law for the time being in force",
            "notified by the government",
        )
    )


# --------------------------------------------------------------------------- #
# Finding construction
# --------------------------------------------------------------------------- #
def _provision(predicate: Predicate) -> ProvisionRef:
    return ProvisionRef(
        chunk_id=predicate.chunk_id,
        law=predicate.law,
        citation=predicate.citation,
        quote=predicate.evidence.quote,
        predicate_id=predicate.predicate_id,
    )


def _confidence(
    predicates: list[Predicate], statuses: list[ApplicabilityStatus]
) -> tuple[float, dict[str, float]]:
    """Phase 6 placeholder: a minimum, not a calibrated probability.

    Retrieval is not a component yet - the engine is handed predicates, so it has
    no retrieval score to use, and inventing one would be a fake number.
    """
    extraction = min(predicate.confidence for predicate in predicates)
    applicability = (
        1.0 if all(s is ApplicabilityStatus.APPLIES for s in statuses) else 0.6
    )
    return round(min(extraction, applicability), 3), {
        "extraction": round(extraction, 3),
        "applicability": applicability,
    }


def _steps(*steps: ProofStep) -> list[ProofStep]:
    """Renumber so the schema's 1..n invariant can never be violated by hand."""
    return [
        step.model_copy(update={"step": index})
        for index, step in enumerate(steps, start=1)
    ]


def _citations(*predicates: Predicate) -> list[str]:
    return [predicate.citation for predicate in predicates]


def _erasure_finding(
    erase: Predicate,
    retain: Predicate,
    category: DataCategory,
    horizon: int,
    erased_by_exception: bool,
    statuses: list[ApplicabilityStatus],
    index: int,
    collapsed: list[Predicate] | None = None,
) -> Finding:
    floor = retain.numeric
    assert floor is not None  # caller guarantees this
    floor_days = int(floor.value)
    proofs: list[ProofStep] = [
        ProofStep(
            step=1,
            kind="select",
            statement=(
                f"Both provisions bind {category.value}: {erase.citation} requires "
                f"erasure once the data are no longer necessary, and {retain.citation} "
                f"requires retention for at least {floor_days} days."
                + (
                    f" {len(collapsed)} further provision(s) of the same instrument "
                    f"bear on this axis and are collapsed into this finding: "
                    + ", ".join(p.citation for p in collapsed)
                    + "."
                    if collapsed
                    else ""
                )
            ),
            values=[erase.action.value, retain.action.value, category.value]
            + ([f"collapsed: {p.citation}" for p in collapsed] if collapsed else []),
            citations=_citations(erase, retain),
        ),
        ProofStep(
            step=2,
            kind="normalise",
            statement=(
                "Both duties are expressed on one axis - days of retention after "
                "processing - so they can be intersected."
            ),
            values=[
                f"{erase.law.value}: max {horizon} days (necessity horizon)",
                f"{retain.law.value}: min {floor_days} days",
            ],
            citations=_citations(erase, retain),
        ),
        ProofStep(
            step=3,
            kind="applicability",
            statement=(
                f"{erase.law.value} and {retain.law.value} both bind the same "
                f"processing of {category.value} for this profile."
            ),
            values=[status.value for status in statuses],
            citations=_citations(erase, retain),
        ),
    ]

    exceptions = [exception for exception in erase.exceptions if exception.negates]
    if exceptions:
        absorbed = [
            e for e in exceptions if exception_absorbs_retention(e.text, retain.law)
        ]
        proofs.append(
            ProofStep(
                step=4,
                kind="exception",
                statement=(
                    f"{erase.citation}'s exception is satisfied by {retain.citation}, "
                    "so the erasure duty does not bite here."
                    if absorbed
                    else (
                        f"{erase.citation}'s exception covers only retention required by "
                        f"{erase.law.value}-family law. The retention duty in "
                        f"{retain.citation} is imposed by {retain.law.value}, so the "
                        "exception does not absorb it and the erasure duty still applies."
                    )
                ),
                values=[
                    f"exception {e.exception_id}: {'satisfied' if absorbed else 'not satisfied'}"
                    for e in exceptions
                ],
                citations=[erase.citation],
            )
        )

    if erased_by_exception:
        label = Label.COMPATIBLE
        intersect = (
            f"the erasure duty yields to the retention duty, so only the floor binds: "
            f"[{floor_days}, {max(horizon, floor_days)}] days"
        )
        explanation = (
            f"{erase.citation} does not require erasure where another law requires "
            f"retention, and {retain.citation} is such a law. Retaining the data for "
            f"at least {floor_days} days satisfies both."
        )
    elif horizon < floor_days:
        label = Label.CONFLICT
        intersect = "empty: [{}, {}] is below the {} day floor".format(
            0, horizon, floor_days
        )
        explanation = (
            f"For {category.value} the profile's necessity horizon is {horizon} days, "
            f"so {erase.citation} requires erasure by day {horizon}. "
            f"{retain.citation} forbids erasure before day {floor_days}. No retention "
            f"period satisfies both, and the erasure exception does not reach "
            f"{retain.law.value} law."
        )
    else:
        label = Label.COMPATIBLE
        intersect = f"[{floor_days}, {horizon}] days"
        explanation = (
            f"Retaining {category.value} for at least {floor_days} days and no longer "
            f"than the {horizon} day necessity horizon satisfies both provisions, so "
            f"the obligations coexist. The margin is {horizon - floor_days} days. "
            f"Residual risk: a record whose purpose ends before day {floor_days} could "
            f"not be erased without breaching the retention duty, so this verdict holds "
            f"for the declared retention policy, not for every individual record."
        )

    proofs.append(
        ProofStep(
            step=5,
            kind="intersect",
            statement=f"Allowed retention intervals intersect at {intersect}.",
            values=[intersect],
            citations=_citations(erase, retain),
        )
    )
    proofs.append(
        ProofStep(
            step=6,
            kind="verdict",
            statement=(
                f"{label.value}: "
                + (
                    "no single retention period satisfies both obligations."
                    if label is Label.CONFLICT
                    else "one retention period satisfies both obligations."
                )
            ),
            values=[label.value],
            citations=_citations(erase, retain),
        )
    )

    confidence, components = _confidence([erase, retain], statuses)
    return Finding(
        finding_id=f"f_erasure_{index:03d}",
        category=FindingCategory.ERASURE_VS_RETENTION,
        label=label,
        confidence=confidence,
        confidence_components=components,
        provisions=[_provision(erase), _provision(retain)],
        proof=_steps(*proofs),
        explanation=explanation,
        human_review_required=True,
    )


def _children_finding(
    first: Predicate,
    second: Predicate,
    first_age: int,
    second_age: int,
    statuses: list[ApplicabilityStatus],
    index: int,
) -> Finding:
    strict, loose = (first, second) if first_age >= second_age else (second, first)
    strict_age, loose_age = max(first_age, second_age), min(first_age, second_age)
    confidence, components = _confidence([first, second], statuses)
    return Finding(
        finding_id=f"f_children_{index:03d}",
        category=FindingCategory.CHILDREN_CONSENT,
        label=Label.COMPATIBLE,
        confidence=confidence,
        confidence_components=components,
        provisions=[_provision(first), _provision(second)],
        proof=_steps(
            ProofStep(
                step=1,
                kind="select",
                statement=(
                    "Both provisions set a minimum age below which the child cannot "
                    "consent alone, so they act on the same variable."
                ),
                values=[first.action.value, second.action.value],
                citations=_citations(first, second),
            ),
            ProofStep(
                step=2,
                kind="normalise",
                statement="Both thresholds are ages in years, so the stricter one is a maximum.",
                values=[
                    f"{strict.law.value}: {strict_age}",
                    f"{loose.law.value}: {loose_age}",
                ],
                citations=_citations(strict, loose),
            ),
            ProofStep(
                step=3,
                kind="intersect",
                statement=(
                    f"Obtaining verifiable parental consent below {strict_age} satisfies "
                    f"both, because {strict_age} is at least the {loose_age} required by "
                    f"{loose.citation}."
                ),
                values=[f"stricter rule: parental consent below {strict_age}"],
                citations=_citations(strict, loose),
            ),
            ProofStep(
                step=4,
                kind="verdict",
                statement=(
                    f"COMPATIBLE: adopting the stricter rule in {strict.citation} "
                    f"satisfies {loose.citation} as well."
                ),
                values=["COMPATIBLE"],
                citations=_citations(strict, loose),
            ),
        ),
        explanation=(
            f"{strict.citation} requires parental consent below {strict_age}; "
            f"{loose.citation} requires it below {loose_age}. Applying the stricter age "
            f"of {strict_age} satisfies both, so the difference is not a conflict."
        ),
        human_review_required=True,
    )


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def analyse(
    profile: Profile,
    predicates: list[Predicate],
    *,
    today: date | None = None,
    report_id: str | None = None,
) -> Report:
    """Run every rule over the predicates and return a validated ``Report``.

    Deterministic: the output depends only on the arguments and (for the report
    timestamp) the clock. Findings are ordered by category, then by the citation
    pair, so two runs on the same inputs produce the same order.
    """
    today = today or date.today()
    laws = list(LawCode)
    applicability: list[LawApplicability] = [
        applicability_for(profile, law, today) for law in laws
    ]
    status_of = {entry.law: entry.status for entry in applicability}
    usable = [
        predicate
        for predicate in predicates
        if status_of[predicate.law] is not ApplicabilityStatus.DOES_NOT_APPLY
    ]

    findings: list[Finding] = []

    # Rule 1: erasure at end of necessity vs a statutory retention floor.
    erasures = [p for p in usable if p.action is Action.ERASE and p.numeric is None]
    floors = [
        p
        for p in usable
        if p.action is Action.RETAIN
        and p.numeric is not None
        and p.numeric.quantity == "retention_days"
        and p.numeric.op in FLOOR_OPS
    ]

    # Dedup (Phase 5.1): every Art. 17 sub-provision is ERASE, so a naive
    # pairing emits five findings that differ only in which sub-provision they
    # cite. One axis is reported once per law pair *and category*, citing the
    # lowest-numbered erasure provision, with the siblings recorded on the
    # finding instead of duplicated as separate verdicts.
    #
    # The same rule applies to retention floors (Phase 10). Two floors from one
    # law can reach one category - r. 6(1)(e) is traffic-specific and r. 8(3) is
    # general - and pairing each of them with the same erasure duty emitted two
    # verdicts on one axis. The strictest floor binds, the rest are collapsed.
    index = 0
    floors_by_law: dict[LawCode, list[Predicate]] = {}
    for floor in floors:
        floors_by_law.setdefault(floor.law, []).append(floor)

    for retain_law in sorted(floors_by_law, key=lambda code: code.value):
        law_floors = floors_by_law[retain_law]
        categories = sorted(
            {
                category
                for floor in law_floors
                for category in effective_categories(profile, floor)
            },
            key=lambda category: category.value,
        )
        for category in categories:
            binding = [
                floor
                for floor in law_floors
                if category in effective_categories(profile, floor)
            ]
            # Strictest floor binds; chunk_id breaks ties so order is stable.
            binding.sort(
                key=lambda p: (-float(p.numeric.value), p.chunk_id)  # type: ignore[union-attr]
            )
            retain, collapsed_floors = binding[0], binding[1:]
            by_law: dict[LawCode, list[Predicate]] = {}
            for erase in erasures:
                if erase.law is retain.law:
                    continue
                if category not in effective_categories(profile, erase):
                    continue
                by_law.setdefault(erase.law, []).append(erase)
            for law in sorted(by_law, key=lambda code: code.value):
                siblings = sorted(by_law[law], key=lambda p: p.chunk_id)
                erase = siblings[0]
                # Collapse only siblings of the same provision (Phase 11). An
                # ERASE label on Art. 30 or on a recital is extraction noise, not
                # a second erasure duty, and must not be described as one.
                family = citation_family(erase.citation)
                collapsed: list[Predicate] = []
                cited_already = {erase.citation}
                for sibling in siblings[1:]:
                    if citation_family(sibling.citation) != family:
                        continue
                    if sibling.citation in cited_already:
                        continue
                    cited_already.add(sibling.citation)
                    collapsed.append(sibling)
                horizon = necessity_horizon_days(profile, category)
                if horizon is None:
                    continue
                absorbed = any(
                    exception.negates
                    and exception_absorbs_retention(exception.text, retain.law)
                    for exception in erase.exceptions
                )
                index += 1
                findings.append(
                    _erasure_finding(
                        erase,
                        retain,
                        category,
                        horizon,
                        absorbed,
                        [status_of[erase.law], status_of[retain.law]],
                        index,
                        collapsed + collapsed_floors,
                    )
                )

    # Rule 2: minimum age for parental consent. Only for a profile that has
    # declared it processes children's data: two laws' age thresholds are an
    # axis only when the subject set contains children. Without this gate the
    # rule compares ages for every profile where the laws apply, which is a
    # finding nobody asked about (Phase 10).
    consent = (
        [
            p
            for p in usable
            if p.action in CONSENT_ACTIONS
            and p.modality is not Modality.MUST_NOT
            and p.numeric is not None
            and p.numeric.quantity == "min_age_years"
        ]
        if profile.children.processes_children_data
        else []
    )
    index = 0
    for i, first in enumerate(sorted(consent, key=lambda p: (p.law.value, p.chunk_id))):
        for second in sorted(consent, key=lambda p: (p.law.value, p.chunk_id))[i + 1 :]:
            if first.law is second.law:
                continue
            index += 1
            findings.append(
                _children_finding(
                    first,
                    second,
                    int(first.numeric.value),  # type: ignore[union-attr]
                    int(second.numeric.value),  # type: ignore[union-attr]
                    [status_of[first.law], status_of[second.law]],
                    index,
                )
            )

    provenance: list[ProvisionRef] = []
    seen_chunks: set[str] = set()
    for finding in findings:
        for provision in finding.provisions:
            if provision.chunk_id not in seen_chunks:
                seen_chunks.add(provision.chunk_id)
                provenance.append(provision)

    fingerprint = profile_fingerprint(profile)
    return Report(
        report_id=report_id
        or "rpt_" + hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:12],
        generated_at=datetime.now(timezone.utc),
        tool_version=__version__,
        profile_id=profile.profile_id,
        profile_sha256=fingerprint,
        applicability=applicability,
        findings=findings,
        provenance=provenance,
    )
