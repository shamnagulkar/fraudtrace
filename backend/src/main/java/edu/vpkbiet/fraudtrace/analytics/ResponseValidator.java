package edu.vpkbiet.fraudtrace.analytics;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Checks every analytics response against the shared contract (02 §6) BEFORE the backend stores
 * or shows it (02 §7, D32): required fields, JSON types, enum values, and for a trace result the
 * money rules: conservation_check = PASS, the totals add up, and per edge
 * 0 <= attributed <= observed and attributed + unattributed + unresolved = observed.
 * A failed check throws AnalyticsContractException (HTTP 502).
 *
 * It also refuses any response that contains a ground-truth field (FR14, CLAUDE.md rule 5),
 * so even a buggy analytics service cannot leak labels through the backend.
 */
public final class ResponseValidator {

    /** Same relative tolerance as the engine's conservation check (config.CONSERVATION_REL_TOL, D27). */
    static final double REL_TOL = 1e-6;

    static final Set<String> METHODS = Set.of("PROPORTIONAL", "FIFO", "SUSPECTED_FIRST");
    static final Set<String> TRACE_EDGE_STATUSES = Set.of("SOURCE", "TRACED");
    static final Set<String> EXIT_STATUSES = Set.of("EXIT_RETURNED_TO_VICTIM", "EXIT_HOP_LIMIT",
            "EXIT_BELOW_THRESHOLD", "EXIT_SIZE_CAP");
    static final Set<String> CHECK_STATUSES = Set.of("YES", "NO", "ESTIMATED", "ASSUMED_ZERO", "NOT_AVAILABLE");
    static final Set<String> RISK_STATUSES = Set.of("SCORED", "NOT_SCORED_SELF_TRANSFER", "NOT_FOUND", "NOT_AVAILABLE");
    static final Set<String> MESSAGE_BANDS = Set.of("LIKELY_SCAM", "UNCLEAR", "LIKELY_GENUINE");
    static final Map<String, String> SENSITIVITY_KEYS = Map.of(
            "proportional", "PROPORTIONAL", "fifo", "FIFO", "suspected_first", "SUSPECTED_FIRST");

    private ResponseValidator() { }

    // ------------------------------------------------------------------ ground truth
    /** True for a field name that could carry a laundering label or attempt membership. */
    static boolean isGroundTruthKey(String key) {
        String k = key.toLowerCase(Locale.ROOT);
        return k.contains("laundering") || k.contains("attempt") || k.contains("typology")
                || k.equals("is_fraud") || k.equals("ground_truth");
    }

    static void noGroundTruth(JsonNode node, String path) {
        if (node.isObject()) {
            Iterator<Map.Entry<String, JsonNode>> fields = node.fields();
            while (fields.hasNext()) {
                Map.Entry<String, JsonNode> f = fields.next();
                if (isGroundTruthKey(f.getKey())) {
                    throw new AnalyticsContractException("ground-truth field '" + f.getKey() + "' at " + path);
                }
                noGroundTruth(f.getValue(), path + "." + f.getKey());
            }
        } else if (node.isArray()) {
            for (int i = 0; i < node.size(); i++) {
                noGroundTruth(node.get(i), path + "[" + i + "]");
            }
        }
    }

    // ------------------------------------------------------------------ responses
    public static void health(JsonNode n) {
        object(n, "health");
        text(n, "status", "health");
        text(n, "data_version", "health");
        text(n, "engine_version", "health");
        optionalText(n, "model_version", "health");
    }

    public static void transaction(JsonNode n, String where) {
        object(n, where);
        integer(n, "tx_id", where);
        for (String f : new String[] {"ts", "from_bank", "from_account", "from_key", "to_bank", "to_account",
                "to_key", "payment_currency", "receiving_currency", "payment_format"}) {
            text(n, f, where);
        }
        nonNegative(n, "amount_paid", where);
        nonNegative(n, "amount_received", where);
        nonNegative(n, "amount_usd", where);
        bool(n, "is_self_transfer", where);
        String status = oneOf(n, "risk_score_status", RISK_STATUSES, where);
        JsonNode score = n.get("risk_score");
        if ("SCORED".equals(status)) {
            double s = number(n, "risk_score", where);
            check(s >= 0 && s <= 1, where + ".risk_score must be between 0 and 1");
        } else {
            // A missing score must be null, never 0 ("not scored" is not "safe")
            check(score == null || score.isNull(), where + ".risk_score must be null when status is " + status);
        }
    }

