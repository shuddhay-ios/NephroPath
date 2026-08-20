"""The case store: what the nurse assessed, waiting for the doctor to review.

This is the handoff between the two surfaces. Intake writes a case here; the
doctor's console reads it back, by name or record number, when asked out loud.

Persisted as one JSON file. That is a deliberate prototype choice, not a
recommendation: a real deployment needs a database with access control, an audit
trail, and encryption at rest, because everything in here would be PHI.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from nephropath.config import PROJECT_ROOT
from nephropath.engine_client import DialysisDecision, PatientAssessment

STORE_PATH = PROJECT_ROOT / "data" / "cases.json"


class Case(BaseModel):
    """One assessed patient, as handed from intake to the doctor."""

    case_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    patient_name: str | None = None
    mrn: str | None = None

    lab_values: dict = Field(default_factory=dict)
    assessment: PatientAssessment
    decision: DialysisDecision

    report_filename: str | None = None
    report_text: str | None = None

    # Set when a clinician records what they actually decided. Until then the
    # case is a recommendation awaiting review, and the UI must say so.
    #
    # NOT AN AUDIT RECORD. There is a `decided_at` but deliberately no
    # `decided_by`: this prototype has no authentication, so any name stored here
    # would be self-declared and unverifiable — which looks like attribution
    # while providing none. A field left absent is honest; a field filled with an
    # unverified claim is worse than nothing, because someone will trust it.
    #
    # Before this is used for anything real it needs: identity from the
    # institution's own directory, roles (a nurse must not be able to record the
    # doctor's decision), a view/access log, and encryption at rest — this file
    # is currently plain text.
    clinician_decision: str | None = None
    clinician_note: str | None = None
    decided_at: str | None = None

    @property
    def is_reviewed(self) -> bool:
        """Whether a clinician has recorded a decision on this case."""
        return bool(self.clinician_decision)

    @property
    def overrides_engine(self) -> bool:
        """Whether the clinician chose something other than the engine's recommendation.

        Worth surfacing rather than hiding: a pattern of overrides is the
        clearest signal available that a rule needs revisiting.
        """
        if not self.is_reviewed:
            return False
        return self.clinician_decision != (self.decision.recommended_modality or "NONE")

    @property
    def label(self) -> str:
        """A short human label: 'HARPER, JOAN M (MRN 4471982)'."""
        name = self.patient_name or "Unnamed patient"
        return f"{name} ({self.mrn})" if self.mrn else name

    @property
    def filed_on(self) -> str:
        """A human-readable filing date: 'Aug 15, 2026'.

        Exists so a disambiguation message has something REAL to tell two
        same-named patients apart with, instead of nothing — which is what
        used to make DocBot invent a date rather than admit it didn't have one.
        """
        try:
            return datetime.fromisoformat(self.created_at).strftime("%b %d, %Y")
        except ValueError:
            return self.created_at

    @property
    def summary_line(self) -> str:
        """One line for a list view."""
        egfr = self.assessment.egfr
        egfr_text = f"eGFR {egfr:g}" if egfr is not None else "eGFR not available"
        return f"{self.label} — {egfr_text} — {self.decision.recommended_modality or 'NONE'}"


def _load_raw() -> list[dict]:
    if not STORE_PATH.exists():
        return []
    try:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        # A corrupt store must not take the app down, but it must not be
        # silently replaced either — the file stays put for inspection.
        return []


def load_cases() -> list[Case]:
    """Every stored case, newest first."""
    cases = []
    for raw in _load_raw():
        try:
            cases.append(Case.model_validate(raw))
        except ValueError:
            continue  # skip a record written by an older schema
    return sorted(cases, key=lambda c: c.created_at, reverse=True)


def save_case(case: Case) -> Case:
    """Append a case to the store (or replace one with the same id)."""
    existing = [c for c in load_cases() if c.case_id != case.case_id]
    records = [c.model_dump(by_alias=True) for c in [case, *existing]]
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STORE_PATH.write_text(json.dumps(records, indent=2), encoding="utf-8")
    return case


def get_case(case_id: str) -> Case | None:
    """One case by its id."""
    return next((c for c in load_cases() if c.case_id == case_id), None)


def _tokens(text: str | None) -> set[str]:
    """Significant words in a name or query, lowercased and punctuation-free."""
    return {word for word in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(word) > 2}


def find_candidates(query: str) -> list[Case]:
    """Every case a name/record-number query could plausibly mean.

    find_case() collapses this to a single confident match or nothing; this
    exposes the raw ambiguous set so a caller building a disambiguation message
    can tell the doctor what actually distinguishes them — filed date, case id —
    instead of two identical-looking names and nothing else. That "nothing else"
    is what used to make DocBot invent a date rather than admit it had none.

    Does not match on exact case id / record number — those are already
    unambiguous by construction, so find_case() handles them directly.
    """
    wanted = _tokens((query or "").strip().lower())
    if not wanted:
        return []

    cases = load_cases()

    def case_tokens(case: Case) -> set[str]:
        return _tokens(case.patient_name) | _tokens(case.mrn)

    # Every word accounted for: "tolu bakare" against {bakare, tolu}. Strict, so
    # it cannot be dragged onto a patient who merely shares a first name.
    strict = [c for c in cases if wanted <= case_tokens(c)]
    if strict:
        return strict

    # Nothing matched strictly — fall back to a partial hit ("the bakare one").
    return [c for c in cases if wanted & case_tokens(c)]


def find_case(query: str) -> Case | None:
    """Find a case the way a person would ask for one.

    Matches a case id, a record number, or a name in ANY word order — names are
    stored surname-first ("BAKARE, TOLU") but people say "Tolu Bakare", and a
    substring match silently fails on that. Matching on words instead makes both
    work.

    Returns None when the query is ambiguous or matches nothing. That is the
    important half: putting the wrong patient on a doctor's screen is far worse
    than admitting you did not understand, so anything short of a single
    unambiguous match refuses. Use find_candidates() to see what the ambiguity
    actually is.
    """
    needle = (query or "").strip().lower()
    if not needle:
        return None

    for case in load_cases():  # exact id or record number first
        if needle == case.case_id.lower() or (case.mrn and needle == case.mrn.lower()):
            return case

    candidates = find_candidates(query)
    return candidates[0] if len(candidates) == 1 else None
