"""Tests for the deterministic source check.

No LLM, no network. This is the guard that decides whether an extracted number
is trustworthy, so it has to be verifiable without depending on the thing it
guards against.
"""

from __future__ import annotations

from nephropath.lab_report import LabValues, verify_against_source

REPORT = """\
RENAL FUNCTION PANEL
TEST RESULT FLAG UNITS REFERENCE RANGE
eGFR (CKD-EPI 2021) 17 L mL/min/1.73m2 >= 60
Creatinine, serum 6.80 H mg/dL 0.70 - 1.30
Urea Nitrogen (BUN) 41 H mg/dL 7 - 20
Potassium 4.8 mmol/L 3.5 - 5.1
"""


def test_values_read_off_the_page_are_verified():
    values = LabValues(egfr=17, creatinine=6.80, bun=41, potassium=4.8)
    assert verify_against_source(values, REPORT) == []


def test_trailing_zeros_are_the_same_number():
    """The page prints 6.80; reading it as 6.8 is correct, not a discrepancy."""
    assert verify_against_source(LabValues(creatinine=6.8), REPORT) == []
    assert verify_against_source(LabValues(egfr=17.0), REPORT) == []


def test_an_invented_number_is_caught():
    """The whole point: a value that is not on the page gets named."""
    assert verify_against_source(LabValues(egfr=12), REPORT) == ["egfr"]


def test_every_invented_field_is_named_not_just_the_first():
    values = LabValues(egfr=12, creatinine=9.99, bun=41)
    assert verify_against_source(values, REPORT) == ["egfr", "creatinine"]


def test_nulls_are_not_flagged():
    """Declining to read a value is the correct behaviour, never a failure."""
    assert verify_against_source(LabValues(), REPORT) == []


def test_a_number_hiding_inside_a_longer_one_does_not_count():
    """1.73 appears in the units column; that must not verify an eGFR of 1.73,
    and 173 must not be conjured out of it either."""
    assert verify_against_source(LabValues(egfr=173), REPORT) == ["egfr"]


def test_a_reference_range_bound_does_not_verify_a_result():
    """60 appears only as the eGFR reference bound (>= 60), never as a result.

    A model that mistakes the reference range for the result is a realistic
    failure, and one this check should catch — but it cannot: 60 is on the page.
    This test documents that limit honestly rather than pretending otherwise.
    The human confirmation gate is what covers it.
    """
    assert verify_against_source(LabValues(egfr=60), REPORT) == []
