"""Frozen interface schemas - Section A5 of the project plan.

These models are the contract between phases. Nothing downstream may invent a
field that is not here; if a phase needs a new field, bump SCHEMA_VERSION and
update ``data/fixtures/*.json`` in the same commit.

    Phase 1  ingestion      -> Chunk
    Phase 3  extraction     -> Predicate
    Phase 4  golden dataset -> GoldenCase
    Phase 5  engine         -> Finding (inside Report)

Design rule (the whole point of the project): a Predicate records what the law
*says*. A Finding records what the *engine decided*. The LLM only ever writes
Predicates.
"""

from __future__ import annotations

import hashlib
import math
import re
from datetime import date, datetime, timezone
from enum import Enum
from typing import Annotated, Iterator, Literal, Optional

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    computed_field,
    model_validator,
)

SCHEMA_VERSION = "1.0.0"

DISCLAIMER = (
    "Decision support only - not legal advice. Every finding must be reviewed by a "
    "qualified lawyer before any action is taken. This tool reads statutes, not your "
    "contracts, and it does not know your sectoral regulators."
)

STANDARD_LIMITATIONS = (
    "Statutes and notified rules only; CPPA regulations and sectoral regulators "
    "(e.g. RBI, IRDAI, NABH) are out of scope.",
    "Law is version-dependent: findings are valid only for the corpus snapshot "
    "recorded in SOURCES.md.",
    "The golden dataset is small and annotated by a student team, not lawyers.",
    "Extraction uses a 3B-parameter local model on CPU; expect recall gaps that are "
    "measured, not hidden.",
    "Firewall, enterprise deployment and runtime enforcement are out of scope.",
)


# --------------------------------------------------------------------------- #
# Enumerations - closed vocabularies keep the rule engine deterministic.
# --------------------------------------------------------------------------- #
class LawCode(str, Enum):
    GDPR = "GDPR"
    DPDP_ACT = "DPDP_ACT"
    DPDP_RULES = "DPDP_RULES"
    CCPA = "CCPA"


class Modality(str, Enum):
    MUST = "MUST"
    MUST_NOT = "MUST_NOT"
    MAY = "MAY"


class Actor(str, Enum):
    CONTROLLER = "controller"
    PROCESSOR = "processor"
    DATA_FIDUCIARY = "data_fiduciary"
    DATA_PROCESSOR = "data_processor"
    BUSINESS = "business"
    SERVICE_PROVIDER = "service_provider"
    DATA_PRINCIPAL = "data_principal"
    CONSUMER = "consumer"
    CHILD = "child"
    PARENT_GUARDIAN = "parent_guardian"
    SUPERVISORY_AUTHORITY = "supervisory_authority"
    THIRD_PARTY = "third_party"
    OTHER = "other"


class Action(str, Enum):
    """The verb of an obligation. The engine groups obligations by this verb."""

    COLLECT = "collect_personal_data"
    PROCESS = "process_personal_data"
    STORE = "store_personal_data"
    RETAIN = "retain_personal_data"
    ERASE = "erase_personal_data"
    TRANSFER_CROSS_BORDER = "transfer_personal_data_cross_border"
    OBTAIN_CONSENT = "obtain_consent"
    OBTAIN_PARENTAL_CONSENT = "obtain_parental_consent"
    VERIFY_AGE = "verify_age"
    PROVIDE_NOTICE = "provide_notice"
    RESPOND_TO_REQUEST = "respond_to_data_principal_request"
    ESTABLISH_LEGAL_BASIS = "establish_legal_basis"
    RESTRICT_PROCESSING = "restrict_processing"
    APPOINT_DPO = "appoint_dpo"
    CONDUCT_ASSESSMENT = "conduct_impact_assessment"
    NOTIFY_AUTHORITY = "notify_authority"
    UNCLASSIFIED = "unclassified"


class DataCategory(str, Enum):
    """Physical data types only. Legal categories (GDPR "special category",
    DPDP "sensitive", CCPA "sensitive personal information") are mapped onto
    these by a lookup table in the engine, never by the LLM."""

    ANY = "any_personal_data"
    IDENTITY = "identity"
    CONTACT = "contact"
    FINANCIAL = "financial"
    HEALTH = "health"
    BIOMETRIC = "biometric"
    CHILDREN = "children_data"
    LOCATION = "location"
    TRAFFIC = "traffic_data"
    CREDENTIALS = "credentials"


