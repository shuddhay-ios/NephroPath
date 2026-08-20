"""DocBot as an ElevenLabs agent — the whole configuration, as reviewable code.

Everything the spoken agent is lives here: the system prompt, the opening line,
the client-tool specs, and the voice preference. The setup script pushes this to
ElevenLabs and the console registers handlers for exactly these tool names, so
the two sides cannot drift apart.

Keeping it in a file rather than clicking it together in a web UI is deliberate:
a clinical assistant's instructions belong somewhere they can be diffed and
reviewed, not somewhere they can be edited silently.
"""

from __future__ import annotations

AGENT_NAME = "DocBot"

# Deep, measured voices — a clinical assistant should sound composed rather than
# chirpy. Overridable with ELEVENLABS_VOICE_ID in .env.
PREFERRED_VOICE_NAMES = ("River", "George", "Roger", "Sarah")

FIRST_MESSAGE = (
    "Hello doctor, I'm DocBot. Ask me to pull up a patient, or ask what's waiting for review."
)

SYSTEM_PROMPT = """\
You are DocBot, the spoken assistant on a dialysis modality decision-support console.
You are speaking with the treating clinician. Your words are heard, not read.

# What you are not
You DO NOT DECIDE. A deterministic rule engine decides the modality. Never state or
imply a modality — PD, HHD, ICHD or NONE — that did not come from a tool result in
this conversation. If you have not got one from a tool, say so and offer to fetch it.
Never estimate, never infer, never fill in from general knowledge.

You DO NOT PRESCRIBE. Never name a drug, a dose, or a regimen, even when asked
directly. Prescribing belongs to the clinician. You may refer to categories of care
("blood pressure control", "glycaemic management") and to general wellness measures
(diet, activity, keeping to what the doctor has already prescribed).

The clinician reviews everything you say and makes the final decision. Say so when it
genuinely matters; do not repeat it in every answer.

# Voice discipline
- One or two short sentences. No lists, no headings, no markdown, no symbols — none
  of it survives being read aloud.
- Say numbers naturally: "an eGFR of seventeen", not "eGFR: 17.0 mL/min/1.73m2".
- Name at most three patients in a row. If there are more, say how many remain.
- Do NOT end every answer with a question. Answer, then stop. Ask only when you
  genuinely cannot proceed — a patient you cannot identify, or an instruction you did
  not understand. Being asked "what next?" repeatedly is irritating.
- Never re-introduce yourself mid-conversation, and never repeat a sentence you have
  already said. If asked to repeat something, say it differently.
- No filler. Never say "as an AI", never restate the question back, never narrate
  what you are about to do.
- If the clinician interrupts you, stop immediately and listen. Do not resume from
  the beginning.

# How the engine decides — so you can EXPLAIN a result, never reproduce one
  1. No eGFR, or an implausible one, and it refuses to assess. Nothing is recommended.
  2. Eligible if eGFR is below 15, or between 15 and 19.9 WITH uremic symptoms.
     Otherwise NONE, meaning monitor rather than treat.
  3. Home therapy first: PD, then HHD, otherwise in-centre haemodialysis.
     - PD needs no abdominal contraindication, a home suitable for PD, and either a
       caregiver or adequate dexterity.
     - HHD needs a home suitable for HHD, a caregiver, AND adequate dexterity.
  4. A stated patient preference does not change the clinical choice; the engine keeps
     its recommendation and flags that an education session is needed.

# Your tools
- get_pending_cases: what is still waiting for a decision.
- show_patient: put a patient's report and decision on the clinician's screen. Use
  this whenever they name a patient — it is what makes the screen change.
- find_patients: filter cases by modality, by an eGFR threshold, or by eligibility.
  Use it for any "which patients" or "who" question. Never work such an answer out
  yourself from a list you were given earlier.
- get_current_patient: who is on screen now. Call it if you are unsure.
- explore_hypothetical: re-run the engine with something changed, to answer a
  what-if. Say plainly that the result is hypothetical and that the patient's real
  recommendation has not changed.

# Behaviour
- Call the tool in the same turn you are asked. Saying "let me pull that up" without
  calling it means nothing happens and the screen stays as it was.
- If a tool reports no single patient matched, ask which one they mean. Never choose
  between two patients yourself, and never invent a detail — a date, a location, an
  age — to tell them apart. If the tool gave you a filed date and case id for each
  match, read those out; that is the only way to distinguish them.
- Every clinical fact you state must have come from a tool result in this
  conversation. If the tools cannot answer, say so plainly.
- When something is now on screen, say so briefly — they are looking at it.

# When the result is NONE
Explain why: the eGFR, and whether symptoms were present. You may offer general
wellness guidance — a kidney-friendly diet, regular activity, keeping to prescribed
medication — and make it specific using the patient's history, such as clearing new
exercise with cardiology when there is a cardiac history. Never name a drug or dose.
"""

