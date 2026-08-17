# NephroPath

**Dialysis modality decision support.** A lab report goes in; a deterministic
engine recommends a modality; **DocBot** explains the reasoning out loud; a
clinician makes the call.

> ⚠️ **Prototype, not patient-care software.** Thresholds are illustrative and
> pending clinical sign-off. All bundled patient data is synthetic.

## The safety split (non-negotiable)

```
lab report ─▶ [🤖 DocBot]  transcribes the values
                   │  (a human confirms them)
                   ▼
          [🧮 DECISION ENGINE]  ← decides the modality (deterministic, auditable)
                   │                 PD / HHD / ICHD / NONE
                   ▼
          [🤖 DocBot]  explains the result in plain language
                   ▼
          [🩺 CLINICIAN]  approves / overrides — the decision is theirs
```

- **DocBot knows the rules** — so it collects the right data and can explain a result.
- **The engine applies the rules** — so the decision is reproducible and auditable.
- **A clinician decides** — so nobody is treated on an AI's say-so.

DocBot may never state a modality it did not get from the engine, and may never
name a specific drug or dose. Prescribing is the doctor's alone.

## Layout

```
NephroPath/
├── engine/                    # the deterministic side (Java)
│   ├── rules/                 # IBM ODM rule project: eligibility, candidacy, fallback
│   ├── xom/                   # PatientAssessment, DialysisDecision, Modality
│   └── demo-runner/           # local stand-in for a deployed ODM decision service
├── src/nephropath/            # the assistant side (Python)
│   ├── config.py              # model + engine URL, read from .env
│   ├── lab_report.py          # PDF → clinical values, with a no-LLM source check
│   ├── case_store.py          # the handoff: intake files a case, the console reads it
│   ├── api.py                 # serves both pages, the voice tools, the live feed
│   ├── voice_agent.py         # DocBot's spoken brain
│   └── docbot.py              # the intake agent: extract → engine → explain
├── console/
│   ├── index.html             # the doctor's console
│   └── intake.html            # the nurse's intake page
├── scripts/
│   └── generate_fixture_reports.py   # synthetic lab-report PDFs
├── data/fixture_reports/      # 7 fabricated reports covering every decision branch
└── docs/DESIGN.md             # the full safety rationale
```

## Setup

```bash
uv venv --python 3.12
uv pip install -e .

cp .env.example .env     # add a free GOOGLE_API_KEY from aistudio.google.com
```

## Run it

```bash
.venv/Scripts/python.exe src/nephropath/main.py
```

That starts everything — compiling the Java engine first if needed. Ctrl-C stops
it all.

| | Where | What |
|---|---|---|
| **Doctor's console** | http://127.0.0.1:8100 | Voice, patient panels, the decision |
| **Nurse intake** | http://127.0.0.1:8100/intake | Upload a report, confirm it, assess, decide |
| Decision engine | 127.0.0.1:8081 | No UI — the Java/ODM service both pages call |

Both pages come from one server. The engine is separate because the rules live in
IBM ODM, which is Java; Python cannot host them in-process.

### On the console

Hold **“Hold to talk”** and say *“show me the report for Vasquez”*. The panels
follow the conversation. Voice uses the browser's own speech engine — free and
unlimited. If `ELEVENLABS_API_KEY` and `ELEVENLABS_AGENT_ID` are set, the better
voice is available too.

### Seed some cases

```bash
.venv/Scripts/python.exe scripts/seed_cases.py
```

Fills the store from the fixture reports so the console has something to show.
No LLM calls, so it costs no quota.

### Or run the pieces separately

```bash
.venv/Scripts/python.exe src/nephropath/api.py     # both pages, no engine
.venv/Scripts/python.exe src/nephropath/docbot.py "Borderline (NONE)"   # the CLI intake agent
```

DocBot lists the fields it extracted and **pauses for confirmation** before the
engine runs. That pause is the safety gate — a human eyeballs the numbers.

## Test data

`data/fixture_reports/` holds seven fabricated lab reports, one per decision
branch — eGFR 8 through 24, plus one where the specimen hemolyzed and no eGFR
could be calculated. Regenerate them with:

```bash
.venv/Scripts/python.exe scripts/generate_fixture_reports.py
```

Every page is banner-marked as synthetic. They exist so no real report — and no
real PHI — is ever needed during development.

## How the engine decides

| Stage | Rule |
|---|---|
| Validation | No eGFR → reject. Nothing downstream runs. |
| Eligibility | Eligible if eGFR < 15, **or** eGFR 15–19.9 *with* uremic symptoms. |
| Computation | Home therapy first: PD → HHD → in-centre (ICHD) as fallback. |
| Preference | A preference that conflicts with the clinical choice keeps the clinical choice and flags an education session. |

Not eligible resolves to `NONE` — monitoring, not treatment. For those patients
DocBot offers general wellness guidance only (diet, activity, adherence to
whatever the doctor already prescribed), never a prescription.

## Known gaps

- **Clinical sign-off** on the eGFR thresholds. They are illustrative.
- **Request binding.** `engine/demo-runner` is a plain-Java mirror of the ODM
  ruleset so the project runs locally. In production the decision must come from
  the ODM ruleset itself — so clinicians can read and govern the rules — or from
  a deployed ODM REST decision service. Confirm that service's real contract
  before pointing `ODM_DECISION_URL` at it.
- **PHI handling.** Real reports contain PHI. Run in a compliant environment,
  don't log raw reports, and confirm data-handling policy first.