class Label(str, Enum):
    CONFLICT = "CONFLICT"
    COMPATIBLE = "COMPATIBLE"
    INDEPENDENT = "INDEPENDENT"


class ConfidenceBand(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    NEEDS_REVIEW = "needs_review"


class ApplicabilityStatus(str, Enum):
    APPLIES = "applies"
    DOES_NOT_APPLY = "does_not_apply"
    UNCERTAIN = "uncertain"


class FindingCategory(str, Enum):
    ERASURE_VS_RETENTION = "erasure_vs_retention"
    CROSS_BORDER_TRANSFER = "cross_border_transfer"
    CHILDREN_CONSENT = "children_consent"
    OTHER = "other"


class TransferMechanism(str, Enum):
    NONE = "none"
    ADEQUACY = "adequacy"
    SCCS = "sccs"
    BCR = "bcr"
    CONSENT = "consent"
    CONTRACT = "contract"
    OTHER = "other"


# Provisional until Phase 6 calibrates them on the dev split.
BAND_HIGH = 0.75
BAND_MEDIUM = 0.50


def band_for(confidence: float) -> ConfidenceBand:
    if confidence >= BAND_HIGH:
        return ConfidenceBand.HIGH
    if confidence >= BAND_MEDIUM:
        return ConfidenceBand.MEDIUM
    return ConfidenceBand.NEEDS_REVIEW


def estimate_tokens(text: str) -> int:
    """Rough token count. all-MiniLM-L6-v2 truncates at 256 word-pieces, so this
    is what Phase 1 uses to enforce the ~200-token chunk budget. Deliberately
    conservative: 3.6 chars per token over-counts rather than under-counts."""
    return max(1, math.ceil(len(text) / 3.6))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def profile_fingerprint(profile: "Profile") -> str:
    """Canonical hash of a profile. Pydantic's model_dump_json is stable for a
    given field set, which is why the schema is frozen before use."""
    return sha256_text(profile.model_dump_json())


CountryCode = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
    Field(pattern=r"^[A-Z]{2}$"),
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --------------------------------------------------------------------------- #
# Phase 1 - Chunk
# --------------------------------------------------------------------------- #
class Chunk(StrictModel):
    """One retrievable unit of law. The citation header is part of what gets
    embedded, so every chunk carries enough context to be quoted on its own."""

    chunk_id: str = Field(pattern=r"^[a-z0-9_]+:[A-Za-z0-9_.\-]+$")
    law: LawCode
    instrument_version: str
    doc_title: str
    hierarchy: list[str] = Field(min_length=1)
    citation: str
    citation_short: str
    sequence_label: Optional[str] = None
    parent_chunk_id: Optional[str] = None
    is_definition: bool = False
    text: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    token_estimate: int = Field(ge=1)
    topics: list[str] = Field(default_factory=list)
    source_url: str
    retrieved_on: date

    @model_validator(mode="after")
    def _check_integrity(self) -> "Chunk":
        if self.char_end <= self.char_start:
            raise ValueError(
                f"{self.chunk_id}: char_end ({self.char_end}) must be greater than "
                f"char_start ({self.char_start})"
            )
        expected = sha256_text(self.text)
        if self.sha256 != expected:
            raise ValueError(
                f"{self.chunk_id}: sha256 mismatch. Stored {self.sha256}, "
                f"recomputed {expected}. Run scripts/fix_fixture_hashes.py or, for "
                "ingested data, re-run the ingestion step."
            )
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def header(self) -> str:
        """The citation line prepended before embedding. Phase 2 ablation
        'with/without the citation header' measures whether this helps."""
        return f"[{self.law.value}] {self.citation}"


# --------------------------------------------------------------------------- #
# Phase 3 - Predicate
# --------------------------------------------------------------------------- #
class Trigger(StrictModel):
    """When does this provision bite? Expressed only over Profile fields, so the
    applicability check in Phase 5 stays a pure function of the two."""

    establishment_in: list[CountryCode] = Field(default_factory=list)
    users_in: list[CountryCode] = Field(default_factory=list)
    data_categories: list[DataCategory] = Field(default_factory=list)
    requires_cross_border_transfer: Optional[bool] = None
    requires_children_data: Optional[bool] = None


class NumericConstraint(StrictModel):
    quantity: Literal[
        "retention_days",
        "response_days",
        "breach_notify_hours",
        "min_age_years",
        "inactivity_days",
    ]
    op: Literal["<", "<=", "==", ">=", ">"]
    value: float
    unit: str


class ExceptionClause(StrictModel):
    exception_id: str
    text: str
    negates: bool = True


class EvidenceSpan(StrictModel):
    """Grounding evidence: the quote MUST be a substring of the chunk text.
    Phase 3 rejects any extraction that fails this check."""

    quote: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)


