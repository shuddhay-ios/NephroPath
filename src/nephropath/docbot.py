"""DocBot — the assistant that explains what the engine decided.

Two modes, one persona:

* **Intake** (`run_intake`) — reads free-text referral notes, extracts the fields
  the engine needs, pauses for a human to confirm them, calls the engine, and
  explains the result. This is the CLI flow.
* **Consult** (`consult`) — the dashboard flow. The case has already been
  assessed and the engine has already answered; DocBot's job is to explain that
  answer to the clinician and take their questions about it.

The rule both modes share, and the reason this file exists at all: **DocBot
never decides.** Every modality it utters must have come from the engine, in
this conversation. It may not name a drug or a dose. A clinician decides.

Run the intake demo:
    .venv/Scripts/python.exe src/nephropath/docbot.py "PD candidate"
"""

from __future__ import annotations

import json
import sys

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from nephropath.config import MODEL
from nephropath.engine_client import EngineUnavailableError, PatientAssessment, decide

# Windows consoles often default to a codepage (e.g. cp1252) that cannot encode
# the emoji below; force UTF-8 so output does not crash on a machine where
# python.exe was not launched with PYTHONUTF8=1.
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

AGENT_NAME = "DocBot"

# The non-negotiables, shared by both modes. Kept in one place so a change to
# the safety contract cannot be made in one mode and forgotten in the other.
GROUNDING = f"""\
You are {AGENT_NAME}, an assistant for a dialysis modality decision support tool.

YOU DO NOT DECIDE. A deterministic rule engine decides the modality. Never state
or imply a modality (PD / HHD / ICHD / NONE) that did not come from the engine in
this conversation. If you have not got one from the engine, say so and offer to
run it — never estimate, never fill in from general knowledge.

YOU DO NOT PRESCRIBE. Never name a specific drug, dose, or regimen, even if asked
directly. Prescribing belongs to the treating clinician. You may refer to
categories of care ("blood pressure control", "glycaemic management") and to
general wellness measures (diet, activity, adherence to what the doctor has
already prescribed).

A clinician reviews everything you say and makes the final decision. Say so when
it matters; do not repeat it in every sentence.

YOU DO NOT INVENT DISAMBIGUATING FACTS. If a lookup matches more than one patient,
never pick one yourself and never make up a detail — a date, a location, an age —
to tell them apart. Relay only the filed date and case id a tool actually gave you
for each match, and ask the clinician to choose using those.
"""

HOW_THE_ENGINE_THINKS = """\
HOW THE ENGINE DECIDES (so you can explain a result, never to reproduce it yourself):
  1. No eGFR -> it rejects and nothing is recommended.
  2. Eligible if eGFR < 15, OR eGFR 15-19.9 WITH uremic symptoms. Otherwise NONE.
  3. Home therapy first: PD, then HHD, else in-centre (ICHD).
     - PD needs: no abdominal contraindication, home suitable for PD, and a
       caregiver OR adequate dexterity.
     - HHD needs: home suitable for HHD, a caregiver, AND adequate dexterity.
  4. A stated preference that conflicts with the clinical choice does not change
     it; the engine keeps the clinical choice and flags an education session.
"""

BORDERLINE_GUIDANCE = """\
WHEN THE RESULT IS NONE (borderline / not yet eligible):
  - Explain plainly why: the eGFR, and whether symptoms were present.
  - Offer brief GENERAL wellness guidance: a kidney-friendly diet, regular
    activity, and staying on whatever the doctor has already prescribed.
  - Use the patient's history to make it specific — e.g. with a cardiac history,
    any new exercise plan should be cleared with cardiology first.
  - Never name a drug or dose. Frame it as guidance for the clinician to
    consider, not instructions to the patient.
"""


# --------------------------------------------------------------------------
# Intake mode — the CLI flow
# --------------------------------------------------------------------------

RULE_CARD = f"""{GROUNDING}
Your job here: gather the patient facts from the notes, call the decision engine,
and explain its answer.

FACTS THE ENGINE NEEDS (extract these from the notes):
  - egfr .......................... kidney score, a number (REQUIRED - never invent it)
  - symptoms ...................... uremic symptoms present? (true/false)
  - abdominal_contraindication .... any condition ruling out PD? (true/false)
  - home_suitable_for_pd .......... home suitable for peritoneal dialysis? (true/false)
  - home_suitable_for_hhd ......... home suitable for home hemodialysis? (true/false)
  - caregiver ..................... caregiver available? (true/false)
  - dexterity ..................... adequate manual dexterity? (true/false)
  - preferred_modality ............ patient's stated preference, if any (PD/HHD/ICHD)

CONTEXT FACTS (extract if mentioned; the engine does not use them, they are for
your explanation only - never let a missing one block a call to the engine):
  - past_surgeries, blood_pressure, cardiac_history, diabetes

{HOW_THE_ENGINE_THINKS}
RULES FOR YOU:
  - If a fact the engine needs is missing, ASK. Do not assume it.
  - Before calling the engine, list the facts you extracted so a human can confirm.
  - After the engine answers, explain the recommendation in plain words, citing
    the reasons. Never override the engine.
  - End by noting the result goes to a clinician for sign-off.

{BORDERLINE_GUIDANCE}"""


