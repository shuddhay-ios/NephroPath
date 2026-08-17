"""Check the values DocBot attributes to named measurements against the record.

The same idea as ``lab_report.verify_against_source``, pointed at speech: a model
states a figure, deterministic code confirms it. A prompt asking a model not to
invent numbers is a request; this is a check.

It exists because it has already happened. DocBot once said "his eGFR is
twenty-one" about a patient whose eGFR was 17 — noticed by chance while reading
output by hand.

**Why it checks pairs, not bare numbers.** The first version of this asked
"does this number appear anywhere in the case?" and passed that exact
hallucination, because 21 was the patient's bicarbonate. A lab report holds
dozens of figures, so almost any number is present somewhere and the check
became decoration. What actually goes wrong is a value attached to the WRONG
measurement, so that is what gets verified: "eGFR is twenty-one" is checked
against the eGFR alone.

Detection, not prevention: a hosted voice agent generates and speaks in one step,
so by the time the text arrives the clinician has heard it. A warning a moment
later still beats silent trust.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from nephropath.case_store import Case

_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_TENS = {w: n for w, n in _WORDS.items() if n >= 20}
_UNITS = {w: n for w, n in _WORDS.items() if 1 <= n <= 9}

_NUMBER = re.compile(
    rf"(?P<compound>\b(?:{'|'.join(_TENS)})[\s-](?:{'|'.join(_UNITS)})\b)"
    rf"|(?P<word>\b(?:{'|'.join(_WORDS)})\b)"
    rf"|(?P<digits>(?<![\w.])\d+(?:\.\d+)?(?![\d]))",
    re.I,
)

# How each measurement might be said aloud, mapped to the label it is stored
# under. eGFR is special-cased because it lives on the assessment, not lab_values.
SPOKEN_NAMES: dict[str, tuple[str, ...]] = {
    "egfr": ("egfr", "e g f r", "e-g-f-r", "gfr", "filtration rate"),
    "creatinine (mg/dL)": ("creatinine",),
    "potassium (mmol/L)": ("potassium",),
    "hemoglobin (g/dL)": ("hemoglobin", "haemoglobin"),
    "HbA1c (%)": ("hba1c", "h b a one c", "a1c", "glycated hemoglobin"),
}

# A value is looked for within this many characters after the measurement is
# named — long enough for "an eGFR of seventeen", short enough that the next
# sentence's numbers are not dragged in.
_WINDOW = 40


@dataclass
class SpokenCheck:
    """What DocBot claimed, and which claims the record does not support."""

    claims: list[tuple[str, float]] = field(default_factory=list)
    wrong: list[tuple[str, float, float | None]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.wrong

    @property
    def warning(self) -> str:
        """A line for the clinician, or empty when everything checked out."""
        if self.ok:
            return ""
        parts = []
        for label, said, actual in self.wrong:
            name = label.split(" (")[0]
            if actual is None:
                parts.append(f"said {name} is {said:g}, but no {name} is recorded")
            else:
                parts.append(f"said {name} is {said:g}, but the record says {actual:g}")
        return "DocBot " + "; ".join(parts) + "."


def _value_at(text: str, start: int) -> float | None:
    """The first number appearing just after ``start``, however it is written."""
    match = _NUMBER.search(text, start, start + _WINDOW)
    if match is None:
        return None
    if match.group("compound"):
        tens, units = re.split(r"[\s-]", match.group("compound").lower(), maxsplit=1)
        return float(_TENS[tens] + _UNITS[units])
    if match.group("word"):
        return float(_WORDS[match.group("word").lower()])
    return float(match.group("digits"))


def recorded_values(case: Case) -> dict[str, float | None]:
    """What the record actually holds for each measurement we listen for."""
    values: dict[str, float | None] = {"egfr": case.assessment.egfr}
    labs = case.lab_values or {}
    for label in SPOKEN_NAMES:
        if label != "egfr":
            values[label] = labs.get(label)
    return values


def claims_in(text: str) -> list[tuple[str, float]]:
    """Every "<measurement> is <value>" pair DocBot stated."""
    lowered = (text or "").lower()
    found: list[tuple[str, float]] = []
    for label, spoken in SPOKEN_NAMES.items():
        for name in spoken:
            for match in re.finditer(re.escape(name), lowered):
                value = _value_at(lowered, match.end())
                if value is not None:
                    found.append((label, value))
                    break   # one claim per measurement per sentence is enough
            else:
                continue
            break
    return found


def check(spoken: str, case: Case | None) -> SpokenCheck:
    """Verify what DocBot said against the case on screen.

    With no case on screen there is nothing to check against, so nothing is
    claimed either way — a false alarm would teach the clinician to ignore these.
    """
    claims = claims_in(spoken)
    if case is None:
        return SpokenCheck(claims=claims)

    recorded = recorded_values(case)
    wrong = []
    for label, said in claims:
        actual = recorded.get(label)
        # A value the record does not hold at all is also worth flagging: it means
        # DocBot supplied a measurement nobody recorded.
        if actual is None or round(actual, 6) != round(said, 6):
            wrong.append((label, said, actual))

    return SpokenCheck(claims=claims, wrong=wrong)