    public static void transactionPage(JsonNode n) {
        object(n, "page");
        integer(n, "total", "page");
        integer(n, "limit", "page");
        integer(n, "offset", "page");
        JsonNode items = array(n, "items", "page");
        for (int i = 0; i < items.size(); i++) {
            transaction(items.get(i), "page.items[" + i + "]");
        }
    }

    public static void accountSummary(JsonNode n) {
        object(n, "account");
        for (String f : new String[] {"account_key", "bank", "account"}) {
            text(n, f, "account");
        }
        for (String f : new String[] {"in_count", "out_count", "self_transfer_count"}) {
            integer(n, f, "account");
        }
        nonNegative(n, "in_usd", "account");
        nonNegative(n, "out_usd", "account");
    }

    /** A TraceResult for the given source and method (02 §6). */
    public static void traceResult(JsonNode n, long expectedSourceTxId, String expectedMethod, String where) {
        object(n, where);
        text(n, "engine_version", where);
        text(n, "data_version", where);
        JsonNode params = object(n.get("params"), where + ".params");
        check(expectedMethod.equals(params.path("method").asText()),
                where + ".params.method is not the requested " + expectedMethod);

        JsonNode source = object(n.get("source"), where + ".source");
        check(integer(source, "tx_id", where + ".source") == expectedSourceTxId,
                where + ".source.tx_id is not the case's source transaction " + expectedSourceTxId);
        text(source, "from_account", where + ".source");
        text(source, "to_account", where + ".source");
        text(source, "ts", where + ".source");
        double sourceAmount = nonNegative(source, "amount_usd", where + ".source");

        JsonNode nodes = array(n, "nodes", where);
        for (int i = 0; i < nodes.size(); i++) {
            String w = where + ".nodes[" + i + "]";
            JsonNode node = object(nodes.get(i), w);
            text(node, "account", w);
            check(integer(node, "hop", w) >= 0, w + ".hop must be >= 0");
            for (String f : new String[] {"opening_balance_usd", "received_attributed_usd", "sent_attributed_usd",
                    "held_attributed_usd"}) {
                nonNegative(node, f, w);
            }
            text(node, "first_activated_ts", w);
            strings(node, "flags", w);
        }

        JsonNode edges = array(n, "edges", where);
        for (int i = 0; i < edges.size(); i++) {
            String w = where + ".edges[" + i + "]";
            JsonNode e = object(edges.get(i), w);
            edgeBasics(e, w);
            oneOf(e, "status", TRACE_EDGE_STATUSES, w);
            double observed = nonNegative(e, "observed_usd", w);
            double attributed = number(e, "attributed_usd", w);
            double unattributed = number(e, "unattributed_usd", w);
            double unresolved = number(e, "unresolved_usd", w);
            double tol = REL_TOL * Math.max(1.0, observed);
            check(attributed >= -tol && attributed <= observed + tol, w + ": attributed must be between 0 and observed");
            check(unattributed >= -tol && unresolved >= -tol, w + ": unattributed and unresolved must be >= 0");
            check(Math.abs(attributed + unattributed + unresolved - observed) <= tol,
                    w + ": attributed + unattributed + unresolved must equal observed");
        }

        JsonNode exits = array(n, "exit_edges", where);
        for (int i = 0; i < exits.size(); i++) {
            String w = where + ".exit_edges[" + i + "]";
            JsonNode e = object(exits.get(i), w);
            edgeBasics(e, w);
            oneOf(e, "status", EXIT_STATUSES, w);
            double observed = nonNegative(e, "observed_usd", w);
            double attributed = nonNegative(e, "attributed_usd", w);
            check(attributed <= observed + REL_TOL * Math.max(1.0, observed), w + ": attributed must be <= observed");
        }

        String sw = where + ".summary";
        JsonNode summary = object(n.get("summary"), sw);
        check("PASS".equals(text(summary, "conservation_check", sw)), sw + ".conservation_check is not PASS");
        double total = nonNegative(summary, "held_in_traced_accounts_usd", sw)
                + nonNegative(summary, "returned_to_victim_usd", sw)
                + nonNegative(summary, "exited_hop_limit_usd", sw)
                + nonNegative(summary, "exited_below_threshold_usd", sw)
                + nonNegative(summary, "exited_size_cap_usd", sw);
        check(Math.abs(nonNegative(summary, "source_amount_usd", sw) - sourceAmount) <= REL_TOL * Math.max(1, sourceAmount),
                sw + ".source_amount_usd differs from source.amount_usd");
        check(Math.abs(total - sourceAmount) <= REL_TOL * Math.max(1, sourceAmount),
                sw + ": held + returned + exits does not equal the source amount (money not conserved)");
        check(integer(summary, "accounts", sw) == nodes.size(), sw + ".accounts differs from the number of nodes");
        check(integer(summary, "edges", sw) == edges.size(), sw + ".edges differs from the number of edges");
        integer(summary, "max_hop_reached", sw);
        bool(summary, "truncated", sw);
        integer(summary, "runtime_ms", sw);

        JsonNode patterns = array(n, "patterns", where);
        for (int i = 0; i < patterns.size(); i++) {
            String w = where + ".patterns[" + i + "]";
            JsonNode p = object(patterns.get(i), w);
            text(p, "type", w);
            strings(p, "accounts", w);
            JsonNode ids = array(p, "tx_ids", w);
            for (JsonNode id : ids) {
                check(id.isIntegralNumber(), w + ".tx_ids must be integers");
            }
            text(p, "explanation", w);
        }
        JsonNode flags = array(n, "flags", where);
        for (int i = 0; i < flags.size(); i++) {
            String w = where + ".flags[" + i + "]";
            JsonNode f = object(flags.get(i), w);
            text(f, "code", w);
            text(f, "message", w);
        }
        strings(n, "assumptions", where);
        JsonNode ec = object(n.get("evidence_completeness"), where + ".evidence_completeness");
        JsonNode checks = array(ec, "checks", where + ".evidence_completeness");
        for (int i = 0; i < checks.size(); i++) {
            String w = where + ".evidence_completeness.checks[" + i + "]";
            JsonNode c = object(checks.get(i), w);
            text(c, "name", w);
            oneOf(c, "status", CHECK_STATUSES, w);
        }
        text(ec, "score", where + ".evidence_completeness");
    }