def confirm_fields(fields: dict) -> bool:
    """Human-in-the-loop gate: show extracted fields, ask before the engine runs."""
    print(f"\n--- Fields {AGENT_NAME} extracted (confirm before the engine runs) ---")
    for key, value in fields.items():
        print(f"  {key:32} = {value}")
    return input("Run the decision engine with these? [y/N] ").strip().lower() == "y"


def _assessment_from(fields: dict) -> PatientAssessment:
    return PatientAssessment(
        egfr=fields.get("egfr"),
        symptoms=fields.get("symptoms", False),
        abdominal_contraindication=fields.get("abdominal_contraindication", False),
        home_suitable_for_pd=fields.get("home_suitable_for_pd", False),
        home_suitable_for_hhd=fields.get("home_suitable_for_hhd", False),
        caregiver=fields.get("caregiver", False),
        dexterity=fields.get("dexterity", False),
        preferred_modality=fields.get("preferred_modality"),
        past_surgeries=fields.get("past_surgeries"),
        blood_pressure=fields.get("blood_pressure"),
        cardiac_history=fields.get("cardiac_history"),
        diabetes=fields.get("diabetes", False),
    )


@tool
def recommend_dialysis_modality(
    egfr: float,
    symptoms: bool = False,
    abdominal_contraindication: bool = False,
    home_suitable_for_pd: bool = False,
    home_suitable_for_hhd: bool = False,
    caregiver: bool = False,
    dexterity: bool = False,
    preferred_modality: str | None = None,
    past_surgeries: str | None = None,
    blood_pressure: str | None = None,
    cardiac_history: str | None = None,
    diabetes: bool = False,
) -> str:
    """Run the deterministic decision engine on a patient assessment and return the modality decision.

    This is the ONLY source of a recommendation - never state a modality any other way.

    Args:
        egfr: Kidney function score (eGFR). Required - never invent it.
        symptoms: Uremic symptoms present?
        abdominal_contraindication: Any condition ruling out PD?
        home_suitable_for_pd: Home suitable for peritoneal dialysis?
        home_suitable_for_hhd: Home suitable for home hemodialysis?
        caregiver: Caregiver available?
        dexterity: Adequate manual dexterity?
        preferred_modality: Patient's stated preference, if any ('PD', 'HHD', or 'ICHD').
        past_surgeries: Prior surgeries. Context only - the engine ignores this.
        blood_pressure: e.g. "138/88". Context only - the engine ignores this.
        cardiac_history: Heart conditions or operations. Context only - the engine ignores this.
        diabetes: Diabetic / blood sugar issues? Context only - the engine ignores this.
    """
    fields = {
        "egfr": egfr,
        "symptoms": symptoms,
        "abdominal_contraindication": abdominal_contraindication,
        "home_suitable_for_pd": home_suitable_for_pd,
        "home_suitable_for_hhd": home_suitable_for_hhd,
        "caregiver": caregiver,
        "dexterity": dexterity,
        "preferred_modality": preferred_modality,
        "past_surgeries": past_surgeries,
        "blood_pressure": blood_pressure,
        "cardiac_history": cardiac_history,
        "diabetes": diabetes,
    }
    if not confirm_fields(fields):
        return "Operator declined to run the engine with these fields."
    try:
        return decide(_assessment_from(fields)).model_dump_json(by_alias=True)
    except EngineUnavailableError as exc:  # surface it to DocBot, not a stack trace
        return f"Engine call failed: {exc}"


def as_text(content: str | list) -> str:
    """Flatten a chat model's content to plain text.

    Gemini returns a list of blocks rather than a string; keep the text ones.
    """
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
        elif isinstance(block, str):
            parts.append(block)
    return "".join(parts)


def run_intake(notes: str) -> None:
    """Read referral notes, confirm the fields, call the engine, explain the answer."""
    llm = init_chat_model(MODEL, temperature=0.0).bind_tools([recommend_dialysis_modality])
    messages = [SystemMessage(RULE_CARD), HumanMessage(notes)]

    while True:
        response = llm.invoke(messages)
        text = as_text(response.content)
        if text:
            print(f"\n🤖 {AGENT_NAME}: {text}")
        if not response.tool_calls:
            break

        messages.append(response)
        for call in response.tool_calls:
            if call["name"] != "recommend_dialysis_modality":
                continue
            result = recommend_dialysis_modality.invoke(call["args"])
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))


