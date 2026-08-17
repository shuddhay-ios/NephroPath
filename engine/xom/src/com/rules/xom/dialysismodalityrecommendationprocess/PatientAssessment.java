package com.rules.xom.dialysismodalityrecommendationprocess;

public class PatientAssessment {
    private double egfr;
    private boolean symptoms;
    private boolean abdominalContraindication;
    private boolean homeSuitableForPD;
    private boolean homeSuitableForHHD;
    private boolean caregiver;
    private boolean dexterity;
    private Modality preferredModality;

    public PatientAssessment() {
    }

    public double getEgfr() {
        return egfr;
    }

    public void setEgfr(double egfr) {
        this.egfr = egfr;
    }

    public boolean isSymptoms() {
        return symptoms;
    }

    public void setSymptoms(boolean symptoms) {
        this.symptoms = symptoms;
    }

    public boolean isAbdominalContraindication() {
        return abdominalContraindication;
    }

    public void setAbdominalContraindication(boolean abdominalContraindication) {
        this.abdominalContraindication = abdominalContraindication;
    }

    public boolean isHomeSuitableForPD() {
        return homeSuitableForPD;
    }

    public void setHomeSuitableForPD(boolean homeSuitableForPD) {
        this.homeSuitableForPD = homeSuitableForPD;
    }

    public boolean isHomeSuitableForHHD() {
        return homeSuitableForHHD;
    }

    public void setHomeSuitableForHHD(boolean homeSuitableForHHD) {
        this.homeSuitableForHHD = homeSuitableForHHD;
    }

    public boolean isCaregiver() {
        return caregiver;
    }

    public void setCaregiver(boolean caregiver) {
        this.caregiver = caregiver;
    }

    public boolean isDexterity() {
        return dexterity;
    }

    public void setDexterity(boolean dexterity) {
        this.dexterity = dexterity;
    }

    public Modality getPreferredModality() {
        return preferredModality;
    }

    public void setPreferredModality(Modality preferredModality) {
        this.preferredModality = preferredModality;
    }

}
