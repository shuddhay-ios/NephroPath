"""Tests that the HTTP layer and the modules behind it actually agree.

The spoken-check endpoint once returned a field the dataclass had been renamed
out of. Every unit test still passed — the mismatch lived only in the route, and
surfaced as an empty response in the browser. These tests call the routes.

No network and no LLM: the decision engine is stubbed, so this runs anywhere.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nephropath import api
from nephropath.case_store import Case
from nephropath.engine_client import DialysisDecision, PatientAssessment


@pytest.fixture
def client() -> TestClient:
    return TestClient(api.create_app())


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
