"""Phase 5 engine tests - hand-written predicates, no LLM, no corpus.

Every expectation here is arithmetic on the statutes, not a copied fixture: a
floor of 365 days against a 180-day necessity horizon must intersect empty, and
that is checkable by hand.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.reason import analyse  # noqa: E402
from statuteradar.reason.applicability import (  # noqa: E402
    DPDP_RULES_COMMENCEMENT,
    applicability_for,
)
from statuteradar.schemas import (  # noqa: E402
    Action,
    ApplicabilityStatus,
    DataCategory,
    EvidenceSpan,
    ExceptionClause,
    ExtractionMeta,
    FindingCategory,
    Label,
    LawCode,
    Modality,
    NumericConstraint,
    Predicate,
    Profile,
)

TODAY = date(2026, 11, 30)


def make_profile(
    retention_days: int = 180,
    category: str = "health",
    children: bool = False,
) -> Profile:
    return Profile.model_validate(
        {
            "profile_id": "test_healthtech",
            "created_at": "2026-11-27T08:30:00Z",
            "organisation": {
                "name": "Test Health Technologies",
                "sector": "digital_health",
                "employee_band": "51-250",
                "establishment_countries": ["IN", "IE"],
            },
            "user_countries": ["IN", "DE", "US"],
            "processing": [
                {
                    "category": category,
                    "purposes": ["service"],
                    "includes_children": children,
                }
            ],
            "storage": [{"category": category, "country": "IN", "system": "primary"}],
            "retention": [
                {"category": category, "days": retention_days, "reason": "policy"}
            ],
            "transfers": [],
            "children": {
                "processes_children_data": children,
                "youngest_subject_age": 13 if children else None,
                "age_assurance": "self_declared" if children else "none",
                "parental_consent": "none",
            },
        }
    )


def make_predicate(
    *,
    predicate_id: str,
    chunk_id: str,
    law: LawCode,
    action: Action,
    citation: str,
    numeric: NumericConstraint | None = None,
    exceptions: list[ExceptionClause] | None = None,
    category: DataCategory = DataCategory.ANY,
    confidence: float = 0.9,
) -> Predicate:
    return Predicate.model_validate(
        {
            "predicate_id": predicate_id,
            "chunk_id": chunk_id,
            "citation": citation,
            "law": law,
            "modality": "MUST",
            "actor": "controller" if law is LawCode.GDPR else "data_fiduciary",
            "action": action,
            "data_category": category,
            "object_text": "personal data",
            "condition_text": None,
            "trigger": {},
            "exceptions": exceptions or [],
            "numeric": numeric.model_dump() if numeric else None,
            "evidence": {
                "quote": "the personal data are no longer necessary",
                "char_start": 0,
                "char_end": 38,
            },
            "extraction": {
                "model": "qwen2.5:3b",
                "prompt_version": "v1.1",
                "temperature": 0.0,
                "created_at": "2026-11-30T00:00:00Z",
                "cached": True,
            },
            "confidence": confidence,
            "human_reviewed": True,
        }
    )


def erase_predicate(exceptions: list[ExceptionClause] | None = None) -> Predicate:
    return make_predicate(
        predicate_id="pred_gdpr_17_1_a",
        chunk_id="gdpr:art_17_1_a",
        law=LawCode.GDPR,
        action=Action.ERASE,
        citation="GDPR Art. 17(1)(a)",
        exceptions=exceptions,
    )


def retain_predicate(
    predicate_id: str = "pred_dpdp_r8_3", chunk_id: str = "dpdp_rules:r_8_3"
) -> Predicate:
    return make_predicate(
        predicate_id=predicate_id,
        chunk_id=chunk_id,
        law=LawCode.DPDP_RULES,
        action=Action.RETAIN,
        citation="DPDP Rules 2025, r. 8(3)",
        numeric=NumericConstraint(
            quantity="retention_days", op=">=", value=365, unit="days"
        ),
    )


def only_finding(profile: Profile, predicates: list[Predicate]):
    report = analyse(profile, predicates, today=TODAY)
    assert len(report.findings) == 1, [f.label for f in report.findings]
    return report.findings[0]


# --------------------------------------------------------------------------- #
# 1. The anchor: horizon below the floor is an empty intersection.
# --------------------------------------------------------------------------- #
def test_horizon_below_floor_is_conflict():
    finding = only_finding(make_profile(180), [erase_predicate(), retain_predicate()])
    assert finding.category is FindingCategory.ERASURE_VS_RETENTION
    assert finding.label is Label.CONFLICT
    assert finding.proof[-1].kind == "verdict"
    assert {p.law for p in finding.provisions} == {LawCode.GDPR, LawCode.DPDP_RULES}
    assert "180" in finding.explanation and "365" in finding.explanation
    assert finding.confidence_components["extraction"] == 0.9
    assert finding.confidence_components["applicability"] == 0.6  # DPDP Rules staged


def test_proof_steps_are_numbered_and_mention_the_numbers():
    finding = only_finding(make_profile(180), [erase_predicate(), retain_predicate()])
    assert [step.step for step in finding.proof] == list(
        range(1, len(finding.proof) + 1)
    )
    kinds = [step.kind for step in finding.proof]
    assert kinds[0] == "select" and kinds[-1] == "verdict"
    assert any("365" in " ".join(step.values) for step in finding.proof)


# --------------------------------------------------------------------------- #
# 2. Exactly at the floor, and above it: both satisfiable.
# --------------------------------------------------------------------------- #
def test_exactly_at_floor_is_compatible_with_no_margin():
    finding = only_finding(make_profile(365), [erase_predicate(), retain_predicate()])
    assert finding.label is Label.COMPATIBLE
    assert "margin is 0 days" in finding.explanation


def test_above_floor_is_compatible():
    finding = only_finding(make_profile(2555), [erase_predicate(), retain_predicate()])
    assert finding.label is Label.COMPATIBLE
    assert "margin is 2190 days" in finding.explanation


# --------------------------------------------------------------------------- #
# 3. Exceptions: scope is what decides the anchor, so test both directions.
# --------------------------------------------------------------------------- #
def test_union_or_member_state_law_does_not_absorb_indian_floor():
    exception = ExceptionClause(
        exception_id="gdpr_17_3_b",
        text=(
            "erasure does not apply where processing is necessary for compliance with a "
            "legal obligation to which the controller is subject under Union or Member State law"
        ),
    )
    finding = only_finding(
        make_profile(180), [erase_predicate([exception]), retain_predicate()]
    )
    assert finding.label is Label.CONFLICT
    assert any(
        step.kind == "exception" and "not satisfied" in " ".join(step.values)
        for step in finding.proof
    )


def test_broad_other_law_exception_absorbs_the_floor():
    exception = ExceptionClause(
        exception_id="broad_other_law",
        text="unless further retention is required for compliance with any other law for the time being in force",
    )
    finding = only_finding(
        make_profile(180), [erase_predicate([exception]), retain_predicate()]
    )
    assert finding.label is Label.COMPATIBLE
    assert "does not require erasure" in finding.explanation


# --------------------------------------------------------------------------- #
# 4. One law cannot conflict with itself, and inapplicable laws are excluded.
# --------------------------------------------------------------------------- #
def test_same_law_pair_produces_no_finding():
    gdpr_retain = make_predicate(
        predicate_id="pred_gdpr_retain",
        chunk_id="gdpr:art_17_3_b",
        law=LawCode.GDPR,
        action=Action.RETAIN,
        citation="GDPR Art. 17(3)(b)",
        numeric=NumericConstraint(
            quantity="retention_days", op=">=", value=365, unit="days"
        ),
    )
    report = analyse(make_profile(180), [erase_predicate(), gdpr_retain], today=TODAY)
    assert report.findings == []


def test_law_that_does_not_apply_is_excluded():
    base = make_profile(180).model_dump(mode="json")
    base["user_countries"] = ["IN"]
    base["organisation"]["establishment_countries"] = ["IN"]
    india_only = Profile.model_validate(base)
    report = analyse(india_only, [erase_predicate(), retain_predicate()], today=TODAY)
    assert report.findings == []
    statuses = {entry.law: entry.status for entry in report.applicability}
    assert statuses[LawCode.GDPR] is ApplicabilityStatus.DOES_NOT_APPLY


def test_every_law_in_the_report_carries_a_reason():
    report = analyse(
        make_profile(), [erase_predicate(), retain_predicate()], today=TODAY
    )
    assert len(report.applicability) == 4
    for entry in report.applicability:
        assert entry.reasons, entry.law


# --------------------------------------------------------------------------- #
# 5. Children's consent: the stricter age collapses the difference.
# --------------------------------------------------------------------------- #
def child_predicate(
    predicate_id: str, chunk_id: str, law: LawCode, citation: str, age: int
) -> Predicate:
    return make_predicate(
        predicate_id=predicate_id,
        chunk_id=chunk_id,
        law=law,
        action=(
            Action.OBTAIN_PARENTAL_CONSENT
            if law is LawCode.DPDP_RULES
            else Action.OBTAIN_CONSENT
        ),
        citation=citation,
        numeric=NumericConstraint(
            quantity="min_age_years", op="<", value=age, unit="years"
        ),
        category=DataCategory.CHILDREN,
    )


def test_children_consent_difference_is_compatible_not_conflict():
    profile = make_profile(category="children_data", children=True)
    finding = only_finding(
        profile,
        [
            child_predicate(
                "pred_r10",
                "dpdp_rules:r_10_1",
                LawCode.DPDP_RULES,
                "DPDP Rules 2025, r. 10(1)",
                18,
            ),
            child_predicate(
                "pred_ccpa",
                "ccpa:s_1798_120_c",
                LawCode.CCPA,
                "Cal. Civ. Code s. 1798.120(c)",
                13,
            ),
        ],
    )
    assert finding.category is FindingCategory.CHILDREN_CONSENT
    assert finding.label is Label.COMPATIBLE
    assert "stricter" in finding.explanation


# --------------------------------------------------------------------------- #
# 5b. Phase 10: the children's rule runs only for a children's profile, and two
#     floors from one law are one axis.
# --------------------------------------------------------------------------- #
def test_children_rule_is_silent_without_declared_children_data():
    """Two laws' age thresholds are an axis only when the profile says it
    processes children's data; otherwise every adult-only profile in the corpus
    would sprout a consent finding nobody asked about."""
    profile = make_profile(category="contact", children=False)
    report = analyse(
        profile,
        [
            child_predicate(
                "pred_r10",
                "dpdp_rules:r_10_1",
                LawCode.DPDP_RULES,
                "DPDP Rules 2025, r. 10(1)",
                18,
            ),
            child_predicate(
                "pred_ccpa",
                "ccpa:s_1798_120_c",
                LawCode.CCPA,
                "Cal. Civ. Code s. 1798.120(c)",
                16,
            ),
        ],
        today=TODAY,
    )
    assert report.findings == []


def test_two_floors_from_one_law_produce_one_verdict():
    """r. 6(1)(e) is traffic-specific and r. 8(3) general, so both reach a
    traffic-data profile. One axis means one verdict: the strictest floor is
    cited and the other is recorded as collapsed, not emitted twice."""
    log_floor = make_predicate(
        predicate_id="pred_dpdp_r6_1_e",
        chunk_id="dpdp_rules:r_6_1_e",
        law=LawCode.DPDP_RULES,
        action=Action.RETAIN,
        citation="DPDP Rules 2025, r. 6(1)(e)",
        numeric=NumericConstraint(
            quantity="retention_days", op=">=", value=365, unit="days"
        ),
        category=DataCategory.TRAFFIC,
    )
    report = analyse(
        make_profile(200, category="traffic_data"),
        [erase_predicate(), retain_predicate(), log_floor],
        today=TODAY,
    )
    assert len(report.findings) == 1, [f.label for f in report.findings]
    finding = report.findings[0]
    assert finding.label is Label.CONFLICT
    assert {p.citation for p in finding.provisions} == {
        "GDPR Art. 17(1)(a)",
        "DPDP Rules 2025, r. 6(1)(e)",
    }
    collapsed = " ".join(finding.proof[0].values)
    assert "DPDP Rules 2025, r. 8(3)" in collapsed and "collapsed" in collapsed


# --------------------------------------------------------------------------- #
# 6. Determinism, and staged commencement.
# --------------------------------------------------------------------------- #
def test_same_inputs_give_same_findings():
    profile, predicates = make_profile(180), [erase_predicate(), retain_predicate()]
    first = analyse(profile, predicates, today=TODAY)
    second = analyse(profile, predicates, today=TODAY)
    assert [f.model_dump(exclude={"confidence"}) for f in first.findings] == [
        f.model_dump(exclude={"confidence"}) for f in second.findings
    ]
    assert first.profile_sha256 == second.profile_sha256


def test_dpdp_rules_are_uncertain_before_commencement_and_apply_after():
    profile = make_profile()
    before = applicability_for(
        profile, LawCode.DPDP_RULES, DPDP_RULES_COMMENCEMENT.replace(day=12)
    )
    assert before.status is ApplicabilityStatus.UNCERTAIN
    assert any("2027-05-13" in reason for reason in before.reasons)
    after = applicability_for(profile, LawCode.DPDP_RULES, DPDP_RULES_COMMENCEMENT)
    assert after.status is ApplicabilityStatus.APPLIES
    rules_today = applicability_for(profile, LawCode.DPDP_RULES, TODAY)
    assert rules_today.status is ApplicabilityStatus.UNCERTAIN


def test_undeclared_retention_produces_no_erasure_finding():
    profile = make_profile().model_copy(update={"retention": []})
    report = analyse(profile, [erase_predicate(), retain_predicate()], today=TODAY)
    assert report.findings == []


# --------------------------------------------------------------------------- #
# 7. Dedup: one axis, one verdict - but the siblings are not lost.
# --------------------------------------------------------------------------- #
def test_sibling_erasure_provisions_collapse_into_one_finding():
    """Every Art. 17 sub-provision is ERASE. Without dedup the same axis is
    reported five times, which is what made measured precision 3.6%."""
    siblings = [
        erase_predicate(),
        make_predicate(
            predicate_id="pred_gdpr_17_1_b",
            chunk_id="gdpr:art_17_1_b",
            law=LawCode.GDPR,
            action=Action.ERASE,
            citation="GDPR Art. 17(1)(b)",
        ),
        make_predicate(
            predicate_id="pred_gdpr_17_1_d",
            chunk_id="gdpr:art_17_1_d",
            law=LawCode.GDPR,
            action=Action.ERASE,
            citation="GDPR Art. 17(1)(d)",
        ),
    ]
    report = analyse(make_profile(180), siblings + [retain_predicate()], today=TODAY)
    assert len(report.findings) == 1
    finding = report.findings[0]
    # The canonical (lowest-numbered) provision is the one cited.
    assert {p.citation for p in finding.provisions} == {
        "GDPR Art. 17(1)(a)",
        "DPDP Rules 2025, r. 8(3)",
    }
    # The siblings are recorded, not silently dropped.
    joined = " ".join(finding.proof[0].values)
    assert "GDPR Art. 17(1)(b)" in joined and "GDPR Art. 17(1)(d)" in joined
    assert "collapsed" in joined


def test_one_finding_per_category_when_the_floor_binds_every_category():
    """A 180-day horizon conflicts for contact but not for health at 2555 days,
    so the two categories must not be collapsed into one another."""
    profile = make_profile(180, category="contact")
    profile = profile.model_copy(
        update={
            "retention": profile.retention
            + [
                profile.retention[0].model_copy(
                    update={"category": DataCategory.HEALTH, "days": 2555}
                )
            ]
        }
    )
    report = analyse(profile, [erase_predicate(), retain_predicate()], today=TODAY)
    labels = {}
    for finding in report.findings:
        category = finding.proof[0].values[2]
        labels[category] = finding.label
    assert labels == {"contact": Label.CONFLICT, "health": Label.COMPATIBLE}


def test_bare_any_law_for_the_time_being_in_force_absorbs_the_floor():
    """case_india_only_180d: the DPDP Act's erasure right is exercisable "in
    accordance with any requirement or procedure under any law for the time
    being in force", which is the same qualification s. 8(7) puts on the duty.
    Matching only "any *other* law" made the engine contradict the annotation."""
    proviso = ExceptionClause(
        exception_id="dpdp_12_1",
        text=(
            "in accordance with any requirement or procedure under any law for the "
            "time being in force"
        ),
    )
    india_erase = make_predicate(
        predicate_id="pred_dpdp_12_1",
        chunk_id="dpdp_act:s_12_1",
        law=LawCode.DPDP_ACT,
        action=Action.ERASE,
        citation="DPDP Act 2023, s. 12(1)",
        exceptions=[proviso],
    )
    finding = only_finding(make_profile(180), [india_erase, retain_predicate()])
    assert finding.label is Label.COMPATIBLE
    assert "does not require erasure" in finding.explanation


def test_union_or_member_state_law_still_does_not_absorb():
    """The widening must not leak: an EU-only qualification is not broad."""
    eu_only = ExceptionClause(
        exception_id="gdpr_17_3_b",
        text="compliance with a legal obligation under Union or Member State law",
    )
    finding = only_finding(
        make_profile(180), [erase_predicate([eu_only]), retain_predicate()]
    )
    assert finding.label is Label.CONFLICT


def test_collapsed_siblings_are_limited_to_the_same_provision():
    """Phase 11: the proof listed every ERASE predicate in a law as a "further
    provision covering this axis", including GDPR Art. 30(1)(f) (records of
    processing) and recitals. An over-labelled extraction is not a second
    erasure duty, and the report must not say the statute says so.
    """
    records_of_processing = make_predicate(
        predicate_id="pred_gdpr_30_1_f",
        chunk_id="gdpr:art_30_1_f",
        law=LawCode.GDPR,
        action=Action.ERASE,
        citation="GDPR Art. 30(1)(f)",
    )
    recital = make_predicate(
        predicate_id="pred_gdpr_recital_65",
        chunk_id="gdpr:recital_65",
        law=LawCode.GDPR,
        action=Action.ERASE,
        citation="GDPR Recital 65",
    )
    finding = only_finding(
        make_profile(180),
        [erase_predicate(), recital, records_of_processing, retain_predicate()],
    )
    statement = finding.proof[0].statement
    values = " ".join(finding.proof[0].values)

    assert "GDPR Art. 30" not in statement and "GDPR Art. 30" not in values
    assert "Recital 65" not in statement and "Recital 65" not in values
    assert "collapsed" not in statement, "nothing to collapse: no sibling provision"
    assert finding.label is Label.CONFLICT
