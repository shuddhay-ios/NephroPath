"""The one path to the decision engine.

Every caller — the app, DocBot, a script — goes through here, so there is a
single place where the request contract lives and a single place to repoint at a
real deployed ODM decision service.

Nothing in this module decides anything. It marshals a PatientAssessment, posts
it, and returns what came back. If a modality appears in this codebase and did
not come through this function, that is a bug.
"""

from __future__ import annotations

from typing import Literal

import requests
from pydantic import BaseModel, Field

from nephropath.config import ENGINE_URL

Modality = Literal["PD", "HHD", "ICHD"]


class PatientAssessment(BaseModel):
    """The inputs the engine acts on, mirroring the Java XOM class of the same name.

    The four context fields at the bottom are deliberately NOT sent to the
    engine. They inform what DocBot says to the clinician; they do not influence
    the recommendation, because no reviewed rule uses them yet. Keeping them
    here but out of the payload makes that boundary visible instead of implied.
    """

    egfr: float | None = None
    symptoms: bool = False
    abdominal_contraindication: bool = False
    home_suitable_for_pd: bool = False
    home_suitable_for_hhd: bool = False
    caregiver: bool = False
    dexterity: bool = False
    preferred_modality: Modality | None = None

    # Context only — never reaches the engine.
    past_surgeries: str | None = None
    blood_pressure: str | None = None
    cardiac_history: str | None = None
    diabetes: bool = False

    def to_engine_payload(self) -> dict:
        """The request body the decision service expects."""
        return {
            "patientAssessment": {
                # Sent as JSON null when absent. The engine's parser treats any
                # non-number here as NaN — which is how the Java side spells
                # "no eGFR", the field being a primitive double — and its
                # validation stage then rejects, which is what a missing value
                # should do. NaN itself is not valid JSON, so null is the wire form.
                "egfr": self.egfr,
                "symptoms": self.symptoms,
                "abdominalContraindication": self.abdominal_contraindication,
                "homeSuitableForPD": self.home_suitable_for_pd,
                "homeSuitableForHHD": self.home_suitable_for_hhd,
                "caregiver": self.caregiver,
                "dexterity": self.dexterity,
                "preferredModality": self.preferred_modality,
            }
        }


class DialysisDecision(BaseModel):
    """What the engine returned, mirroring the Java XOM class of the same name."""

    approved: bool = False
    recommended_modality: str | None = Field(None, alias="recommendedModality")
    # What the cascade would have chosen instead. Present so a clinician
    # overriding the engine can see the next viable option rather than guess.
    alternative_modality: str | None = Field(None, alias="alternativeModality")
    requires_education_session: bool = Field(False, alias="requiresEducationSession")
    rationale: str | None = None
    messages: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list, alias="rejectionReasons")

    model_config = {"populate_by_name": True}

    @property
    def is_borderline(self) -> bool:
        """Not eligible, but the engine ran — the monitor-and-manage case."""
        return not self.approved and not self.rejection_reasons


class EngineUnavailableError(RuntimeError):
    """The decision engine could not be reached or refused the request."""


def decide(assessment: PatientAssessment, *, url: str = ENGINE_URL, timeout: float = 30.0) -> DialysisDecision:
    """Run an assessment through the decision engine.

    Raises EngineUnavailableError rather than returning a partial answer: a
    caller must never be able to mistake a failed call for a recommendation.
    """
    try:
        response = requests.post(url, json=assessment.to_engine_payload(), timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise EngineUnavailableError(f"Decision engine at {url} did not answer: {exc}") from exc

    try:
        return DialysisDecision.model_validate(response.json())
    except ValueError as exc:
        raise EngineUnavailableError(f"Decision engine returned an unreadable response: {exc}") from exc
