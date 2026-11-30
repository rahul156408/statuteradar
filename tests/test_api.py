"""The surface: a profile in, a report out, and no model call in between.

These use the committed predicates, so they fail if the corpus stops producing a
finding for the anchor profile - which is exactly the silent-zero regression the
corpus guard test also covers, seen from the outside.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from statuteradar.api.app import create_app  # noqa: E402

GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden" / "cases.jsonl"


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def anchor_profile() -> dict:
    lines = [
        line for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    for line in lines:
        case = json.loads(line)
        if case["case_id"] == "case_anchor_contact_180d":
            return case["profile"]
    raise AssertionError("anchor case missing from the golden set")


def test_index_serves_the_screen(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert "StatuteRadar" in response.text
    assert "not legal advice" in response.text.lower()


def test_health_reports_what_is_loaded(client: TestClient):
    payload = client.get("/api/health").json()
    assert payload["status"] == "ok"
    assert payload["predicates"] > 1000
    assert payload["curated"] >= 3


def test_anchor_profile_returns_the_published_finding(client: TestClient):
    response = client.post("/api/analyse", json=anchor_profile())
    assert response.status_code == 200
    report = response.json()
    assert report["summary"]["total"] >= 1
    labels = {finding["label"] for finding in report["findings"]}
    assert "CONFLICT" in labels
    conflict = next(f for f in report["findings"] if f["label"] == "CONFLICT")
    # The surface is only useful if the proof survives serialisation.
    assert conflict["proof"][-1]["kind"] == "verdict"
    assert all(step["statement"] for step in conflict["proof"])
    assert len({p["law"] for p in conflict["provisions"]}) == 2
    assert all(p["quote"].strip() for p in conflict["provisions"])


def test_the_cited_erasure_provision_is_the_erasure_right(client: TestClient):
    """Art. 15(1)(e) only says the controller must *tell* the subject that a right
    to erasure exists. Extraction labelled it ERASE, and because chunk ids sort
    Art. 15 before Art. 17 it became the citation of the headline finding - the
    wrong provision for a lawyer to read. A saved surface makes that visible."""
    report = client.post("/api/analyse", json=anchor_profile()).json()
    conflict = next(f for f in report["findings"] if f["label"] == "CONFLICT")
    gdpr = next(p for p in conflict["provisions"] if p["law"] == "GDPR")
    assert gdpr["citation"].startswith("GDPR Art. 17"), gdpr["citation"]


def test_the_report_carries_its_disclaimer(client: TestClient):
    report = client.post("/api/analyse", json=anchor_profile()).json()
    assert "not legal advice" in report["disclaimer"].lower()
    assert report["limitations"]


def test_a_profile_with_no_retention_short_circuits_to_no_finding(client: TestClient):
    """An empty retention declaration is not a conflict: there is no floor to compare."""
    profile = anchor_profile()
    profile["profile_id"] = "web_empty_retention"
    profile["retention"] = []
    report = client.post("/api/analyse", json=profile).json()
    assert report["findings"] == []


def test_an_invalid_profile_is_rejected_with_fields(client: TestClient):
    profile = anchor_profile()
    profile["organisation"]["employee_band"] = "thousands"
    response = client.post("/api/analyse", json=profile)
    assert response.status_code == 422
    assert any(
        "employee_band" in str(item.get("loc", ""))
        for item in response.json()["detail"]
    )


def test_the_endpoint_refuses_free_text_that_looks_like_personal_data(
    client: TestClient,
):
    profile = anchor_profile()
    profile["notes"] = "contact the owner at someone@example.com"
    response = client.post("/api/analyse", json=profile)
    assert response.status_code == 422
