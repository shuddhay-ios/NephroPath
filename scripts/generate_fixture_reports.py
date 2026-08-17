"""Generate synthetic lab-report PDFs for NephroPath development and testing.

Every report produced here is FABRICATED. The patients do not exist, the lab
does not exist, and the values were written by hand to exercise specific
branches of the decision engine (eligible / borderline / not eligible / missing
eGFR). Each page carries a banner saying so, top and bottom, so a stray print
can never be mistaken for a real record.

Real lab reports contain PHI. These exist precisely so that no real report is
ever needed during development.

Run:  .venv/Scripts/python.exe scripts/generate_fixture_reports.py
Out:  data/fixture_reports/*.pdf
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "fixture_reports"

BANNER = "SYNTHETIC TEST DATA - NOT A REAL PATIENT - NOT FOR CLINICAL USE"

LAB_NAME = "MERIDIAN CLINICAL LABORATORIES"
LAB_SUB = "Renal Diagnostics Division  |  CLIA #00-SYNTHETIC-00"
LAB_ADDR = "1400 Parkway Center, Suite 300, Springfield"

# Column layout for the result tables (widths sum to 180mm of usable page).
COLS = (60, 22, 10, 33, 55)
HEADERS = ("TEST", "RESULT", "FLAG", "UNITS", "REFERENCE RANGE")

# Each analyte row: (name, result, flag, units, reference range).
# Values are internally consistent by design — creatinine/BUN/potassium track
# the eGFR, and anemia deepens as function declines — so extraction developed
# against these behaves sensibly on realistic data.
CASES = [
    {
        "slug": "lab_01_egfr12",
        "patient": "HARPER, JOAN M",
        "mrn": "MRN 4471982",
        "dob": "1958-03-14",
        "sex": "F",
        "age": "68",
        "accession": "ACC-26-118400",
        "collected": "2026-08-10 07:42",
        "received": "2026-08-10 09:15",
        "reported": "2026-08-11 14:03",
        "provider": "A. Reyes, MD (Nephrology)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "12", "L", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "4.82", "H", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "68", "H", "mg/dL", "7 - 20"),
            ("Potassium", "5.4", "H", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "19", "L", "mmol/L", "22 - 29"),
            ("Phosphorus", "5.9", "H", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "8.4", "L", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "3.5", "", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "94", "", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "5.4", "", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "9.8", "L", "g/dL", "12.0 - 16.0"),
            ("Hematocrit", "29.5", "L", "%", "36.0 - 46.0"),
        ],
        "comment": (
            "Stage 5 chronic kidney disease by eGFR. Metabolic acidosis and "
            "hyperkalemia present. Anemia consistent with CKD. Correlate with "
            "clinical findings and uremic symptom review."
        ),
    },
    {
        "slug": "lab_02_egfr10",
        "patient": "OKONKWO, DANIEL A",
        "mrn": "MRN 4472315",
        "dob": "1951-11-02",
        "sex": "M",
        "age": "74",
        "accession": "ACC-26-118427",
        "collected": "2026-08-10 08:05",
        "received": "2026-08-10 09:15",
        "reported": "2026-08-11 14:11",
        "provider": "A. Reyes, MD (Nephrology)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "10", "L", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "5.61", "H", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "79", "H", "mg/dL", "7 - 20"),
            ("Potassium", "5.8", "H", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "18", "L", "mmol/L", "22 - 29"),
            ("Phosphorus", "6.4", "H", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "8.2", "L", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "3.3", "L", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "101", "H", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "5.9", "H", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "9.1", "L", "g/dL", "13.5 - 17.5"),
            ("Hematocrit", "27.8", "L", "%", "41.0 - 53.0"),
        ],
        "comment": (
            "Advanced stage 5 chronic kidney disease. Hyperkalemia and "
            "hyperphosphatemia require attention. Recommend nephrology review "
            "for renal replacement therapy planning."
        ),
    },
    {
        "slug": "lab_03_egfr09",
        "patient": "LINDQVIST, MARGIT",
        "mrn": "MRN 4470884",
        "dob": "1946-06-27",
        "sex": "F",
        "age": "80",
        "accession": "ACC-26-118501",
        "collected": "2026-08-11 07:20",
        "received": "2026-08-11 08:40",
        "reported": "2026-08-12 11:52",
        "provider": "M. Castellanos, MD (Internal Medicine)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "9", "L", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "6.15", "H", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "84", "H", "mg/dL", "7 - 20"),
            ("Potassium", "5.6", "H", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "17", "L", "mmol/L", "22 - 29"),
            ("Phosphorus", "6.8", "H", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "8.0", "L", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "3.1", "L", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "88", "", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "5.2", "", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "8.6", "L", "g/dL", "12.0 - 16.0"),
            ("Hematocrit", "26.1", "L", "%", "36.0 - 46.0"),
        ],
        "comment": (
            "Severe reduction in glomerular filtration. Marked metabolic "
            "derangement. Urgent nephrology assessment advised."
        ),
    },
    {
        "slug": "lab_04_egfr17_borderline",
        "patient": "VASQUEZ, ROBERT E",
        "mrn": "MRN 4473099",
        "dob": "1962-01-19",
        "sex": "M",
        "age": "64",
        "accession": "ACC-26-118622",
        "collected": "2026-08-12 08:55",
        "received": "2026-08-12 10:02",
        "reported": "2026-08-13 09:30",
        "provider": "A. Reyes, MD (Nephrology)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "17", "L", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "3.42", "H", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "41", "H", "mg/dL", "7 - 20"),
            ("Potassium", "4.8", "", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "21", "L", "mmol/L", "22 - 29"),
            ("Phosphorus", "4.7", "H", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "8.8", "", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "3.8", "", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "97", "", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "5.6", "", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "11.2", "L", "g/dL", "13.5 - 17.5"),
            ("Hematocrit", "34.0", "L", "%", "41.0 - 53.0"),
        ],
        "comment": (
            "Stage 4 chronic kidney disease. Values stable compared with prior "
            "study. Continued monitoring of function and symptom burden advised."
        ),
    },
    {
        "slug": "lab_05_egfr24_not_eligible",
        "patient": "NAKAMURA, ELISE",
        "mrn": "MRN 4469530",
        "dob": "1969-09-08",
        "sex": "F",
        "age": "56",
        "accession": "ACC-26-118655",
        "collected": "2026-08-12 09:31",
        "received": "2026-08-12 10:02",
        "reported": "2026-08-13 09:47",
        "provider": "M. Castellanos, MD (Internal Medicine)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "24", "L", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "2.61", "H", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "32", "H", "mg/dL", "7 - 20"),
            ("Potassium", "4.4", "", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "23", "", "mmol/L", "22 - 29"),
            ("Phosphorus", "4.2", "", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "9.1", "", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "4.0", "", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "91", "", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "5.3", "", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "11.8", "L", "g/dL", "12.0 - 16.0"),
            ("Hematocrit", "35.4", "L", "%", "36.0 - 46.0"),
        ],
        "comment": (
            "Stage 4 chronic kidney disease, upper range. No acute metabolic "
            "derangement. Routine surveillance interval appropriate."
        ),
    },
    {
        "slug": "lab_06_egfr08_diabetic",
        "patient": "ABIODUN, SAMUEL K",
        "mrn": "MRN 4474188",
        "dob": "1955-04-30",
        "sex": "M",
        "age": "71",
        "accession": "ACC-26-118710",
        "collected": "2026-08-13 07:15",
        "received": "2026-08-13 08:44",
        "reported": "2026-08-14 12:20",
        "provider": "A. Reyes, MD (Nephrology)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "8", "L", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "6.80", "H", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "92", "H", "mg/dL", "7 - 20"),
            ("Potassium", "5.9", "H", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "16", "L", "mmol/L", "22 - 29"),
            ("Phosphorus", "7.1", "H", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "7.9", "L", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "3.0", "L", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "187", "H", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "8.4", "H", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "8.9", "L", "g/dL", "13.5 - 17.5"),
            ("Hematocrit", "27.0", "L", "%", "41.0 - 53.0"),
        ],
        "comment": (
            "Stage 5 chronic kidney disease with poorly controlled diabetes "
            "mellitus. Significant acidosis and hyperkalemia. Urgent nephrology "
            "and endocrinology coordination advised."
        ),
    },
    {
        "slug": "lab_07_egfr_not_reported",
        "patient": "FIORENTINO, CLARA",
        "mrn": "MRN 4471045",
        "dob": "1960-12-11",
        "sex": "F",
        "age": "65",
        "accession": "ACC-26-118744",
        "collected": "2026-08-14 08:02",
        "received": "2026-08-14 09:36",
        "reported": "2026-08-14 16:18",
        "provider": "M. Castellanos, MD (Internal Medicine)",
        "renal": [
            ("eGFR (CKD-EPI 2021)", "NOT REPORTED", "", "mL/min/1.73m2", ">= 60"),
            ("Creatinine, serum", "CANCELLED", "", "mg/dL", "0.70 - 1.30"),
            ("Urea Nitrogen (BUN)", "44", "H", "mg/dL", "7 - 20"),
            ("Potassium", "HEMOLYZED", "", "mmol/L", "3.5 - 5.1"),
            ("Bicarbonate (CO2)", "20", "L", "mmol/L", "22 - 29"),
            ("Phosphorus", "4.9", "H", "mg/dL", "2.5 - 4.5"),
            ("Calcium, total", "8.7", "", "mg/dL", "8.6 - 10.2"),
            ("Albumin", "3.6", "", "g/dL", "3.5 - 5.0"),
        ],
        "metabolic": [
            ("Glucose, fasting", "103", "H", "mg/dL", "70 - 99"),
            ("Hemoglobin A1c", "6.1", "H", "%", "< 5.7"),
        ],
        "hematology": [
            ("Hemoglobin", "10.4", "L", "g/dL", "12.0 - 16.0"),
            ("Hematocrit", "31.6", "L", "%", "36.0 - 46.0"),
        ],
        "comment": (
            "Specimen hemolyzed; creatinine cancelled and eGFR could not be "
            "calculated. RECOLLECTION REQUIRED for renal function assessment."
        ),
    },
]


class ReportPDF(FPDF):
    """A lab report page with the synthetic-data banner locked into the footer."""

    def footer(self) -> None:
        self.set_y(-18)
        self.set_fill_color(150, 20, 20)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 8)
        self.cell(0, 6, BANNER, align="C", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(90, 90, 90)
        self.set_font("Helvetica", "", 7)
        self.cell(0, 5, "Generated by NephroPath for software testing. Page " + str(self.page_no()), align="C")


def _banner(pdf: ReportPDF) -> None:
    pdf.set_fill_color(150, 20, 20)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 7, BANNER, align="C", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)


def _letterhead(pdf: ReportPDF) -> None:
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 7, LAB_NAME, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(0, 4.5, LAB_SUB, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 4.5, LAB_ADDR, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(3)
    pdf.set_draw_color(150, 20, 20)
    pdf.set_line_width(0.6)
    pdf.line(15, pdf.get_y(), 195, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.set_draw_color(180, 180, 180)
    pdf.ln(4)


def _demographics(pdf: ReportPDF, case: dict) -> None:
    left = [
        ("Patient", case["patient"]),
        ("Record", case["mrn"]),
        ("DOB / Age", f"{case['dob']}  ({case['age']}y)"),
        ("Sex", case["sex"]),
    ]
    right = [
        ("Accession", case["accession"]),
        ("Collected", case["collected"]),
        ("Received", case["received"]),
        ("Reported", case["reported"]),
    ]
    for (llabel, lval), (rlabel, rval) in zip(left, right):
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(22, 5, llabel)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(68, 5, lval)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(22, 5, rlabel)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(0, 5, rval, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(22, 5, "Ordered by")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(0, 5, case["provider"], new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)


def _section(pdf: ReportPDF, title: str, rows: list[tuple[str, ...]]) -> None:
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(30, 55, 100)
    pdf.cell(0, 6, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    pdf.set_font("Courier", "B", 8)
    pdf.set_fill_color(235, 238, 243)
    for width, header in zip(COLS, HEADERS):
        pdf.cell(width, 5, header, fill=True)
    pdf.ln()

    pdf.set_font("Courier", "", 8)
    for name, result, flag, units, ref in rows:
        pdf.cell(COLS[0], 4.8, name)
        # An abnormal value is bold and red, the way a real report calls the eye
        # to it — flagged values are exactly what the intake step must not miss.
        abnormal = flag in ("H", "L")
        pdf.set_font("Courier", "B" if abnormal else "", 8)
        if abnormal:
            pdf.set_text_color(160, 30, 30)
        pdf.cell(COLS[1], 4.8, result)
        pdf.cell(COLS[2], 4.8, flag)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Courier", "", 8)
        pdf.cell(COLS[3], 4.8, units)
        pdf.cell(COLS[4], 4.8, ref, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)


def _comment(pdf: ReportPDF, text: str) -> None:
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(30, 55, 100)
    pdf.cell(0, 6, "INTERPRETIVE COMMENT", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.multi_cell(0, 4.6, text)
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.set_text_color(110, 110, 110)
    pdf.multi_cell(
        0,
        4,
        "eGFR calculated using the 2021 CKD-EPI creatinine equation without race "
        "coefficient. Reference ranges are method-specific. This document is "
        "fabricated test data and describes no real person.",
    )
    pdf.set_text_color(0, 0, 0)


def build_report(case: dict) -> Path:
    pdf = ReportPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=24)
    pdf.set_margins(15, 12, 15)
    pdf.add_page()

    _banner(pdf)
    _letterhead(pdf)
    _demographics(pdf, case)
    _section(pdf, "RENAL FUNCTION PANEL", case["renal"])
    _section(pdf, "METABOLIC PANEL", case["metabolic"])
    _section(pdf, "HEMATOLOGY", case["hematology"])
    _comment(pdf, case["comment"])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{case['slug']}.pdf"
    pdf.output(str(path))
    return path


def main() -> None:
    print(f"Writing synthetic lab reports to {OUT_DIR}\n")
    for case in CASES:
        path = build_report(case)
        egfr = case["renal"][0][1]
        print(f"  {path.name:38}  eGFR {egfr:<14} {case['patient']}")
    print(f"\n{len(CASES)} reports written. All fabricated — no real patient data.")


if __name__ == "__main__":
    main()