    public static void sensitivity(JsonNode n, long sourceTxId) {
        object(n, "sensitivity");
        SENSITIVITY_KEYS.forEach((key, method) -> traceResult(n.get(key), sourceTxId, method, "sensitivity." + key));
        JsonNode ranges = object(n.get("ranges"), "sensitivity.ranges");
        methodRange(ranges.get("total_held"), "sensitivity.ranges.total_held");
        JsonNode accounts = array(ranges, "accounts", "sensitivity.ranges");
        for (int i = 0; i < accounts.size(); i++) {
            String w = "sensitivity.ranges.accounts[" + i + "]";
            JsonNode a = object(accounts.get(i), w);
            text(a, "account", w);
            strings(a, "traced_by", w);
            methodRange(a.get("held"), w + ".held");
        }
    }

    public static void riskExplain(JsonNode n) {
        object(n, "risk");
        text(n, "model_version", "risk");
        JsonNode items = array(n, "items", "risk");
        for (int i = 0; i < items.size(); i++) {
            String w = "risk.items[" + i + "]";
            JsonNode item = object(items.get(i), w);
            integer(item, "tx_id", w);
            String status = oneOf(item, "status", RISK_STATUSES, w);
            if ("SCORED".equals(status)) {
                double s = number(item, "score", w);
                check(s >= 0 && s <= 1, w + ".score must be between 0 and 1");
                JsonNode reasons = array(item, "top_reasons", w);
                for (int r = 0; r < reasons.size(); r++) {
                    JsonNode reason = object(reasons.get(r), w + ".top_reasons[" + r + "]");
                    text(reason, "feature", w);
                    text(reason, "text", w);
                }
            }
        }
    }

