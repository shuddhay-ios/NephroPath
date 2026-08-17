package com.rules.demo;

import com.rules.xom.dialysismodalityrecommendationprocess.DialysisDecision;
import com.rules.xom.dialysismodalityrecommendationprocess.Modality;
import com.rules.xom.dialysismodalityrecommendationprocess.PatientAssessment;

/**
 * Runs a few sample patients through the demo engine and prints the output
 * DialysisDecision for each. This is the "see it work end-to-end" entry point.
 *
 * Compile & run — see demo-runner/README.md.
 */
public class RunDemo {

    public static void main(String[] args) {
        DialysisDecisionEngineDemo engine = new DialysisDecisionEngineDemo();

        // TC4-style: eligible, home OK for PD, has dexterity -> PD
        PatientAssessment pdCase = new PatientAssessment();
        pdCase.setEgfr(12);
        pdCase.setSymptoms(true);
        pdCase.setAbdominalContraindication(false);
        pdCase.setHomeSuitableForPD(true);
        pdCase.setCaregiver(false);
        pdCase.setDexterity(true);
        pdCase.setPreferredModality(Modality.PD);
        show("PD candidate (eGFR 12, home OK for PD, dexterity)", pdCase, engine);

        // TC5-style: PD blocked, HHD criteria met -> HHD
        PatientAssessment hhdCase = new PatientAssessment();
        hhdCase.setEgfr(10);
        hhdCase.setAbdominalContraindication(true);   // blocks PD
        hhdCase.setHomeSuitableForHHD(true);
        hhdCase.setCaregiver(true);
        hhdCase.setDexterity(true);
        hhdCase.setPreferredModality(Modality.HHD);
        show("HHD candidate (PD blocked, HHD criteria met)", hhdCase, engine);

        // TC6-style: nothing suitable -> ICHD (fallback)
        PatientAssessment ichdCase = new PatientAssessment();
        ichdCase.setEgfr(9);
        ichdCase.setSymptoms(true);
        // everything else false -> not PD, not HHD
        show("ICHD fallback (no home option viable)", ichdCase, engine);

        // Ineligible: eGFR 20, no symptoms -> NONE
        PatientAssessment noneCase = new PatientAssessment();
        noneCase.setEgfr(20);
        noneCase.setSymptoms(false);
        show("Not eligible (eGFR 20, no symptoms)", noneCase, engine);

        // Preference conflict: gets ICHD but wanted PD -> education session
        PatientAssessment conflictCase = new PatientAssessment();
        conflictCase.setEgfr(9);
        conflictCase.setSymptoms(true);
        conflictCase.setPreferredModality(Modality.PD); // but no home option -> ICHD
        show("Preference conflict (wants PD, clinically ICHD)", conflictCase, engine);

        // Missing data: eGFR not provided (NaN) -> rejected
        PatientAssessment missingCase = new PatientAssessment();
        missingCase.setEgfr(Double.NaN);
        show("Missing eGFR (rejected)", missingCase, engine);
    }

    private static void show(String title, PatientAssessment req,
                             DialysisDecisionEngineDemo engine) {
        DialysisDecision d = engine.decide(req);
        System.out.println("=== " + title + " ===");
        System.out.println("  approved                 : " + d.isApproved());
        System.out.println("  recommendedModality      : " + d.getRecommendedModality());
        System.out.println("  requiresEducationSession : " + d.isRequiresEducationSession());
        System.out.println("  rationale                : " + d.getRationale());
        System.out.println("  messages                 : " + d.getMessages());
        System.out.println("  rejectionReasons         : " + d.getRejectionReasons());
        System.out.println();
    }
}
