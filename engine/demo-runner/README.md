# Demo runner — see the Java work end-to-end

A tiny, plain-JDK program that runs sample patients through the decision logic
using your **real XOM classes** (`PatientAssessment` in, `DialysisDecision` out).
No ODM server needed — great for understanding and demos.

> ⚠️ **Demo stand-in.** `DialysisDecisionEngineDemo.java` mirrors the ODM rules
> so the project runs locally. In production the decision must come from the
> **ODM ruleset** (so clinicians can read/govern the rules), or from the
> deployed ODM REST decision service. Keep this Java copy in sync, or replace it
> with a real engine call.

## Run it

From the `dialysis-modality-drawio/` folder:

```bash
XOM="dialysis-modality-recommendation-process-xom/src/com/rules/xom/dialysismodalityrecommendationprocess"
javac -d demo-runner/out "$XOM/PatientAssessment.java" "$XOM/DialysisDecision.java" "$XOM/Modality.java" demo-runner/src/com/rules/demo/*.java
java -cp demo-runner/out com.rules.demo.RunDemo
```

(Windows PowerShell: set `$XOM` with the same path and use the same two commands.)

You'll see the output `DialysisDecision` for PD / HHD / ICHD / NONE / preference
conflict / missing-data cases.

## How it connects to the AI intake agent

```
📄 notes ─▶ 🤖 ai-agent-prototype (fills PatientAssessment)
                     │  JSON
                     ▼
        🧮 this engine / the ODM service  ─▶ DialysisDecision
                     │
                     ▼
              🩺 doctor decides
```

The intake agent (`../ai-agent-prototype/`) produces the filled
`PatientAssessment`; this runner (or the real ODM service) turns it into a
`DialysisDecision`.