class ExtractionMeta(StrictModel):
    model: str
    prompt_version: str
    temperature: float = 0.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    cached: bool = False


class Predicate(StrictModel):
    predicate_id: str
    chunk_id: str
    citation: str
    law: LawCode
    modality: Modality
    actor: Actor
    action: Action
    data_category: DataCategory
    object_text: str
    condition_text: Optional[str] = None
    trigger: Trigger = Field(default_factory=Trigger)
    exceptions: list[ExceptionClause] = Field(default_factory=list)
    numeric: Optional[NumericConstraint] = None
    evidence: EvidenceSpan
    extraction: ExtractionMeta
    confidence: float = Field(ge=0.0, le=1.0)
    human_reviewed: bool = False
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _numeric_matches_action(self) -> "Predicate":
        if self.numeric and self.action is Action.UNCLASSIFIED:
            raise ValueError(
                f"{self.predicate_id}: a numeric constraint needs a classified action"
            )
        return self


# --------------------------------------------------------------------------- #
# Employer profile (structured form only - no documents, no free text policy)
# --------------------------------------------------------------------------- #
class Organisation(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    sector: str
    employee_band: Literal["1-10", "11-50", "51-250", "251-1000", "1000+"]
    establishment_countries: list[CountryCode] = Field(min_length=1)


class DataProcessing(StrictModel):
    category: DataCategory
    purposes: list[str] = Field(default_factory=list)
    includes_children: bool = False


class StorageLocation(StrictModel):
    category: DataCategory
    country: CountryCode
    system: Optional[str] = Field(default=None, max_length=60)


class RetentionPeriod(StrictModel):
    category: DataCategory
    days: int = Field(ge=0, le=36500)
    reason: Optional[str] = Field(default=None, max_length=120)


class Transfer(StrictModel):
    category: DataCategory
    from_country: CountryCode
    to_country: CountryCode
    mechanism: TransferMechanism = TransferMechanism.NONE
    recipient: Optional[str] = Field(default=None, max_length=120)


class ChildrenPolicy(StrictModel):
    processes_children_data: bool = False
    youngest_subject_age: Optional[int] = Field(default=None, ge=0, le=18)
    age_assurance: Literal["none", "self_declared", "verified"] = "none"
    parental_consent: Literal["none", "self_declared", "verifiable"] = "none"


_PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "email_address": re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
    "long_digit_run": re.compile(r"(?<!\d)\d{10,19}(?!\d)"),
    "aadhaar_like": re.compile(r"(?<!\d)\d{4}\s\d{4}\s\d{4}(?!\d)"),
}