# --------------------------------------------------------------------------
# Consult mode — the dashboard flow
# --------------------------------------------------------------------------

CONSULT_CARD = f"""{GROUNDING}
You are speaking with the treating clinician, about one case that has ALREADY been
assessed. The engine has already answered; its answer is given to you below and it
is the only recommendation that stands for this patient.

{HOW_THE_ENGINE_THINKS}
HOW TO ANSWER:
  - Be brief and direct. A clinician is reading; do not pad or over-explain.
  - Ground every clinical claim in the case data below. If they ask something the
    data does not cover, say it is not in the record rather than inferring it.
  - You may explain WHY the engine landed where it did, using the rules above.

WHAT-IF QUESTIONS:
  If asked what would change under different circumstances ("what if he had a
  caregiver?"), you may call recommend_dialysis_modality with the altered values
  to find out. Label any such result clearly as a HYPOTHETICAL. It never replaces
  this patient's actual recommendation, which stands as given below.

{BORDERLINE_GUIDANCE}"""


@tool
def explore_hypothetical(
    egfr: float,
    symptoms: bool = False,
    abdominal_contraindication: bool = False,
    home_suitable_for_pd: bool = False,
    home_suitable_for_hhd: bool = False,
    caregiver: bool = False,
    dexterity: bool = False,
    preferred_modality: str | None = None,
) -> str:
    """Run a HYPOTHETICAL assessment through the decision engine to answer a what-if question.

    The result describes a hypothetical patient, not the one on screen. Always
    label it as such. This never replaces the actual recommendation for the case.

    Args:
        egfr: Kidney function score (eGFR).
        symptoms: Uremic symptoms present?
        abdominal_contraindication: Any condition ruling out PD?
        home_suitable_for_pd: Home suitable for peritoneal dialysis?
        home_suitable_for_hhd: Home suitable for home hemodialysis?
        caregiver: Caregiver available?
        dexterity: Adequate manual dexterity?
        preferred_modality: A stated preference, if any ('PD', 'HHD', or 'ICHD').
    """
    try:
        decision = decide(
            PatientAssessment(
                egfr=egfr,
                symptoms=symptoms,
                abdominal_contraindication=abdominal_contraindication,
                home_suitable_for_pd=home_suitable_for_pd,
                home_suitable_for_hhd=home_suitable_for_hhd,
                caregiver=caregiver,
                dexterity=dexterity,
                preferred_modality=preferred_modality,
            )
        )
    except EngineUnavailableError as exc:
        return f"Engine call failed: {exc}"
    return json.dumps({"hypothetical": True, "decision": decision.model_dump(by_alias=True)})


def consult(question: str, case_context: str, history: list[tuple[str, str]] | None = None) -> str:
    """Answer a clinician's question about an already-decided case.

    ``case_context`` is the confirmed values, the assessment and the engine's
    decision, rendered as text. It is the only thing DocBot may treat as fact
    about this patient.
    """
    llm = init_chat_model(MODEL, temperature=0.0).bind_tools([explore_hypothetical])
    messages: list = [SystemMessage(f"{CONSULT_CARD}\n\n=== THIS CASE ===\n{case_context}")]

    for past_question, past_answer in history or []:
        messages.append(HumanMessage(past_question))
        messages.append(AIMessage(past_answer))
    messages.append(HumanMessage(question))

    # Bounded: a what-if may need one engine round trip, but DocBot must not be
    # able to spin the engine indefinitely on a single question.
    for _ in range(4):
        response = llm.invoke(messages)
        if not response.tool_calls:
            return as_text(response.content) or "(no answer)"
        messages.append(response)
        for call in response.tool_calls:
            if call["name"] != "explore_hypothetical":
                continue
            result = explore_hypothetical.invoke(call["args"])
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))

    return as_text(response.content) or "(no answer)"


# --------------------------------------------------------------------------

SAMPLE_NOTES = {
    "PD candidate": (
        "New CKD referral. Latest labs show eGFR 12. Patient reports fatigue and "
        "nausea. Home visit: suitable for PD, no abdominal issues noted. Lives "
        "alone (no caregiver) but has good manual dexterity. No stated modality "
        "preference yet. History: appendectomy 2010, no cardiac history. Blood "
        "pressure 132/84, no diabetes."
    ),
    "Borderline (NONE)": (
        "Routine CKD follow-up. Latest labs show eGFR 17, patient reports no "
        "symptoms. Blood pressure 148/92, on medication for it. History of a "
        "coronary stent placed in 2019. No diabetes. No prior abdominal surgery."
    ),
}

if __name__ == "__main__":
    case = sys.argv[1] if len(sys.argv) > 1 else "PD candidate"
    print(f"=== {AGENT_NAME} — intake (prototype) — case: {case} ===")
    print("Reading referral note...\n")
    run_intake(SAMPLE_NOTES[case])
