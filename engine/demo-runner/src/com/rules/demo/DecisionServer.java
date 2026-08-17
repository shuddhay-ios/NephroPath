package com.rules.demo;

import com.rules.xom.dialysismodalityrecommendationprocess.DialysisDecision;
import com.rules.xom.dialysismodalityrecommendationprocess.PatientAssessment;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;

/**
 * DEMO ONLY — a local stand-in for the deployed ODM REST decision service.
 *
 * <p>Exposes {@code POST /decide}, accepting the request shape DocBot
 * ({@code ai-agent-prototype/dialysis_intake_agent.py}) sends: a flat
 * {@code {"patientAssessment": {...}}} envelope. Runs it through
 * {@link DialysisDecisionEngineDemo} — the plain-Java mirror of the ODM
 * ruleset, see that class's own header for why it exists — and returns the
 * resulting {@link DialysisDecision} as JSON.
 *
 * <p>No external dependencies: just {@code com.sun.net.httpserver} (built into
 * the JDK) and {@link Json}, a tiny parser/writer scoped to this exact schema.
 *
 * <p><b>IMPORTANT:</b> this is not the ODM ruleset. In production, point
 * {@code ODM_DECISION_URL} at the deployed ODM REST decision service instead,
 * so clinicians can read and govern the actual rules.
 */
public class DecisionServer {

    public static void main(String[] args) throws IOException {
        int port = args.length > 0 ? Integer.parseInt(args[0]) : 8081;
        DialysisDecisionEngineDemo engine = new DialysisDecisionEngineDemo();

        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", port), 0);
        server.createContext("/decide", exchange -> handle(exchange, engine));
        // Report the thresholds actually in force. Without this a caller cannot
        // tell a default engine from one started with an overridden threshold,
        // and silently deciding against the wrong cut-off is the worst kind of
        // wrong: everything looks fine.
        server.createContext("/config", DecisionServer::reportConfig);
        server.setExecutor(null);
        server.start();

        System.out.println("Decision engine demo server listening on http://127.0.0.1:" + port + "/decide");
        System.out.println("(Stand-in for the deployed ODM REST decision service — see class header.)");
    }

    private static void reportConfig(HttpExchange exchange) throws IOException {
        String json = String.format(
                "{\"kidneyFailureThreshold\":%s,\"borderlineCeiling\":%s,\"isDefault\":%s}",
                DialysisDecisionEngineDemo.KIDNEY_FAILURE_THRESHOLD,
                DialysisDecisionEngineDemo.BORDERLINE_CEILING,
                DialysisDecisionEngineDemo.KIDNEY_FAILURE_THRESHOLD == 15.0
                        && DialysisDecisionEngineDemo.BORDERLINE_CEILING == 19.9);
        respond(exchange, 200, json);
    }

    private static void handle(HttpExchange exchange, DialysisDecisionEngineDemo engine) throws IOException {
        if (!"POST".equalsIgnoreCase(exchange.getRequestMethod())) {
            exchange.sendResponseHeaders(405, -1);
            exchange.close();
            return;
        }
        try {
            String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            PatientAssessment req = Json.parsePatientAssessment(body);
            DialysisDecision res = engine.decide(req);
            respond(exchange, 200, Json.writeDecision(res));
        } catch (Exception e) {
            String message = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
            respond(exchange, 400, "{\"error\":\"" + message.replace("\"", "'") + "\"}");
        }
    }

    private static void respond(HttpExchange exchange, int status, String json) throws IOException {
        byte[] out = json.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, out.length);
        try (OutputStream os = exchange.getResponseBody()) {
            os.write(out);
        }
    }
}
