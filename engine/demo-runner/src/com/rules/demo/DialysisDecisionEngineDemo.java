package com.rules.demo;

import com.rules.xom.dialysismodalityrecommendationprocess.DialysisDecision;
import com.rules.xom.dialysismodalityrecommendationprocess.Modality;
import com.rules.xom.dialysismodalityrecommendationprocess.PatientAssessment;

/**
 * DEMO ONLY — a plain-Java stand-in for the IBM ODM ruleset.
 *
 * <p>This mirrors the four ruleflow stages (validation -> eligibility ->
 * computation -> post-processing) so you can COMPILE AND RUN the project with
 * just the JDK, without an ODM server. It operates on the real XOM classes
 * (PatientAssessment in, DialysisDecision out).
 *
 * <p>IMPORTANT: in production the decision MUST come from the ODM ruleset, not
 * from this file. The rules belong in ODM (so clinicians can read/govern them);
 * this Java copy exists only to demonstrate the flow locally. Keep the two in
 * sync, or better, call the deployed ODM decision service instead.
 *
 * <p>eGFR "missing" is represented as Double.NaN, since the XOM field is a
 * primitive double and cannot be null.
 */
public class DialysisDecisionEngineDemo {

    /**
     * Below this eGFR a patient is eligible regardless of symptoms.
     */
    public static final double KIDNEY_FAILURE_THRESHOLD =
            Double.parseDouble(System.getProperty("nephropath.egfr.failure", "15"));

    /**
     * Upper bound of the borderline band: at or below this, WITH uremic symptoms,
     * a patient is eligible.
     *
     * <p>Defaults to 19.9 because that is what both the source flowchart and the
     * ODM decision table say. It is a parameter rather than a literal because it
     * sits on a boundary reasonable people read differently — 19.9 may have been
     * shorthand for "just under 20", which is not the same rule for a patient
     * whose eGFR is reported as exactly 20. Run with
     * {@code -Dnephropath.egfr.borderline=20} to take the other reading.
     *
     * <p>Neither number has clinical sign-off. Making them visible and tunable is
     * the point: a threshold buried in an if-statement is a threshold nobody
     * reviews.
     */
    public static final double BORDERLINE_CEILING =
            Double.parseDouble(System.getProperty("nephropath.egfr.borderline", "19.9"));

    public DialysisDecision decide(PatientAssessment req) {
        DialysisDecision res = new DialysisDecision(); // starts: approved=false

        // --- Stage 1: validation -------------------------------------------
        if (Double.isNaN(req.getEgfr())) {
            res.reject("Missing eGFR value");
            return finish(res);
        }
        // A non-positive eGFR is not a measurement, it is almost always a value
        // that went missing and defaulted to zero somewhere upstream. Left
        // unchecked it satisfies "eGFR < 15" and the patient comes back eligible
        // with a modality — the worst possible reading of absent data. Rejecting
        // fails safe: it asks a human instead of guessing.
        if (req.getEgfr() <= 0) {
            res.reject("Implausible eGFR value (" + req.getEgfr() + ") — treated as missing");
            return finish(res);
        }

        // --- Stage 2: eligibility (mirrors the decision table) --------------
        double egfr = req.getEgfr();
        boolean eligible;
        if (egfr < KIDNEY_FAILURE_THRESHOLD) {
            eligible = true;                          // kidney failure
        } else if (egfr <= BORDERLINE_CEILING && req.isSymptoms()) {
            eligible = true;                          // borderline WITH symptoms
        } else {
            eligible = false;                         // borderline without symptoms, or above the band
            // The flowchart's ineligible branch says "fill ineligibilityReasons".
            // Without this a clinician sees NONE and no explanation, which is the
            // one output nobody can act on.
            if (egfr > BORDERLINE_CEILING) {
                res.addRejectionReason(String.format(
                        "eGFR %.1f is above the %.1f threshold for dialysis", egfr, BORDERLINE_CEILING));
            } else {
                res.addRejectionReason(String.format(
                        "eGFR %.1f is in the borderline range (%s to %s) but no uremic symptoms were reported",
                        egfr, trim(KIDNEY_FAILURE_THRESHOLD), trim(BORDERLINE_CEILING)));
            }
        }
        res.setApproved(eligible);

        // --- Stage 3: computation (only when eligible) ----------------------
        if (eligible) {
            boolean pdViable = !req.isAbdominalContraindication()
                    && req.isHomeSuitableForPD()
                    && (req.isCaregiver() || req.isDexterity());

            boolean hhdViable = req.isHomeSuitableForHHD()
                    && req.isCaregiver()
                    && req.isDexterity();

            // Priority cascade PD -> HHD -> ICHD (mutually exclusive, order-safe)
            if (pdViable) {
                res.setRecommendedModality(Modality.PD);
                // The next option the same cascade would have reached. ICHD is
                // always available, so there is always one behind PD and HHD.
                res.setAlternativeModality(hhdViable ? Modality.HHD : Modality.ICHD);
            } else if (hhdViable) {
                res.setRecommendedModality(Modality.HHD);
                res.setAlternativeModality(Modality.ICHD);
            } else {
                res.setRecommendedModality(Modality.ICHD);
                // ICHD is the fallback itself — nothing sits behind it, and
                // inventing one would imply an option the rules never found viable.
            }

            // Preference mismatch (only if a preference was actually given)
            Modality preferred = req.getPreferredModality();
            if (preferred != null && preferred != res.getRecommendedModality()) {
                res.setRequiresEducationSession(true);
                res.setRationale(
                        "Patient preference does not match clinical recommendation");
            }
        }

        return finish(res);
    }

    /** 15.0 reads as "15" and 19.9 stays "19.9" — thresholds are quoted to clinicians. */
    private static String trim(double value) {
        return value == Math.rint(value) ? String.valueOf((long) value) : String.valueOf(value);
    }

    // --- Stage 4: post-processing ------------------------------------------
    private DialysisDecision finish(DialysisDecision res) {
        if (res.isApproved()) {
            res.addMessage("Modality recommendation completed");
        } else {
            if (res.getRecommendedModality() == null) {
                res.setRecommendedModality(Modality.NONE);
            }
            res.addMessage("Patient is not eligible for dialysis");
        }
        return res;
    }
}
