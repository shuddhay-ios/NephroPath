"""Tests for the check on the values DocBot attributes to measurements.

No LLM, no network. This guards against a model stating a clinical value that
contradicts the record, so it must be verifiable without depending on the thing
it guards against.

The case it was written for is real: DocBot once said "his eGFR is twenty-one"
about a patient whose eGFR was 17. The first version of this module passed that
sentence, because 21 was the same patient's bicarbonate — hence checking
measurement/value PAIRS rather than bare numbers.
"""

from __future__ import annotations

import pytest

from nephropath.case_store import Case
from nephropath.engine_client import DialysisDecision, PatientAssessment
from nephropath.spoken_check import check, claims_in


@pytest.fixture
def vasquez() -> Case:
    """eGFR 17, borderline, no symptoms — the patient of the original incident.

    His bicarbonate really is 21, which is what made the naive check useless.
    """
    return Case(
        patient_name="VASQUEZ, ROBERT E",
        mrn="MRN 4473099",
        lab_values={"creatinine (mg/dL)": 3.42, "hemoglobin (g/dL)": 11.2},
        assessment=PatientAssessment(egfr=17, symptoms=False),
        decision=DialysisDecision(
            approved=False,
            recommendedModality="NONE",
            rejectionReasons=["eGFR 17.0 is in the borderline range (15 to 19.9) but no uremic symptoms were reported"],
        ),
        report_text="eGFR 17 L   Creatinine 3.42 H   Bicarbonate (CO2) 21 L   Hemoglobin 11.2 L",
    )


# --- reading claims out of speech ----------------------------------------


def test_a_spoken_claim_is_read(vasquez):
    assert claims_in("His eGFR is seventeen.") == [("egfr", 17.0)]


def test_digits_work_too():
    assert claims_in("eGFR 17") == [("egfr", 17.0)]


def test_compound_words_work():
    assert claims_in("an eGFR of twenty-four") == [("egfr", 24.0)]
    assert claims_in("an eGFR of twenty four") == [("egfr", 24.0)]


def test_decimals_work():
    assert ("creatinine (mg/dL)", 3.42) in claims_in("creatinine of 3.42")


def test_several_measurements_in_one_sentence():
    claims = claims_in("eGFR is twelve and creatinine is 5.61")
    assert ("egfr", 12.0) in claims
    assert ("creatinine (mg/dL)", 5.61) in claims


def test_a_measurement_with_no_number_is_not_a_claim():
    assert claims_in("His eGFR is low and worrying.") == []


# --- the guard itself ----------------------------------------------------


def test_the_truth_passes(vasquez):
    result = check("His eGFR is seventeen with no uremic symptoms.", vasquez)
    assert result.ok
    assert result.warning == ""


def test_the_original_hallucination_is_caught(vasquez):
    """The whole reason this module exists — and the case the first design missed."""
    result = check("The engine finds him not eligible because his eGFR is twenty-one.", vasquez)
    assert not result.ok
    assert ("egfr", 21.0, 17.0) in result.wrong
    assert "said egfr is 21" in result.warning
    assert "record says 17" in result.warning


def test_another_patients_number_does_not_excuse_it(vasquez):
    """21 IS on his report — as bicarbonate. Attaching it to eGFR is still wrong."""
    assert not check("eGFR twenty-one.", vasquez).ok


def test_a_correct_lab_value_passes(vasquez):
    assert check("His creatinine is 3.42.", vasquez).ok


def test_a_wrong_lab_value_is_caught(vasquez):
    result = check("His creatinine is 9.9.", vasquez)
    assert not result.ok
    assert ("creatinine (mg/dL)", 9.9, 3.42) in result.wrong


def test_a_value_for_something_unrecorded_is_flagged(vasquez):
    """No HbA1c was recorded for him, so quoting one is inventing it."""
    result = check("His HbA1c is 8.1.", vasquez)
    assert not result.ok
    assert ("HbA1c (%)", 8.1, None) in result.wrong
    assert "no HbA1c is recorded" in result.warning


def test_quoting_the_rule_thresholds_is_not_a_claim(vasquez):
    """Explaining the rule means saying 15 and 19.9. Those are not attributed to
    this patient's measurements, so they must not fire the warning."""
    assert check("Eligible below fifteen, or fifteen to 19.9 with symptoms.", vasquez).ok


def test_talk_without_measurements_passes(vasquez):
    assert check("Three cases are waiting for your review.", vasquez).ok
    assert check("He is not currently eligible for dialysis.", vasquez).ok


def test_several_wrong_claims_are_all_named(vasquez):
    result = check("eGFR is twenty-one and creatinine is 9.9.", vasquez)
    assert len(result.wrong) == 2
    assert "egfr" in result.warning and "creatinine" in result.warning


def test_nothing_is_claimed_when_no_case_is_on_screen():
    """A false alarm is worse than no alarm — it teaches people to ignore them."""
    result = check("His eGFR is twenty-one.", None)
    assert result.ok
    assert result.claims == [("egfr", 21.0)]
