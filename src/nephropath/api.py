"""The doctor's console backend: voice tools, live screen updates, session tokens.

The browser runs the conversation; this process runs the truth. Every question
the doctor asks out loud comes back here as a tool call, gets answered from the
case store or the decision engine, and — when it changes what should be on
screen — is pushed to the page over SSE so the panels follow the conversation.

The grounding contract from the rest of NephroPath carries into voice unchanged:
the browser forwards questions and never answers one, so DocBot can only say
what these tools return. The engine still decides; the doctor still decides.

Run:  .venv/Scripts/python.exe src/nephropath/api.py
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import threading
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from nephropath import spoken_check, voice_agent
from nephropath.case_store import Case, find_candidates, find_case, get_case, load_cases, save_case
from nephropath.config import ELEVENLABS_AGENT_ID, ELEVENLABS_API_KEY, PROJECT_ROOT
from nephropath.engine_client import EngineUnavailableError, PatientAssessment, decide
from nephropath.lab_report import extract_from_pdf, read_pdf_text

CONSOLE_DIR = PROJECT_ROOT / "console"
# 8000 is left alone deliberately: Job Scout's console uses it on this machine,
# and a port clash between two unrelated projects is a confusing way to fail.
CONSOLE_PORT = int(os.environ.get("NEPHROPATH_CONSOLE_PORT", "8100"))

ELEVENLABS_TOKEN_URL = "https://api.elevenlabs.io/v1/convai/conversation/token"


# --------------------------------------------------------------------------
# Screen state — what the doctor is looking at
# --------------------------------------------------------------------------


class Screen:
    """The case currently on screen, and everyone watching it.

    Process-wide on purpose: the console is one doctor at one desk. A real
    deployment needs this scoped per session, with authentication.
    """

    def __init__(self) -> None:
        self.case: Case | None = None
        self._subscribers: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str, payload: dict) -> None:
        """Push an event to every connected page. Never blocks on a slow client."""
        message = {"event": event, "payload": payload}
        for queue in list(self._subscribers):
            with suppress(asyncio.QueueFull):
                queue.put_nowait(message)

    def show(self, case: Case) -> None:
        self.case = case
        self.publish("case", case_payload(case))

    def log_tool(self, name: str, detail: str) -> None:
        """Surface a tool call in the transcript panel, so the doctor can see
        what DocBot actually did rather than take its word for it."""
        self.publish("tool", {"name": name, "detail": detail})


screen = Screen()


def friendly_error(exc: Exception) -> str:
    """Turn a provider exception into something a clinician can act on.

    A raw stack trace in a clinical UI buries whether the system is broken,
    rate-limited, or misconfigured — and all three need a different response
    from whoever is sitting in front of it.
    """
    text = str(exc)
    if "RESOURCE_EXHAUSTED" in text or "429" in text:
        return (
            "Daily quota reached. Type the values in by hand and continue — the "
            "engine does not use an AI, so the decision is unaffected."
        )
    if "NOT_FOUND" in text and "no longer available" in text:
        return "That model was retired by the provider. Set NEPHROPATH_EXTRACTION_MODEL in .env."
    if "API key" in text or "PERMISSION_DENIED" in text or "API_KEY_INVALID" in text:
        return "API key rejected. Check GOOGLE_API_KEY in .env."
    return text


def case_payload(case: Case) -> dict:
    """A case rendered for the browser."""
    return {
        "case_id": case.case_id,
        "label": case.label,
        "patient_name": case.patient_name,
        "mrn": case.mrn,
        "created_at": case.created_at,
        "lab_values": case.lab_values,
        "assessment": case.assessment.model_dump(),
        "decision": case.decision.model_dump(by_alias=True),
        "report_text": case.report_text,
        "report_filename": case.report_filename,
        "clinician_decision": case.clinician_decision,
        "clinician_note": case.clinician_note,
        "decided_at": case.decided_at,
        "is_reviewed": case.is_reviewed,
        "overrides_engine": case.overrides_engine,
    }


# --------------------------------------------------------------------------
# The tools DocBot may call
# --------------------------------------------------------------------------


def tool_list_pending_cases() -> dict:
    """Cases still waiting for a clinician's decision.

    Pending means undecided. A case the doctor has already ruled on is reported
    separately, so "what is waiting for me" does not keep surfacing work that is
    already finished.
    """
    everything = load_cases()
    pending = [c for c in everything if not c.is_reviewed]
    screen.log_tool("list_pending_cases", f"{len(pending)} pending of {len(everything)}")
    return {
        "count": len(pending),
        "reviewed_count": len(everything) - len(pending),
        "cases": [{"case_id": c.case_id, "patient": c.label, "summary": c.summary_line} for c in pending],
        "note": "All cases have been reviewed." if not pending else "",
    }


def tool_show_patient_report(patient: str) -> dict:
    """Put a patient's report and decision on the doctor's screen."""
    case = find_case(patient)
    if case is None:
        screen.log_tool("show_patient_report", f"no unique match for {patient!r}")
        candidates = find_candidates(patient)
        if len(candidates) > 1:
            # Real distinguishing facts only — filed date and case id, both from
            # the record itself. This is deliberate: two same-named patients used
            # to come back as identical labels with nothing to tell them apart,
            # which is exactly what led DocBot to invent a month rather than
            # admit it had no way to distinguish them.
            options = "; ".join(f"{c.label}, filed {c.filed_on}, case {c.case_id}" for c in candidates)
            note = (
                f"More than one case matches '{patient}': {options}. "
                "Ask the doctor which one, and use the case id to pull up that exact one."
            )
        else:
            available = [c.label for c in load_cases()]
            note = (
                f"No case matches '{patient}'. Ask which patient they mean. "
                f"Available: {', '.join(available) if available else 'none — no cases have been assessed yet'}."
            )
        return {"found": False, "note": note}

    screen.show(case)
    screen.log_tool("show_patient_report", case.label)
    a, d = case.assessment, case.decision
    return {
        "found": True,
        "on_screen": True,
        "patient": case.label,
        "egfr": a.egfr,
        "lab_values": case.lab_values,
        "symptoms": a.symptoms,
        "home_suitable_for_pd": a.home_suitable_for_pd,
        "home_suitable_for_hhd": a.home_suitable_for_hhd,
        "caregiver": a.caregiver,
        "dexterity": a.dexterity,
        "abdominal_contraindication": a.abdominal_contraindication,
        "stated_preference": a.preferred_modality,
        "history": {
            "past_surgeries": a.past_surgeries,
            "cardiac_history": a.cardiac_history,
            "blood_pressure": a.blood_pressure,
            "diabetes": a.diabetes,
        },
        "engine_decision": {
            "recommended_modality": d.recommended_modality,
            "eligible": d.approved,
            "requires_education_session": d.requires_education_session,
            "rationale": d.rationale,
            "messages": d.messages,
            "rejection_reasons": d.rejection_reasons,
        },
        "clinician_decision": (
            {
                "modality": case.clinician_decision,
                "note": case.clinician_note,
                "decided_at": case.decided_at,
                "overrides_engine": case.overrides_engine,
            }
            if case.is_reviewed
            else None
        ),
        "note": (
            "The report is now on the doctor's screen. "
            + (
                f"The clinician has already decided: {case.clinician_decision}."
                if case.is_reviewed
                else "No clinician decision has been recorded yet."
            )
        ),
    }


def tool_find_cases(
    modality: str | None = None,
    egfr_below: float | None = None,
    egfr_above: float | None = None,
    eligible: bool | None = None,
) -> dict:
    """Filter the waiting cases — the cohort questions a doctor actually asks."""
    matches = []
    for case in load_cases():
        egfr = case.assessment.egfr
        if modality and (case.decision.recommended_modality or "NONE").upper() != modality.upper():
            continue
        # A case with no eGFR cannot satisfy a threshold either way; excluding it
        # is honest, where treating a missing value as 0 would silently make it
        # the most urgent patient on the list.
        if egfr_below is not None and (egfr is None or egfr >= egfr_below):
            continue
        if egfr_above is not None and (egfr is None or egfr <= egfr_above):
            continue
        if eligible is not None and case.decision.approved != eligible:
            continue
        matches.append(case)

    criteria = ", ".join(
        part
        for part in (
            f"modality {modality.upper()}" if modality else "",
            f"eGFR below {egfr_below:g}" if egfr_below is not None else "",
            f"eGFR above {egfr_above:g}" if egfr_above is not None else "",
            ("eligible" if eligible else "not eligible") if eligible is not None else "",
        )
        if part
    ) or "no filter"

    screen.log_tool("find_cases", f"{criteria} — {len(matches)} match(es)")
    return {
        "criteria": criteria,
        "count": len(matches),
        "matches": [
            {
                "patient": c.label,
                "case_id": c.case_id,
                "egfr": c.assessment.egfr,
                "modality": c.decision.recommended_modality or "NONE",
                "eligible": c.decision.approved,
            }
            for c in matches
        ],
        "note": "No case matched." if not matches else "",
    }


def tool_get_current_case() -> dict:
    """What is on screen right now."""
    if screen.case is None:
        return {"on_screen": False, "note": "Nothing is on screen yet. Ask which patient to pull up."}
    return {"on_screen": True, **tool_show_patient_report(screen.case.case_id)}


def tool_explore_hypothetical(**changes: Any) -> dict:
    """Re-run the engine with altered inputs, to answer a what-if.

    Starts from the case on screen so "what if he had a caregiver" means this
    patient with one thing changed, not a blank patient with one thing set.
    """
    if screen.case is None:
        return {"note": "No case on screen. Pull up a patient first."}

    base = screen.case.assessment.model_dump()
    base.update({k: v for k, v in changes.items() if v is not None})
    altered = PatientAssessment.model_validate(base)

    try:
        result = decide(altered)
    except EngineUnavailableError as exc:
        return {"error": str(exc)}

    changed = ", ".join(f"{k}={v}" for k, v in changes.items() if v is not None) or "nothing"
    screen.log_tool("explore_hypothetical", changed)
    return {
        "hypothetical": True,
        "changed": changed,
        "would_recommend": result.recommended_modality,
        "would_be_eligible": result.approved,
        "actual_recommendation_unchanged": screen.case.decision.recommended_modality,
        "note": "HYPOTHETICAL only. The patient's actual recommendation is unchanged.",
    }


TOOLS = {
    "list_pending_cases": tool_list_pending_cases,
    "show_patient_report": tool_show_patient_report,
    "find_cases": tool_find_cases,
    "get_current_case": tool_get_current_case,
    "explore_hypothetical": tool_explore_hypothetical,
}


# --------------------------------------------------------------------------
# HTTP surface
# --------------------------------------------------------------------------


class ToolCall(BaseModel):
    name: str
    arguments: dict = {}


class Question(BaseModel):
    text: str
    history: list[tuple[str, str]] = []


class ClinicianDecision(BaseModel):
    """What the doctor actually decided, which may not be what the engine said."""

    modality: str
    note: str | None = None


class SpokenLine(BaseModel):
    """Something DocBot said, to be checked against the case on screen."""

    text: str


class IntakeDecision(BaseModel):
    """A confirmed assessment, submitted from the intake page.

    Module level, not nested in create_app: this file uses postponed annotation
    evaluation, so a class defined inside the factory cannot be resolved and
    FastAPI silently reads the body as a query parameter instead.
    """

    patient_name: str | None = None
    mrn: str | None = None
    lab_values: dict = {}
    assessment: PatientAssessment
    report_text: str | None = None
    report_filename: str | None = None
    # Set when the nurse has already seen the duplicate-MRN warning and chose to
    # file anyway (a genuine repeat assessment). False on the first attempt, so
    # the same PDF uploaded twice by mistake gets caught before it becomes two
    # look-alike pending cases with nothing to tell them apart.
    confirm_duplicate: bool = False


_SPOKEN = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

_SHOW_VERBS = ("show", "pull up", "open", "display", "bring up", "look at", "let's see", "lets see", "go to", "switch to")


def _spoken_count(n: int) -> str:
    """Small numbers as words — this text gets read aloud."""
    return _SPOKEN[n].capitalize() if n < len(_SPOKEN) else str(n)


def _intended_patient(text: str) -> Case | None:
    """The patient a 'show me X' request means, if it unambiguously names one.

    Deliberately conservative: it needs both a fetch-like verb and exactly one
    matching patient. Anything vaguer falls through to the model, because
    putting the wrong patient on a doctor's screen is worse than being slow.
    """
    lowered = (text or "").lower()
    if not any(verb in lowered for verb in _SHOW_VERBS):
        return None

    hits = []
    for case in load_cases():
        name = (case.patient_name or "").lower()
        if not name:
            continue
        # Surnames come first in "VASQUEZ, ROBERT E"; also try each given name.
        parts = [p.strip() for p in name.replace(",", " ").split() if len(p.strip()) > 2]
        if any(part in lowered for part in parts):
            hits.append(case)
    return hits[0] if len(hits) == 1 else None


def dispatch_by_name(name: str, **arguments: Any) -> dict:
    """Run a console tool by name. The one path both voice paths go through."""
    handler = TOOLS.get(name)
    if handler is None:
        return {"error": f"Unknown tool: {name}"}
    return handler(**arguments)


def create_app() -> FastAPI:
    # Swagger is on at /docs. It is genuinely useful here — every endpoint can be
    # read and tried without curl — and there is nothing to hide on a loopback-only
    # prototype. It should be turned OFF the moment this binds to a real interface,
    # since it advertises the whole surface to anyone who can reach it.
    app = FastAPI(
        title="NephroPath",
        description=(
            "Dialysis modality decision support. The engine decides, DocBot explains, "
            "a clinician decides. Prototype — all bundled patient data is synthetic."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url=None,
    )

    @app.get("/api/cases")
    def list_cases_route() -> dict:
        return {"cases": [case_payload(c) for c in load_cases()]}

    @app.get("/api/case/{case_id}")
    def get_case_route(case_id: str) -> dict:
        case = get_case(case_id)
        if case is None:
            raise HTTPException(status_code=404, detail="No such case")
        screen.show(case)
        return case_payload(case)

    @app.post("/api/case/{case_id}/decision")
    def record_decision(case_id: str, payload: ClinicianDecision) -> dict:
        """Record the clinician's decision on a case.

        This is the step the whole system exists to reach. The engine's
        recommendation is never altered — the clinician's choice is stored
        alongside it, so a disagreement stays visible instead of being
        overwritten by whoever spoke last.
        """
        case = get_case(case_id)
        if case is None:
            raise HTTPException(status_code=404, detail="No such case")

        modality = payload.modality.strip().upper()
        if modality not in ("PD", "HHD", "ICHD", "NONE"):
            raise HTTPException(status_code=422, detail=f"Not a modality: {payload.modality}")

        case.clinician_decision = modality
        case.clinician_note = (payload.note or "").strip() or None
        case.decided_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        save_case(case)

        screen.show(case)
        note = f"{case.label} — {modality}" + (" (overrides the engine)" if case.overrides_engine else "")
        screen.log_tool("clinician_decision", note)
        return case_payload(case)

    @app.post("/api/tools")
    def dispatch_tool(call: ToolCall) -> dict:
        """The single entry point for everything DocBot asks for.

        The browser forwards tool calls here and never answers one itself, so
        the voice can only report what this process returns.
        """
        handler = TOOLS.get(call.name)
        if handler is None:
            raise HTTPException(status_code=404, detail=f"Unknown tool: {call.name}")
        try:
            return handler(**call.arguments)
        except TypeError as exc:
            raise HTTPException(status_code=422, detail=f"Bad arguments for {call.name}: {exc}") from exc

    @app.get("/api/greeting")
    def greeting() -> dict:
        """DocBot's opening line.

        Written here rather than generated: it is the same every time, so a model
        round trip would only add a second of silence and burn quota to produce
        a sentence we already know.
        """
        # Count what is still UNDECIDED. Counting every stored case means a
        # doctor who has worked through their whole list is told the same number
        # tomorrow, and adding five new cases to seven finished ones reports
        # twelve — which makes the number worse than no number at all.
        everything = load_cases()
        pending = [c for c in everything if not c.is_reviewed]
        reviewed = len(everything) - len(pending)

        if not everything:
            waiting = "Nothing has been assessed yet."
        elif not pending:
            waiting = f"Nothing is waiting — all {_spoken_count(reviewed).lower()} cases are reviewed."
        elif len(pending) == 1:
            waiting = "One case is waiting for your review."
        else:
            waiting = f"{_spoken_count(len(pending))} cases are waiting for your review."

        return {
            "text": f"Hello doctor, I'm DocBot. {waiting} How can I help?",
            "count": len(pending),
            "reviewed": reviewed,
        }

    @app.post("/api/ask")
    def ask_route(question: Question) -> dict:
        """Answer a spoken question. Used by both the voice and chat paths.

        The browser sends what it heard and speaks back what this returns; it
        never answers anything itself, so DocBot can only say what the tools
        here allow.
        """
        screen.publish("heard", {"text": question.text})

        # "Show me Vasquez" is far and away the most common thing said here, and
        # waiting on a model round trip before the screen moves makes the whole
        # console feel slow. Recognise it directly and put the patient up now;
        # the model then narrates a result that is already on screen.
        note = ""
        preloaded = _intended_patient(question.text)
        if preloaded is not None:
            # The full tool result goes into the note, not a summary of it. Given
            # only a name and a verdict, a model will happily invent the eGFR to
            # round out the sentence — so it gets the real numbers or nothing.
            result = tool_show_patient_report(preloaded.case_id)
            note = (
                "ALREADY DONE — this patient is on the doctor's screen now. Do not call "
                "show_patient_report again for them. These are the ONLY facts you have about "
                "this patient; state nothing beyond them, and never fill in a number that is "
                "not here:\n" + json.dumps(result, indent=1, default=str)
            )

        try:
            answer = voice_agent.ask(question.text, dispatch_by_name, question.history, note=note)
        except Exception as exc:
            message = str(exc)
            if "RESOURCE_EXHAUSTED" in message or "429" in message:
                answer = "I have reached today's usage limit and cannot answer right now."
            elif preloaded is not None:
                # The screen still moved, so say the useful part rather than only the failure.
                answer = f"{preloaded.label} is on your screen. I cannot add anything right now."
            else:
                answer = "Something went wrong on my side. Please try again."
            screen.log_tool("error", message[:200])

        screen.publish("said", {"text": answer})
        return {"answer": answer}

    @app.post("/api/spoken/check")
    def check_spoken(line: SpokenLine) -> dict:
        """Verify the numbers in something DocBot said against the case on screen.

        Zero LLM calls — deterministic, like the lab-report source check. With a
        hosted voice agent the words are generated and spoken in one step, so this
        cannot prevent a wrong figure being heard; it can only make sure nobody
        goes on trusting one.
        """
        result = spoken_check.check(line.text, screen.case)
        if not result.ok:
            screen.log_tool("unverified", result.warning)
        return {
            "ok": result.ok,
            "warning": result.warning,
            "claims": [{"measurement": label, "said": said} for label, said in result.claims],
            "wrong": [
                {"measurement": label, "said": said, "recorded": actual} for label, said, actual in result.wrong
            ],
        }

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        """Server-sent events: panel updates that follow the conversation."""

        async def stream():
            queue = screen.subscribe()
            try:
                if screen.case is not None:  # a page joining mid-session sees the current case
                    yield f"data: {json.dumps({'event': 'case', 'payload': case_payload(screen.case)})}\n\n"
                while True:
                    try:
                        message = await asyncio.wait_for(queue.get(), timeout=20.0)
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                    yield f"data: {json.dumps(message)}\n\n"
            finally:
                screen.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.get("/api/voice/config")
    def voice_config() -> dict:
        """Whether voice is available, so the page can say why not."""
        return {
            "available": bool(ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID),
            "agent_id": ELEVENLABS_AGENT_ID or None,
        }

    @app.post("/api/voice/token")
    def voice_token() -> dict:
        """Mint a short-lived ElevenLabs session token.

        The API key stays in this process and never reaches the browser; the page
        gets a token good for one conversation and nothing more.
        """
        if not (ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID):
            raise HTTPException(
                status_code=503,
                detail="Voice is not configured. Set ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID in .env.",
            )
        try:
            response = requests.get(
                ELEVENLABS_TOKEN_URL,
                params={"agent_id": ELEVENLABS_AGENT_ID},
                headers={"xi-api-key": ELEVENLABS_API_KEY},
                timeout=15,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise HTTPException(status_code=502, detail=f"ElevenLabs refused the token request: {exc}") from exc
        return response.json()

    # ---- intake ----------------------------------------------------------

    @app.post("/api/intake/read")
    async def intake_read(file: UploadFile = File(...)) -> dict:
        """Read an uploaded lab report into values for a human to confirm."""
        raw = await file.read()
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw)
            path = Path(tmp.name)
        try:
            try:
                result = extract_from_pdf(path)
            except Exception as exc:
                # Keep the text regardless — the doctor can still read the report
                # even when the reader could not parse it.
                text = ""
                with suppress(Exception):
                    text = read_pdf_text(path)
                return {"ok": False, "error": friendly_error(exc), "report_text": text, "filename": file.filename}

            return {
                "ok": True,
                "values": result.values.model_dump(),
                "unverified": result.unverified,
                "report_text": result.source_text,
                "filename": file.filename,
            }
        finally:
            with suppress(OSError):
                path.unlink()

    @app.post("/api/intake/decide")
    def intake_decide(payload: IntakeDecision) -> dict:
        """Run a confirmed assessment and file the case for the doctor.

        Refuses a case about nobody. An accidental click on an empty form used to
        file a nameless case with no eGFR, which then sat in the doctor's worklist
        as "Unnamed / NONE" — noise that looks like a real patient until you open
        it. A missing eGFR is legitimate (a hemolysed specimen is a real case), but
        a missing patient is not.
        """
        if not (payload.patient_name or "").strip() and not (payload.mrn or "").strip():
            raise HTTPException(
                status_code=422,
                detail="A case needs a patient name or record number. Read a report, or type one in.",
            )

        mrn = (payload.mrn or "").strip()
        if mrn and not payload.confirm_duplicate:
            # Same MRN, still awaiting review: almost always the same report
            # uploaded twice, not two visits. A reviewed case is left alone —
            # re-assessing a real patient later is legitimate and should not be
            # blocked by their own history.
            pending = next(
                (c for c in load_cases() if c.mrn and c.mrn.strip().lower() == mrn.lower() and not c.is_reviewed),
                None,
            )
            if pending is not None:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "reason": "duplicate_mrn_pending",
                        "message": (
                            f"{pending.label} is already waiting for review, filed {pending.filed_on}. "
                            "File this as a new case anyway?"
                        ),
                        "existing_case_id": pending.case_id,
                    },
                )

        try:
            decision = decide(payload.assessment)
        except EngineUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        case = save_case(
            Case(
                patient_name=payload.patient_name or None,
                mrn=payload.mrn or None,
                lab_values={k: v for k, v in payload.lab_values.items() if v is not None},
                assessment=payload.assessment,
                decision=decision,
                report_filename=payload.report_filename,
                report_text=payload.report_text,
            )
        )
        return {"case_id": case.case_id, "decision": decision.model_dump(by_alias=True)}

    # ---- pages -----------------------------------------------------------

    def _page(name: str) -> FileResponse:
        path = CONSOLE_DIR / name
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"No page at {path}")
        return FileResponse(path)

    # The ElevenLabs SDK is vendored rather than pulled from a CDN at runtime, so
    # the console keeps working offline and cannot break because someone else's
    # host is down.
    if (CONSOLE_DIR / "vendor").is_dir():
        app.mount("/vendor", StaticFiles(directory=CONSOLE_DIR / "vendor"), name="vendor")

    @app.get("/")
    def console_page() -> FileResponse:
        return _page("index.html")

    @app.get("/intake")
    def intake_page() -> FileResponse:
        return _page("intake.html")

    return app


def serve_in_thread(port: int = CONSOLE_PORT) -> threading.Thread:
    """Run the console on a background thread, so one process can host both surfaces.

    The screen state and the case store are process-wide, so the intake page and
    the console genuinely share them — the same reason Job Scout runs its wizard
    and voice console together rather than as two deployments.
    """
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True, name="nephropath-console")
    thread.start()
    return thread


if __name__ == "__main__":
    import uvicorn

    print(f"NephroPath doctor console: http://127.0.0.1:{CONSOLE_PORT}")
    uvicorn.run(create_app(), host="127.0.0.1", port=CONSOLE_PORT, log_level="warning")