    /** Optional O1: /message/analyze. It must not mention a transaction (TC15). */
    public static void messageAnalysis(JsonNode n) {
        object(n, "message");
        double s = number(n, "score", "message");
        check(s >= 0 && s <= 1, "message.score must be between 0 and 1");
        text(n, "score_title", "message");
        oneOf(n, "score_band", MESSAGE_BANDS, "message");
        text(n, "checker_version", "message");
        for (String f : new String[] {"cues", "identifiers", "top_terms"}) {
            array(n, f, "message");
        }
        check(n.findValue("tx_id") == null && n.findValue("tx_ids") == null,
                "message analysis must not refer to a transaction");
    }

    // ------------------------------------------------------------------ helpers
    private static void methodRange(JsonNode n, String w) {
        object(n, w);
        double min = number(n, "min", w);
        double max = number(n, "max", w);
        check(min <= max + REL_TOL * Math.max(1, Math.abs(max)), w + ": min must be <= max");
        object(n.get("values"), w + ".values");
    }

    private static void edgeBasics(JsonNode e, String w) {
        integer(e, "tx_id", w);
        text(e, "from", w);
        text(e, "to", w);
        text(e, "ts", w);
        integer(e, "hop", w);
    }

    static void check(boolean ok, String problem) {
        if (!ok) {
            throw new AnalyticsContractException(problem);
        }
    }

    static JsonNode object(JsonNode n, String w) {
        check(n != null && n.isObject(), w + " must be a JSON object");
        return n;
    }

    static JsonNode array(JsonNode parent, String field, String w) {
        JsonNode n = parent.get(field);
        check(n != null && n.isArray(), w + "." + field + " must be an array");
        return n;
    }

    static String text(JsonNode parent, String field, String w) {
        JsonNode n = parent.get(field);
        check(n != null && n.isTextual() && !n.asText().isBlank(), w + "." + field + " must be a non-empty string");
        return n.asText();
    }

    static void optionalText(JsonNode parent, String field, String w) {
        JsonNode n = parent.get(field);
        check(n == null || n.isNull() || n.isTextual(), w + "." + field + " must be a string or null");
    }

    static long integer(JsonNode parent, String field, String w) {
        JsonNode n = parent.get(field);
        check(n != null && n.isIntegralNumber(), w + "." + field + " must be an integer");
        return n.asLong();
    }

    static double number(JsonNode parent, String field, String w) {
        JsonNode n = parent.get(field);
        check(n != null && n.isNumber() && Double.isFinite(n.asDouble()), w + "." + field + " must be a number");
        return n.asDouble();
    }

    static double nonNegative(JsonNode parent, String field, String w) {
        double v = number(parent, field, w);
        check(v >= -REL_TOL * Math.max(1.0, Math.abs(v)), w + "." + field + " must be >= 0");
        return v;
    }

    static boolean bool(JsonNode parent, String field, String w) {
        JsonNode n = parent.get(field);
        check(n != null && n.isBoolean(), w + "." + field + " must be true or false");
        return n.asBoolean();
    }

    static String oneOf(JsonNode parent, String field, Set<String> allowed, String w) {
        String v = text(parent, field, w);
        check(allowed.contains(v), w + "." + field + " has unknown value '" + v + "'");
        return v;
    }

    static void strings(JsonNode parent, String field, String w) {
        JsonNode n = array(parent, field, w);
        for (JsonNode s : n) {
            check(s.isTextual(), w + "." + field + " must contain only strings");
        }
    }
}
