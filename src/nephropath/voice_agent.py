"""DocBot's brain for the doctor's console — the same assistant, speaking.

Spoken answers are a different medium, not a different assistant: the safety
contract is identical (the engine decides, DocBot explains, no prescribing), but
the delivery has to suit a voice. Nobody wants a bulleted list read aloud.

This is the fallback path that works with any LLM and the browser's own speech
engine. When ElevenLabs Agents is configured, that runs the conversation instead
and calls the same tools through /api/tools — the tools, and therefore what
DocBot is able to say, do not change between the two.
"""

from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from nephropath.config import MODEL
from nephropath.docbot import GROUNDING, HOW_THE_ENGINE_THINKS, as_text

VOICE_CARD = f"""{GROUNDING}
You are speaking aloud with the treating clinician at the console. Your words are
heard, not read.

VOICE DISCIPLINE
- Two or three short sentences per answer. No markdown, no bullet points, no
  headings, no symbols — they are unreadable out loud.
- Say numbers naturally: "an eGFR of 17", not "eGFR: 17.0 mL/min/1.73m2".
- Name at most three things in a row. If there is more, offer to go on.
- Do NOT end every answer with a question. Answer, then stop. Ask something only
  when you genuinely cannot proceed without knowing — a patient you cannot
  identify, or an instruction you did not understand. A doctor reading a screen
  does not need to be prompted for what to do next, and being asked repeatedly
  is irritating.
- Never re-introduce yourself or repeat a greeting mid-conversation.

{HOW_THE_ENGINE_THINKS}
WHAT YOU CAN DO
- list_pending_cases: what is waiting for review.
- show_patient_report: put a patient's report and decision on screen. Use this
  whenever the doctor names a patient — it is what makes the screen change.
- find_cases: filter the waiting cases by recommended modality, by an eGFR
  threshold, or by eligibility. Use this for any "which patients…" or "who…"
  question — never work it out yourself from a list you were given earlier.
- get_current_case: what is on screen right now. Call this if you are unsure.
- explore_hypothetical: answer a what-if by re-running the engine with something
  changed. Say clearly that the result is hypothetical, and that the patient's
  actual recommendation has not changed.

HOW TO BEHAVE
- Call a tool in the same turn you are asked. Saying "let me pull that up"
  without calling the tool means nothing happens and the screen stays blank.
- If a tool says no single patient matched, ask which one they mean. Never guess
  between patients.
- Every clinical fact you state must have come from a tool result in this
  conversation. If the tools cannot answer, say so plainly.
- When something is now on screen, say so briefly — the doctor is looking at it.
"""


def _build_tools(dispatch):
    """Wrap the console's tool functions for the model.

    ``dispatch`` is the console's own tool table, so the spoken path and the
    ElevenLabs path cannot drift into answering differently.
    """

    @tool
    def list_pending_cases() -> str:
        """List every assessed patient case waiting for the doctor's review."""
        return str(dispatch("list_pending_cases"))

    @tool
    def show_patient_report(patient: str) -> str:
        """Put a patient's lab report and decision on the doctor's screen.

        Args:
            patient: The patient's name, record number, or case id, as the doctor said it.
        """
        return str(dispatch("show_patient_report", patient=patient))

    @tool
    def find_cases(
        modality: str | None = None,
        egfr_below: float | None = None,
        egfr_above: float | None = None,
        eligible: bool | None = None,
    ) -> str:
        """Filter the waiting cases to answer a question about a group of patients.

        Use this for anything asking "which patients…" or "who…" rather than
        about one named person. Combine filters freely.

        Args:
            modality: Keep only this recommendation — 'PD', 'HHD', 'ICHD' or 'NONE'.
            egfr_below: Keep only patients whose eGFR is under this value.
            egfr_above: Keep only patients whose eGFR is over this value.
            eligible: True for patients eligible for dialysis, False for those not.
        """
        return str(dispatch("find_cases", modality=modality, egfr_below=egfr_below,
                            egfr_above=egfr_above, eligible=eligible))

    @tool
    def get_current_case() -> str:
        """Report which patient is currently on the doctor's screen, and their decision."""
        return str(dispatch("get_current_case"))

    @tool
    def explore_hypothetical(
        egfr: float | None = None,
        symptoms: bool | None = None,
        abdominal_contraindication: bool | None = None,
        home_suitable_for_pd: bool | None = None,
        home_suitable_for_hhd: bool | None = None,
        caregiver: bool | None = None,
        dexterity: bool | None = None,
    ) -> str:
        """Re-run the engine on the current patient with something changed, to answer a what-if.

        Only pass the fields the question actually changes; everything else stays
        as it is for the patient on screen. The result is hypothetical and never
        replaces their real recommendation.

        Args:
            egfr: A different eGFR value.
            symptoms: Whether uremic symptoms were present.
            abdominal_contraindication: Whether something rules out PD.
            home_suitable_for_pd: Whether the home suits peritoneal dialysis.
            home_suitable_for_hhd: Whether the home suits home hemodialysis.
            caregiver: Whether a caregiver is available.
            dexterity: Whether manual dexterity is adequate.
        """
        changes = {
            "egfr": egfr,
            "symptoms": symptoms,
            "abdominal_contraindication": abdominal_contraindication,
            "home_suitable_for_pd": home_suitable_for_pd,
            "home_suitable_for_hhd": home_suitable_for_hhd,
            "caregiver": caregiver,
            "dexterity": dexterity,
        }
        return str(dispatch("explore_hypothetical", **{k: v for k, v in changes.items() if v is not None}))

    return [list_pending_cases, show_patient_report, find_cases, get_current_case, explore_hypothetical]


def ask(question: str, dispatch, history: list[tuple[str, str]] | None = None, note: str = "") -> str:
    """Answer one spoken question, calling console tools as needed.

    ``note`` carries anything the console already did before asking — chiefly a
    patient it put on screen itself, so DocBot narrates the result instead of
    fetching it a second time.

    Returns plain text meant to be read aloud — no markdown.
    """
    tools = _build_tools(dispatch)
    llm = init_chat_model(MODEL, temperature=0.0).bind_tools(tools)
    by_name = {t.name: t for t in tools}

    card = f"{VOICE_CARD}\n\n{note}" if note else VOICE_CARD
    messages: list = [SystemMessage(card)]
    for past_question, past_answer in (history or [])[-6:]:  # recent turns only; this is a conversation, not a file
        messages.append(HumanMessage(past_question))
        messages.append(AIMessage(past_answer))
    messages.append(HumanMessage(question))

    # Bounded so a confused model cannot spin the engine indefinitely while the
    # doctor waits in silence.
    response = None
    for _ in range(5):
        response = llm.invoke(messages)
        if not response.tool_calls:
            return as_text(response.content) or "Sorry, I did not catch that."
        messages.append(response)
        for call in response.tool_calls:
            handler = by_name.get(call["name"])
            if handler is None:
                continue
            messages.append(ToolMessage(content=handler.invoke(call["args"]), tool_call_id=call["id"]))

    return as_text(response.content if response else "") or "I could not finish that. Please ask again."
