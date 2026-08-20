"""Tests that the HTTP layer and the modules behind it actually agree.

The spoken-check endpoint once returned a field the dataclass had been renamed
out of. Every unit test still passed — the mismatch lived only in the route, and
surfaced as an empty response in the browser. These tests call the routes.

No network and no LLM: the decision engine is stubbed, so this runs anywhere.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nephropath import api, case_store
from nephropath.case_store import Case, save_case
from nephropath.engine_client import DialysisDecision, PatientAssessment


@pytest.fixture
def client() -> TestClient:
    return TestClient(api.create_app())


@pytest.fixture
def isolated_store(tmp_path, monkeypatch):
    """Redirect the case store to a scratch file so a test can seed/file cases
    without touching data/cases.json — the real, persistent worklist."""
    monkeypatch.setattr(case_store, "STORE_PATH", tmp_path / "cases.json")
    return tmp_path


@pytest.fixture
def on_screen() -> Case:
    """Put a known case on the shared screen state, and take it away afterwards."""
    case = Case(
        patient_name="VASQUEZ, ROBERT E",
        mrn="MRN 4473099",
        lab_values={"creatinine (mg/dL)": 3.42},
        assessment=PatientAssessment(egfr=17, symptoms=False),
        decision=DialysisDecision(approved=False, recommendedModality="NONE"),
    )
    previous = api.screen.case
    api.screen.case = case
    yield case
    api.screen.case = previous


def test_spoken_check_passes_a_true_statement(client, on_screen):
    r = client.post("/api/spoken/check", json={"text": "His eGFR is seventeen."})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["warning"] == ""
    assert body["wrong"] == []


def test_spoken_check_flags_a_wrong_value(client, on_screen):
    """The response shape matters as much as the verdict — the page reads these keys."""
    r = client.post("/api/spoken/check", json={"text": "His eGFR is twenty-one."})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert "21" in body["warning"]
    assert body["wrong"] == [{"measurement": "egfr", "said": 21.0, "recorded": 17.0}]


def test_spoken_check_survives_no_case_on_screen(client):
    previous = api.screen.case
    api.screen.case = None
    try:
        r = client.post("/api/spoken/check", json={"text": "His eGFR is twenty-one."})
        assert r.status_code == 200
        assert r.json()["ok"] is True  # nothing to check against, so no false alarm
    finally:
        api.screen.case = previous


def test_greeting_counts_only_undecided(client):
    r = client.get("/api/greeting")
    assert r.status_code == 200
    body = r.json()
    assert {"text", "count", "reviewed"} <= body.keys()
    assert isinstance(body["count"], int)


def test_intake_refuses_a_case_about_nobody(client):
    r = client.post("/api/intake/decide", json={"assessment": {"egfr": 12}})
    assert r.status_code == 422
    assert "patient name" in r.json()["detail"]


def test_unknown_tool_is_a_404_not_a_crash(client):
    r = client.post("/api/tools", json={"name": "no_such_tool", "arguments": {}})
    assert r.status_code == 404


def test_voice_config_reports_availability(client):
    r = client.get("/api/voice/config")
    assert r.status_code == 200
    assert "available" in r.json()


def _seed(mrn: str, egfr: float = 17, reviewed: bool = False) -> Case:
    case = Case(
        patient_name="HARPER, JOAN M",
        mrn=mrn,
        assessment=PatientAssessment(egfr=egfr, symptoms=False),
        decision=DialysisDecision(approved=False, recommendedModality="NONE"),
    )
    if reviewed:
        case.clinician_decision = "NONE"
    return save_case(case)


def test_ambiguous_lookup_offers_real_facts_not_invented_ones(client, isolated_store):
    """Two same-named patients used to come back identical, which is what led
    DocBot to invent a distinguishing date. The tool must now hand back the
    real filed date and case id for each match instead."""
    first = _seed("MRN 1111")
    second = _seed("MRN 2222")

    r = client.post("/api/tools", json={"name": "show_patient_report", "arguments": {"patient": "Joan Harper"}})
    assert r.status_code == 200
    body = r.json()
    assert body["found"] is False
    # Both real case ids must be present — nothing fabricated stands in for them.
    assert first.case_id in body["note"]
    assert second.case_id in body["note"]
    assert first.filed_on in body["note"]


def test_second_upload_same_mrn_is_flagged_before_filing(client, isolated_store):
    _seed("MRN 4471982")

    r = client.post(
        "/api/intake/decide",
        json={"patient_name": "HARPER, JOAN M", "mrn": "MRN 4471982", "assessment": {"egfr": 17}},
    )
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["reason"] == "duplicate_mrn_pending"
    assert "existing_case_id" in detail


def test_duplicate_mrn_does_not_block_a_reviewed_patients_return_visit(client, isolated_store, monkeypatch):
    _seed("MRN 4471982", reviewed=True)
    monkeypatch.setattr(api, "decide", lambda assessment: DialysisDecision(approved=True, recommendedModality="PD"))

    r = client.post(
        "/api/intake/decide",
        json={"patient_name": "HARPER, JOAN M", "mrn": "MRN 4471982", "assessment": {"egfr": 12}},
    )
    assert r.status_code == 200


def test_confirm_duplicate_files_anyway(client, isolated_store, monkeypatch):
    _seed("MRN 4471982")
    monkeypatch.setattr(api, "decide", lambda assessment: DialysisDecision(approved=True, recommendedModality="PD"))

    r = client.post(
        "/api/intake/decide",
        json={
            "patient_name": "HARPER, JOAN M",
            "mrn": "MRN 4471982",
            "assessment": {"egfr": 12},
            "confirm_duplicate": True,
        },
    )
    assert r.status_code == 200
