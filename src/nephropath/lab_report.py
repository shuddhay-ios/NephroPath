"""Read a lab-report PDF into structured clinical values.

Two steps, deliberately split:

1. **Extraction** (LLM). Real lab reports come from many labs in many layouts,
   so a language model reads the text and fills in a typed schema. It is told,
   emphatically, to return null rather than guess.

2. **Verification** (no LLM at all). Every number the model claims to have read
   is checked against the raw PDF text with a regex. A value that does not
   appear verbatim in the source is flagged, loudly, as unverified.

Step 2 is the point. An eGFR is the number the whole decision turns on, and a
model that misreads or invents one is the exact failure mode the project's
safety design exists to prevent. Deterministic code cannot be talked into
approving a number that is not there, so it — not the model — has the last word
on whether a value is trustworthy. What it cannot do is catch a *transcription*
error where the wrong-but-real number was picked up from elsewhere on the page;
the human confirmation gate downstream is what covers that.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field
from pypdf import PdfReader

from nephropath.config import EXTRACTION_MODEL


class LabValues(BaseModel):
    """The clinical values a dialysis assessment cares about, as read from a report."""

    patient_name: str | None = Field(None, description="Patient name exactly as printed.")
    mrn: str | None = Field(None, description="Medical record number, digits only if prefixed.")
    collected: str | None = Field(None, description="Specimen collection date/time as printed.")

    egfr: float | None = Field(None, description="eGFR in mL/min/1.73m2. Null if not reported or not calculable.")
    creatinine: float | None = Field(None, description="Serum creatinine in mg/dL.")
    bun: float | None = Field(None, description="Urea nitrogen (BUN) in mg/dL.")
    potassium: float | None = Field(None, description="Potassium in mmol/L.")
    bicarbonate: float | None = Field(None, description="Bicarbonate / CO2 in mmol/L.")
    phosphorus: float | None = Field(None, description="Phosphorus in mg/dL.")
    calcium: float | None = Field(None, description="Total calcium in mg/dL.")
    albumin: float | None = Field(None, description="Albumin in g/dL.")

    glucose: float | None = Field(None, description="Fasting glucose in mg/dL.")
    hba1c: float | None = Field(None, description="Hemoglobin A1c as a percentage.")
    hemoglobin: float | None = Field(None, description="Hemoglobin in g/dL.")

    lab_comment: str | None = Field(None, description="The interpretive comment, verbatim, if present.")


@dataclass
class ExtractionResult:
    """Extracted values plus the verdict of the deterministic source check."""

    values: LabValues
    unverified: list[str]
    source_text: str

    @property
    def trustworthy(self) -> bool:
        """True when every extracted number was found verbatim in the report."""
        return not self.unverified


_SYSTEM = """\
You read clinical laboratory reports and transcribe their values into a structured form.

You are a TRANSCRIBER, not an interpreter. Rules, in order of importance:

1. NEVER invent, estimate, infer, or calculate a value. If a value is not printed
   on the report, return null for it. A null is always better than a guess.
2. If a result reads NOT REPORTED, CANCELLED, PENDING, HEMOLYZED, or similar,
   that value is NOT available — return null for it. Do not substitute a related
   number in its place.
3. Copy numbers exactly as printed. Do not round, convert units, or reformat.
4. Ignore reference ranges (e.g. "0.70 - 1.30") and flag letters (H, L) — those
   are not results. Take only the value in the RESULT column.
5. Some reports are marked as synthetic test data. Transcribe them normally;
   the marking is not a result.
"""


def read_pdf_text(path: str | Path) -> str:
    """Return the full text of a lab-report PDF."""
    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


# A standalone number: not glued to a word character, and not a fragment of a
# longer number. Matches 17 and 6.80, but not the 17 inside 173 or 1.73.
_NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\d])")


def _source_numbers(text: str) -> set[float]:
    """Every standalone number in ``text``, as floats."""
    return {round(float(m.group()), 6) for m in _NUMBER_RE.finditer(text)}


def _appears_in_source(value: float, numbers: set[float]) -> bool:
    """Whether ``value`` is one of the numbers printed on the report.

    Compared numerically rather than as text, because a report printing 6.80 and
    a reader returning 6.8 have not disagreed about anything — insisting on the
    trailing zero would flag a correct transcription and teach whoever reads
    these warnings to ignore them.
    """
    return round(value, 6) in numbers


# Every numeric field is checked. Text fields (name, MRN, comment) are not: they
# are context for the clinician, and a paraphrased comment is not a safety issue
# the way a wrong number is.
_NUMERIC_FIELDS = (
    "egfr",
    "creatinine",
    "bun",
    "potassium",
    "bicarbonate",
    "phosphorus",
    "calcium",
    "albumin",
    "glucose",
    "hba1c",
    "hemoglobin",
)


def verify_against_source(values: LabValues, text: str) -> list[str]:
    """Return the names of numeric fields that do NOT appear verbatim in ``text``.

    Zero LLM calls. An empty list means every number came off the page.
    """
    numbers = _source_numbers(text)
    missing = []
    for field in _NUMERIC_FIELDS:
        value = getattr(values, field)
        if value is not None and not _appears_in_source(value, numbers):
            missing.append(field)
    return missing


def extract_from_text(text: str) -> ExtractionResult:
    """Extract lab values from report text, then verify them against that text."""
    llm = init_chat_model(EXTRACTION_MODEL, temperature=0.0).with_structured_output(LabValues)
    values = llm.invoke([SystemMessage(_SYSTEM), HumanMessage(text)])
    return ExtractionResult(values=values, unverified=verify_against_source(values, text), source_text=text)


def extract_from_pdf(path: str | Path) -> ExtractionResult:
    """Read a lab-report PDF and extract its clinical values."""
    return extract_from_text(read_pdf_text(path))
