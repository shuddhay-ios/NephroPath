# DocBot — Dialysis Intake Agent (Prototype Design)

> **Status: prototype.** This describes DocBot, an AI *assistant* that wraps a
> deterministic ODM decision service. The AI never decides the modality — it
> prepares the data, calls the engine, and explains the result. A clinician
> signs off. Thresholds are illustrative pending clinical review.

## 1. The safety split (non-negotiable)

```
Messy notes ─▶ [🤖 AI intake agent]  extracts fields
                     │  (human confirms extracted fields)
                     ▼
             [🧮 ODM DECISION ENGINE]  ← decides modality (deterministic, auditable)
                     │
                     ▼
        [🤖 AI explanation]  plain-language write-up
                     ▼
             [🩺 CLINICIAN]  approves / overrides
```

- **The agent knows the rules** (so it collects the right data and can explain).
- **The engine applies the rules** (so the decision is reproducible and auditable).
- **A human decides** (so nobody is treated on an AI's say-so).

The agent must **never** output a modality itself. The only source of a
recommendation is the `recommend_dialysis_modality` tool, which calls the engine.

## 2. What the agent reads — the "Rule Card"

The Rule Card is the agent's system prompt (see `RULE_CARD` in
`dialysis_intake_agent.py`). It tells the agent:

- The exact fields the engine needs (mirrors `PatientAssessment`).
- How the engine thinks — so it knows what to collect and can explain *why*.
- Hard rules for the agent: never invent a value, ask when data is missing,
  show extracted facts for confirmation, never pick the modality itself.

## 3. The tool — how the agent calls the engine

`recommend_dialysis_modality` (strict JSON schema). Inputs mirror
`PatientAssessment`; the tool POSTs them to the deployed ODM REST decision
service and returns the `DialysisDecision` verbatim.

| Input (tool) | Maps to (`PatientAssessment`) |
|---|---|
| `egfr` *(required)* | `egfr` |
| `symptoms` | `symptoms` |
| `abdominal_contraindication` | `abdominalContraindication` |
| `home_suitable_for_pd` | `homeSuitableForPD` |
| `home_suitable_for_hhd` | `homeSuitableForHHD` |
| `caregiver` | `caregiver` |
| `dexterity` | `dexterity` |
| `preferred_modality` | `preferredModality` (PD/HHD/ICHD or omit) |

Returns: `recommendedModality`, `approved`, `requiresEducationSession`,
`rationale`, `messages`.

## 4. Human-in-the-loop gate

The prototype uses a **manual agentic loop** (not the auto tool-runner) so it can
pause between "agent proposes the extracted fields" and "engine runs":

1. Agent reads notes → emits a `tool_use` with the fields it extracted.
2. The harness **prints the fields and asks the operator to confirm** before
   calling the engine. (This is the safety gate — a nurse eyeballs the numbers.)
3. On confirm, the engine runs; its result goes back to the agent.
4. Agent explains the result in plain language for the clinician.

## 5. Guardrails baked in

| Risk | Mitigation |
|---|---|
| Agent invents a modality | It *can't decide* — only the tool returns one |
| Agent misreads a number | Fields are shown + confirmed before the engine runs |
| Non-reproducible answer | The engine is deterministic — same input, same output |
| No accountability | Engine returns `rationale`; a clinician signs off |
| Agent proceeds on missing data | Rule Card instructs it to ask, not assume |

## 6. Known gaps (must resolve before real use)

- **Request binding.** The HTDS payloads in `tests/` are nested
  (`clinicalAssessment`/`homeAssessment`/…) but `rules/variables.var` declares
  flat `patientAssessment`/`dialysisDecision`. Confirm the deployed decision
  service's real request/response contract and update `call_engine()` to match.
- **Clinical sign-off** on the eGFR thresholds (see the ruleset fixes).
- **PHI handling.** Real notes contain PHI — run in a HIPAA-compliant
  environment, don't log raw notes, and confirm data-handling policy.
- This prototype is for demonstration, not patient care.