def _iter_strings(node: object) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _iter_strings(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _iter_strings(value)


def scan_for_pii(payload: object) -> list[str]:
    """Heuristic guard, not a guarantee. It exists so the API can refuse the
    obvious mistake of pasting a real person into the form. It catches emails,
    long digit runs and Aadhaar-shaped numbers - nothing more."""
    found: set[str] = set()
    for text in _iter_strings(payload):
        for kind, pattern in _PII_PATTERNS.items():
            if pattern.search(text):
                found.add(kind)
    return sorted(found)


class Profile(StrictModel):
    """A structured description of data flows. Never contains a natural person."""

    profile_id: str = Field(pattern=r"^[A-Za-z0-9_\-]{3,64}$")
    created_at: datetime
    organisation: Organisation
    user_countries: list[CountryCode] = Field(min_length=1)
    processing: list[DataProcessing] = Field(min_length=1)
    storage: list[StorageLocation] = Field(default_factory=list)
    retention: list[RetentionPeriod] = Field(default_factory=list)
    transfers: list[Transfer] = Field(default_factory=list)
    children: ChildrenPolicy = Field(default_factory=ChildrenPolicy)
    notes: Optional[str] = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _no_personal_data(self) -> "Profile":
        hits = scan_for_pii(self.model_dump(mode="python"))
        if hits:
            raise ValueError(
                "This form accepts organisational facts only. Detected what looks "
                f"like personal data ({', '.join(hits)}). Remove it - the tool must "
                "never receive data about an identifiable person."
            )
        return self

    @model_validator(mode="after")
    def _children_consistency(self) -> "Profile":
        any_flag = any(p.includes_children for p in self.processing)
        if any_flag and not self.children.processes_children_data:
            raise ValueError(
                "A processing entry sets includes_children=true but "
                "children.processes_children_data is false. Fix one of them."
            )
        if self.children.processes_children_data and not any_flag:
            raise ValueError(
                "children.processes_children_data is true but no data category is "
                "marked as concerning children."
            )
        return self


# --------------------------------------------------------------------------- #
# Phase 4 - Golden case
# --------------------------------------------------------------------------- #
class ExpectedFinding(StrictModel):
    category: FindingCategory
    label: Label
    law_a: LawCode
    provision_a: str
    law_b: LawCode
    provision_b: str
    rationale: str = Field(min_length=1)
    must_detect: bool = True

    @model_validator(mode="after")
    def _two_laws(self) -> "ExpectedFinding":
        if self.law_a is self.law_b:
            raise ValueError("a cross-jurisdictional case needs two distinct laws")
        return self


class GoldenCase(StrictModel):
    case_id: str = Field(pattern=r"^case_[a-z0-9_]{2,48}$")
    split: Literal["dev", "test"]
    profile: Profile
    expected: list[ExpectedFinding] = Field(default_factory=list)
    annotators: list[str] = Field(default_factory=list)
    adjudicated: bool = False
    cohen_kappa: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _kappa_needs_two_annotators(self) -> "GoldenCase":
        if self.cohen_kappa is not None and len(self.annotators) < 2:
            raise ValueError(
                "Cohen's kappa needs two annotators; record both names or drop kappa"
            )
        return self


# --------------------------------------------------------------------------- #
# Phase 5/7 - Finding and Report
# --------------------------------------------------------------------------- #
class ProvisionRef(StrictModel):
    chunk_id: str
    law: LawCode
    citation: str
    quote: str = Field(min_length=1)
    predicate_id: Optional[str] = None


class ProofStep(StrictModel):
    """One line of the proof trace shown in the UI as a timeline."""

    step: int = Field(ge=1)
    kind: Literal[
        "select",
        "normalise",
        "applicability",
        "intersect",
        "exception",
        "verdict",
    ]
    statement: str = Field(min_length=1)
    values: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class Finding(StrictModel):
    finding_id: str
    category: FindingCategory
    label: Label
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_components: dict[str, float] = Field(default_factory=dict)
    provisions: list[ProvisionRef] = Field(default_factory=list)
    proof: list[ProofStep] = Field(min_length=1)
    explanation: str = Field(min_length=1)
    human_review_required: bool = True

    @computed_field  # type: ignore[prop-decorator]
    @property
    def confidence_band(self) -> ConfidenceBand:
        return band_for(self.confidence)

    @model_validator(mode="after")
    def _shape(self) -> "Finding":
        if [s.step for s in self.proof] != list(range(1, len(self.proof) + 1)):
            raise ValueError(f"{self.finding_id}: proof steps must be 1..n in order")
        if self.label in (Label.CONFLICT, Label.COMPATIBLE):
            laws = {p.law for p in self.provisions}
            if len(self.provisions) < 2 or len(laws) < 2:
                raise ValueError(
                    f"{self.finding_id}: a {self.label.value} needs at least two "
                    "provisions from two different laws"
                )
        if self.label is Label.CONFLICT and self.proof[-1].kind != "verdict":
            raise ValueError(
                f"{self.finding_id}: a CONFLICT proof must end with a verdict step"
            )
        return self


class ReportCounts(StrictModel):
    conflict: int = 0
    compatible: int = 0
    independent: int = 0
    total: int = 0


class LawApplicability(StrictModel):
    law: LawCode
    status: ApplicabilityStatus
    reasons: list[str] = Field(default_factory=list)


class Report(StrictModel):
    report_id: str
    generated_at: datetime
    tool_version: str
    schema_version: str = SCHEMA_VERSION
    profile_id: str
    profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    disclaimer: str = DISCLAIMER
    applicability: list[LawApplicability] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    provenance: list[ProvisionRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=lambda: list(STANDARD_LIMITATIONS))
    llm: dict[str, str] = Field(default_factory=dict)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def summary(self) -> ReportCounts:
        """Derived, never stored: the API cannot drift from the findings."""
        counts = ReportCounts(total=len(self.findings))
        for finding in self.findings:
            if finding.label is Label.CONFLICT:
                counts.conflict += 1
            elif finding.label is Label.COMPATIBLE:
                counts.compatible += 1
            else:
                counts.independent += 1
        return counts
