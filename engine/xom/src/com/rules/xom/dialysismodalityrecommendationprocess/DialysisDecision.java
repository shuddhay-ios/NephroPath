package com.rules.xom.dialysismodalityrecommendationprocess;

import java.util.List;
import java.util.ArrayList;

public class DialysisDecision {
    private boolean approved;
    private List<String> messages;
    private List<String> rejectionReasons;
    private Modality recommendedModality;
    // The flowchart's final step is "Emit recommended + alternative modality".
    // The alternative is the option the same cascade would have reached had the
    // recommended one not been viable — so a clinician overriding the engine can
    // see what else the rules considered workable, rather than choosing blind.
    private Modality alternativeModality;
    private boolean requiresEducationSession;
    private String rationale;

    public DialysisDecision() {
        // Fail-safe / deny-by-default: a patient is NOT considered eligible ("approved")
        // unless a rule explicitly grants it. This prevents an unhandled eGFR value from
        // silently defaulting to "eligible" and receiving a modality recommendation.
        this.approved = false;
        this.messages = new ArrayList<>();
        this.rejectionReasons = new ArrayList<>();
    }

    public void reject(String reason) {
        this.approved = false;
        this.rejectionReasons.add(reason);
    }

    /**
     * Record why a patient is not eligible, without asserting the rejection
     * itself. Separate from {@link #reject} so the eligibility stage can explain
     * an outcome the decision table already determined, rather than appearing to
     * overrule it.
     */
    public void addRejectionReason(String reason) {
        this.rejectionReasons.add(reason);
    }

    public void addMessage(String message) {
        this.messages.add(message);
    }

    public boolean isApproved() {
        return approved;
    }

    public void setApproved(boolean approved) {
        this.approved = approved;
    }

    public List<String> getMessages() {
        return messages;
    }

    public void setMessages(List<String> messages) {
        this.messages = messages;
    }

    public List<String> getRejectionReasons() {
        return rejectionReasons;
    }

    public void setRejectionReasons(List<String> rejectionReasons) {
        this.rejectionReasons = rejectionReasons;
    }

    public Modality getRecommendedModality() {
        return recommendedModality;
    }

    public void setRecommendedModality(Modality recommendedModality) {
        this.recommendedModality = recommendedModality;
    }

    public Modality getAlternativeModality() {
        return alternativeModality;
    }

    public void setAlternativeModality(Modality alternativeModality) {
        this.alternativeModality = alternativeModality;
    }

    public boolean isRequiresEducationSession() {
        return requiresEducationSession;
    }

    public void setRequiresEducationSession(boolean requiresEducationSession) {
        this.requiresEducationSession = requiresEducationSession;
    }

    public String getRationale() {
        return rationale;
    }

    public void setRationale(String rationale) {
        this.rationale = rationale;
    }

}
