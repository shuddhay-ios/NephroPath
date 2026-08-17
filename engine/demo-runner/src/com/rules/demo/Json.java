package com.rules.demo;

import com.rules.xom.dialysismodalityrecommendationprocess.DialysisDecision;
import com.rules.xom.dialysismodalityrecommendationprocess.Modality;
import com.rules.xom.dialysismodalityrecommendationprocess.PatientAssessment;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * A minimal JSON reader/writer scoped EXACTLY to this demo's two fixed shapes:
 * the incoming {@code {"patientAssessment": {...}}} request and the outgoing
 * DialysisDecision response.
 *
 * <p>This is not a general-purpose JSON library — no external dependency was
 * pulled in only so this demo server could avoid needing Maven. If you need
 * real JSON handling elsewhere, use a real library instead of extending this.
 */
final class Json {

    private Json() {
    }

    static PatientAssessment parsePatientAssessment(String body) {
        Object root = new Parser(body).parseValue();
        if (!(root instanceof Map)) {
            throw new IllegalArgumentException("Request body must be a JSON object");
        }
        @SuppressWarnings("unchecked")
        Map<String, Object> map = (Map<String, Object>) root;
        Object pa = map.get("patientAssessment");
        if (!(pa instanceof Map)) {
            throw new IllegalArgumentException("Request must be {\"patientAssessment\": {...}}");
        }
        @SuppressWarnings("unchecked")
        Map<String, Object> f = (Map<String, Object>) pa;

        PatientAssessment req = new PatientAssessment();
        Object egfr = f.get("egfr");
        req.setEgfr(egfr instanceof Number ? ((Number) egfr).doubleValue() : Double.NaN);
        req.setSymptoms(bool(f, "symptoms"));
        req.setAbdominalContraindication(bool(f, "abdominalContraindication"));
        req.setHomeSuitableForPD(bool(f, "homeSuitableForPD"));
        req.setHomeSuitableForHHD(bool(f, "homeSuitableForHHD"));
        req.setCaregiver(bool(f, "caregiver"));
        req.setDexterity(bool(f, "dexterity"));
        Object pref = f.get("preferredModality");
        if (pref instanceof String && !((String) pref).isBlank()) {
            req.setPreferredModality(Modality.valueOf(((String) pref).toUpperCase()));
        }
        return req;
    }

    private static boolean bool(Map<String, Object> f, String key) {
        Object v = f.get(key);
        return v instanceof Boolean && (Boolean) v;
    }

    static String writeDecision(DialysisDecision d) {
        StringBuilder sb = new StringBuilder();
        sb.append('{');
        sb.append("\"approved\":").append(d.isApproved()).append(',');
        sb.append("\"recommendedModality\":")
                .append(d.getRecommendedModality() == null ? "null" : quote(d.getRecommendedModality().name()))
                .append(',');
        sb.append("\"alternativeModality\":")
                .append(d.getAlternativeModality() == null ? "null" : quote(d.getAlternativeModality().name()))
                .append(',');
        sb.append("\"requiresEducationSession\":").append(d.isRequiresEducationSession()).append(',');
        sb.append("\"rationale\":").append(d.getRationale() == null ? "null" : quote(d.getRationale())).append(',');
        sb.append("\"messages\":").append(array(d.getMessages())).append(',');
        sb.append("\"rejectionReasons\":").append(array(d.getRejectionReasons()));
        sb.append('}');
        return sb.toString();
    }

    private static String array(Iterable<String> items) {
        StringBuilder sb = new StringBuilder("[");
        boolean first = true;
        for (String s : items) {
            if (!first) {
                sb.append(',');
            }
            sb.append(quote(s));
            first = false;
        }
        return sb.append(']').toString();
    }

    private static String quote(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    /** Tiny recursive-descent JSON parser: object, string, number, boolean, null. No arrays — not needed for input. */
    private static final class Parser {
        private final String s;
        private int i = 0;

        Parser(String s) {
            this.s = s;
        }

        Object parseValue() {
            skipWs();
            char c = s.charAt(i);
            if (c == '{') {
                return parseObject();
            }
            if (c == '"') {
                return parseString();
            }
            if (c == 't' || c == 'f') {
                return parseBool();
            }
            if (c == 'n') {
                i += 4;
                return null;
            }
            return parseNumber();
        }

        Map<String, Object> parseObject() {
            Map<String, Object> map = new LinkedHashMap<>();
            i++; // consume {
            skipWs();
            if (s.charAt(i) == '}') {
                i++;
                return map;
            }
            while (true) {
                skipWs();
                String key = parseString();
                skipWs();
                i++; // consume :
                Object val = parseValue();
                map.put(key, val);
                skipWs();
                if (s.charAt(i) == ',') {
                    i++;
                    continue;
                }
                i++; // consume }
                break;
            }
            return map;
        }

        String parseString() {
            i++; // opening quote
            StringBuilder sb = new StringBuilder();
            while (s.charAt(i) != '"') {
                char c = s.charAt(i);
                if (c == '\\') {
                    i++;
                    char esc = s.charAt(i);
                    sb.append(esc == 'n' ? '\n' : esc == 't' ? '\t' : esc);
                } else {
                    sb.append(c);
                }
                i++;
            }
            i++; // closing quote
            return sb.toString();
        }

        Boolean parseBool() {
            if (s.startsWith("true", i)) {
                i += 4;
                return Boolean.TRUE;
            }
            i += 5;
            return Boolean.FALSE;
        }

        Double parseNumber() {
            int start = i;
            while (i < s.length() && "-+.0123456789eE".indexOf(s.charAt(i)) >= 0) {
                i++;
            }
            return Double.parseDouble(s.substring(start, i));
        }

        void skipWs() {
            while (i < s.length() && Character.isWhitespace(s.charAt(i))) {
                i++;
            }
        }
    }
}
