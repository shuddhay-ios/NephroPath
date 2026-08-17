"""Fill the case store with assessed cases, so the doctor's console has something to show.

Uses the fixture reports' real text and their known lab values — taken from the
generator itself, so there is one source of truth — paired with a plausible nurse
assessment chosen to land each case on a different branch of the engine.

No LLM is involved: this is the extraction step's output, written directly. That
keeps the console testable without spending API quota, and keeps the seeded data
honest about what it is.

Run:  .venv/Scripts/python.exe scripts/seed_cases.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_fixture_reports import CASES  # noqa: E402

from nephropath.case_store import STORE_PATH, Case, save_case  # noqa: E402
from nephropath.config import FIXTURE_REPORTS  # noqa: E402
from nephropath.engine_client import EngineUnavailableError, PatientAssessment, decide  # noqa: E402
from nephropath.lab_report import read_pdf_text  # noqa: E402

# The half of the picture a lab cannot supply: what the nurse found at the home
# visit. Chosen so the seeded set covers PD, HHD, ICHD, NONE, a preference
# conflict, and a rejection.
ASSESSMENTS = {
    "lab_01_egfr12": dict(
        symptoms=True, home_suitable_for_pd=True, dexterity=True,
        past_surgeries="Appendectomy 2010", blood_pressure="132/84",
    ),
    "lab_02_egfr10": dict(
        symptoms=True, abdominal_contraindication=True, home_suitable_for_hhd=True,
        caregiver=True, dexterity=True, preferred_modality="HHD",
        past_surgeries="Hernia repair 2015, adhesions noted", blood_pressure="145/88",
    ),
    "lab_03_egfr09": dict(
        symptoms=True, preferred_modality="PD",
        past_surgeries="None", cardiac_history="Atrial fibrillation", blood_pressure="150/90",
    ),
    "lab_04_egfr17_borderline": dict(
        symptoms=False, cardiac_history="Coronary stent 2019", blood_pressure="148/92",
    ),
    "lab_05_egfr24_not_eligible": dict(
        symptoms=False, blood_pressure="128/78",
    ),
    "lab_06_egfr08_diabetic": dict(
        symptoms=True, home_suitable_for_pd=True, caregiver=True, dexterity=True,
        diabetes=True, cardiac_history="Prior MI 2021", blood_pressure="156/94",
    ),
    "lab_07_egfr_not_reported": dict(
        symptoms=True, home_suitable_for_pd=True, dexterity=True, blood_pressure="140/86",
    ),
}

# Which lab fields to carry onto the case, and the label the console shows.
CARRIED = {
    "Creatinine, serum": "creatinine (mg/dL)",
    "Potassium": "potassium (mmol/L)",
    "Hemoglobin A1c": "HbA1c (%)",
    "Hemoglobin": "hemoglobin (g/dL)",
}


def _numeric(raw: str) -> float | None:
    """A result that is a number, or None for NOT REPORTED / CANCELLED / HEMOLYZED."""
    try:
        return float(raw)
    except ValueError:
        return None


def main() -> int:
    if STORE_PATH.exists():
        STORE_PATH.unlink()  # reseeding replaces, so the console is not full of duplicates
        print(f"Cleared {STORE_PATH.name}\n")

    seeded = 0
    for fixture in CASES:
        slug = fixture["slug"]
        pdf = FIXTURE_REPORTS / f"{slug}.pdf"
        if not pdf.exists():
            print(f"  skipped {slug}: no PDF (run generate_fixture_reports.py first)")
            continue

        rows = {row[0]: row[1] for row in [*fixture["renal"], *fixture["metabolic"], *fixture["hematology"]]}
        egfr = _numeric(rows.get("eGFR (CKD-EPI 2021)", ""))
        labs = {
            label: value
            for source, label in CARRIED.items()
            if (value := _numeric(rows.get(source, ""))) is not None
        }

        assessment = PatientAssessment(egfr=egfr, **ASSESSMENTS.get(slug, {}))
        try:
            decision = decide(assessment)
        except EngineUnavailableError as exc:
            print(f"\nDecision engine unreachable: {exc}")
            print("Start it first:  cd engine && java -cp demo-runner/out com.rules.demo.DecisionServer 8081")
            return 1

        case = save_case(
            Case(
                patient_name=fixture["patient"],
                mrn=fixture["mrn"],
                lab_values=labs,
                assessment=assessment,
                decision=decision,
                report_filename=pdf.name,
                report_text=read_pdf_text(pdf),
            )
        )
        seeded += 1
        egfr_text = f"eGFR {egfr:g}" if egfr is not None else "no eGFR"
        flag = "  [education session]" if decision.requires_education_session else ""
        print(f"  {case.case_id}  {fixture['patient']:<22} {egfr_text:<14} -> {decision.recommended_modality}{flag}")

    print(f"\n{seeded} cases filed. Open the console: http://127.0.0.1:8100")
    return 0


if __name__ == "__main__":
    sys.exit(main())