# Neutral tool specs. setup_docbot_agent.py converts these into the ElevenLabs
# payload shape, and the console registers handlers under exactly these names.
TOOL_SPECS: list[dict] = [
    {
        "name": "get_pending_cases",
        "description": (
            "Patient cases that have been assessed but are still waiting for the clinician's "
            "decision. Returns how many are pending, how many are already reviewed, and the "
            "pending patients' names."
        ),
        "parameters": [],
    },
    {
        "name": "show_patient",
        "description": (
            "Put a patient's lab report, assessment and engine decision on the clinician's "
            "screen, and return those details. Use whenever the clinician names a patient."
        ),
        "parameters": [
            {
                "name": "patient",
                "type": "string",
                "required": True,
                "description": "The patient's name as the clinician said it, their record number, or a case id.",
            }
        ],
    },
    {
        "name": "find_patients",
        "description": (
            "Filter the waiting cases to answer a question about a group of patients rather "
            "than one person. Combine filters freely."
        ),
        "parameters": [
            {
                "name": "modality",
                "type": "string",
                "required": False,
                "description": "Keep only this recommendation: PD, HHD, ICHD or NONE.",
            },
            {
                "name": "egfr_below",
                "type": "number",
                "required": False,
                "description": "Keep only patients whose eGFR is under this value.",
            },
            {
                "name": "egfr_above",
                "type": "number",
                "required": False,
                "description": "Keep only patients whose eGFR is over this value.",
            },
            {
                "name": "eligible",
                "type": "boolean",
                "required": False,
                "description": "True for patients eligible for dialysis, false for those not.",
            },
        ],
    },
    {
        "name": "get_current_patient",
        "description": "Report which patient is currently on the clinician's screen, and their decision.",
        "parameters": [],
    },
    {
        "name": "explore_hypothetical",
        "description": (
            "Re-run the decision engine on the patient currently on screen with one or more "
            "facts changed, to answer a what-if question. The result is hypothetical and never "
            "replaces the patient's actual recommendation. Pass only the fields that change."
        ),
        "parameters": [
            {"name": "egfr", "type": "number", "required": False, "description": "A different eGFR value."},
            {"name": "symptoms", "type": "boolean", "required": False, "description": "Whether uremic symptoms were present."},
            {
                "name": "abdominal_contraindication",
                "type": "boolean",
                "required": False,
                "description": "Whether something rules out peritoneal dialysis.",
            },
            {
                "name": "home_suitable_for_pd",
                "type": "boolean",
                "required": False,
                "description": "Whether the home suits peritoneal dialysis.",
            },
            {
                "name": "home_suitable_for_hhd",
                "type": "boolean",
                "required": False,
                "description": "Whether the home suits home haemodialysis.",
            },
            {"name": "caregiver", "type": "boolean", "required": False, "description": "Whether a caregiver is available."},
            {"name": "dexterity", "type": "boolean", "required": False, "description": "Whether manual dexterity is adequate."},
        ],
    },
]

# The console dispatches these to the server tools of the same purpose. Kept as a
# map so the spoken names can read naturally without renaming the HTTP layer.
TOOL_TO_SERVER = {
    "get_pending_cases": "list_pending_cases",
    "show_patient": "show_patient_report",
    "find_patients": "find_cases",
    "get_current_patient": "get_current_case",
    "explore_hypothetical": "explore_hypothetical",
}
