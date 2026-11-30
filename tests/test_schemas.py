"""Schema contract tests - the first line of the testing pyramid.

These must pass before any other phase is attempted: every later phase reads and
writes these models, so a silent schema change breaks the engine's determinism.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from statuteradar.config import FIXTURES_DIR
from statuteradar.io_jsonl import read_json
from statuteradar.schemas import (
    BAND_HIGH,
    BAND_MEDIUM,
    DISCLAIMER,
    SCHEMA_VERSION,
    Chunk,
    ConfidenceBand,
    GoldenCase,
    Label,
    Predicate,
    Profile,
    Report,
    estimate_tokens,
    profile_fingerprint,
    scan_for_pii,
    sha256_text,
)

CHUNK_FIXTURES = sorted(FIXTURES_DIR.glob("chunk_*.json"))
PREDICATE_FIXTURES = sorted(FIXTURES_DIR.glob("predicate_*.json"))


def load_profile() -> Profile:
    return Profile.model_validate(
        read_json(FIXTURES_DIR / "profile_indian_healthtech.json")
    )


def test_fixture_files_exist() -> None:
    assert CHUNK_FIXTURES, "no chunk fixtures found"
    assert PREDICATE_FIXTURES, "no predicate fixtures found"
    assert (FIXTURES_DIR / "report_example.json").exists()
    assert (FIXTURES_DIR / "golden_case_001.json").exists()


@pytest.mark.parametrize("path", CHUNK_FIXTURES, ids=lambda p: p.stem)
def test_chunk_fixtures_validate(path) -> None:
    chunk = Chunk.model_validate(read_json(path))
    assert chunk.char_end > chunk.char_start
    assert chunk.token_estimate >= 1
    assert chunk.sha256 == sha256_text(chunk.text)
    assert chunk.header.startswith(f"[{chunk.law.value}]")


def test_chunk_rejects_tampered_text() -> None:
    payload = read_json(CHUNK_FIXTURES[0])
    payload["text"] = payload["text"] + " (edited after hashing)"
    with pytest.raises(ValidationError, match="sha256 mismatch"):
        Chunk.model_validate(payload)


def test_chunk_rejects_impossible_offsets() -> None:
    payload = read_json(CHUNK_FIXTURES[0])
    payload["char_end"] = payload["char_start"]
    with pytest.raises(ValidationError, match="char_end"):
        Chunk.model_validate(payload)


@pytest.mark.parametrize("path", PREDICATE_FIXTURES, ids=lambda p: p.stem)
def test_predicate_fixtures_validate(path) -> None:
    predicate = Predicate.model_validate(read_json(path))
    assert predicate.extraction.temperature == 0.0
    assert 0.0 <= predicate.confidence <= 1.0


def test_predicate_requires_classified_action_for_numeric() -> None:
    with_numeric = [
        path
        for path in PREDICATE_FIXTURES
        if read_json(path).get("numeric") is not None
    ]
    assert with_numeric, "expected at least one predicate fixture with a numeric floor"
    payload = read_json(with_numeric[0])
    payload["action"] = "unclassified"
    with pytest.raises(ValidationError, match="classified action"):
        Predicate.model_validate(payload)


def test_profile_fixture_is_clean() -> None:
    profile = load_profile()
    assert profile.children.processes_children_data is True
    assert scan_for_pii(profile.model_dump(mode="python")) == []
    assert len(profile_fingerprint(profile)) == 64


def test_profile_rejects_personal_data() -> None:
    payload = read_json(FIXTURES_DIR / "profile_indian_healthtech.json")
    payload["notes"] = "contact the DPO at dpo@example.com"
    with pytest.raises(ValidationError, match="personal data"):
        Profile.model_validate(payload)


def test_profile_rejects_unknown_key() -> None:
    payload = read_json(FIXTURES_DIR / "profile_indian_healthtech.json")
    payload["free_text_policy"] = "we comply with everything"
    with pytest.raises(ValidationError, match="Extra inputs"):
        Profile.model_validate(payload)


def test_profile_children_flag_must_agree() -> None:
    payload = read_json(FIXTURES_DIR / "profile_indian_healthtech.json")
    payload["children"]["processes_children_data"] = False
    with pytest.raises(ValidationError, match="includes_children"):
        Profile.model_validate(payload)


def test_country_codes_are_normalised() -> None:
    payload = read_json(FIXTURES_DIR / "profile_indian_healthtech.json")
    payload["user_countries"] = ["in", "de"]
    profile = Profile.model_validate(payload)
    assert profile.user_countries == ["IN", "DE"]


def test_report_fixture_validates_and_derives_summary() -> None:
    report = Report.model_validate(read_json(FIXTURES_DIR / "report_example.json"))
    assert report.summary.total == 3
    assert report.summary.conflict == 1
    assert report.summary.compatible == 1
    assert report.summary.independent == 1
    assert report.disclaimer == DISCLAIMER
    assert report.schema_version == SCHEMA_VERSION


def test_report_summary_is_derived_not_stored() -> None:
    payload = read_json(FIXTURES_DIR / "report_example.json")
    payload["summary"] = {
        "conflict": 99,
        "compatible": 0,
        "independent": 0,
        "total": 99,
    }
    with pytest.raises(ValidationError, match="Extra inputs"):
        Report.model_validate(payload)


def test_confidence_band_derivation() -> None:
    report = Report.model_validate(read_json(FIXTURES_DIR / "report_example.json"))
    by_id = {f.finding_id: f for f in report.findings}
    assert by_id["f_001"].confidence_band is ConfidenceBand.HIGH
    assert by_id["f_001"].confidence >= BAND_HIGH
    assert by_id["f_002"].confidence_band is ConfidenceBand.MEDIUM
    assert BAND_MEDIUM <= by_id["f_002"].confidence < BAND_HIGH
    assert by_id["f_003"].confidence_band is ConfidenceBand.MEDIUM


def test_conflict_needs_two_laws() -> None:
    payload = read_json(FIXTURES_DIR / "report_example.json")
    finding = payload["findings"][0]
    finding["provisions"] = [finding["provisions"][0], finding["provisions"][0]]
    with pytest.raises(ValidationError, match="two provisions from two different laws"):
        Report.model_validate(payload)


def test_conflict_proof_must_end_in_verdict() -> None:
    payload = read_json(FIXTURES_DIR / "report_example.json")
    payload["findings"][0]["proof"].pop()
    with pytest.raises(ValidationError, match="verdict"):
        Report.model_validate(payload)


def test_proof_steps_are_sequential() -> None:
    payload = read_json(FIXTURES_DIR / "report_example.json")
    payload["findings"][1]["proof"][1]["step"] = 7
    with pytest.raises(ValidationError, match="1..n in order"):
        Report.model_validate(payload)


def test_golden_case_validates() -> None:
    case = GoldenCase.model_validate(read_json(FIXTURES_DIR / "golden_case_001.json"))
    assert case.split == "dev"
    assert all(item.law_a is not item.law_b for item in case.expected)
    labels = {item.label for item in case.expected}
    assert Label.CONFLICT in labels and Label.COMPATIBLE in labels


def test_golden_case_rejects_cross_law_same_law() -> None:
    payload = read_json(FIXTURES_DIR / "golden_case_001.json")
    payload["expected"][0]["law_b"] = payload["expected"][0]["law_a"]
    with pytest.raises(ValidationError, match="two distinct laws"):
        GoldenCase.model_validate(payload)


def test_kappa_requires_two_annotators() -> None:
    payload = read_json(FIXTURES_DIR / "golden_case_001.json")
    payload["cohen_kappa"] = 0.61
    payload["annotators"] = ["annotator_1"]
    with pytest.raises(ValidationError, match="two annotators"):
        GoldenCase.model_validate(payload)


def test_token_estimate_is_conservative() -> None:
    # all-MiniLM-L6-v2 truncates at 256 word-pieces; a 200-token budget must be
    # enforced by over-estimating, never under-estimating.
    text = " ".join(["obligation"] * 100)  # ~100 words
    assert estimate_tokens(text) >= 100
    assert estimate_tokens("") == 1


def test_report_serialises_computed_fields() -> None:
    report = Report.model_validate(read_json(FIXTURES_DIR / "report_example.json"))
    payload = json.loads(report.model_dump_json())
    assert payload["summary"]["total"] == 3
    assert payload["findings"][0]["confidence_band"] == "high"
