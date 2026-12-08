package edu.vpkbiet.fraudtrace.trace;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsResponse;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseFile;
import edu.vpkbiet.fraudtrace.casefile.CaseService;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Runs traces through the analytics service and stores them as evidence (trace_runs).
 * The backend never computes or changes amounts: it validates and stores what the engine returned.
 */
@Service
public class TraceService {

    /** Bean-validated body from the case workspace; null fields use the engine's defaults. */
    public record TraceRequest(Method method, Double windowHours, Integer hopLimit, Double minFollowUsd,
                               Integer maxAccounts, String openingBalanceMode) { }

    private final CaseService cases;
    private final TraceRunRepository runs;
    private final AnalyticsClient analytics;
    private final AuditService audit;
    private final ObjectMapper json;
    private final FraudtraceProperties props;
    /** Risk explanations per (trace run, model version); they never change for a fixed model. */
    private final Map<String, JsonNode> riskCache = new ConcurrentHashMap<>();

    public TraceService(CaseService cases, TraceRunRepository runs, AnalyticsClient analytics, AuditService audit,
                        ObjectMapper json, FraudtraceProperties props) {
        this.cases = cases;
        this.runs = runs;
        this.analytics = analytics;
        this.audit = audit;
        this.json = json;
        this.props = props;
    }

    @Transactional
    public TraceRun trace(long caseId, TraceRequest request, CurrentUser me) {
        CaseFile c = cases.require(caseId);
        Map<String, Object> params = params(c, request, true);
        TraceRun run;
        try {
            AnalyticsResponse result = analytics.trace(params);
            String modelVersion = analytics.health().json().path("model_version").asText(null);
            run = runs.save(toRun(c, result.json(), result.raw(), modelVersion, me));
        } catch (ApiException e) {
            // Failed attempts are audited too (02 §7): nothing was stored.
            audit.record(me, AuditAction.TRACE_RUN, "CASE", caseId, Map.of("error", e.getMessage()), false);
            throw e;
        }
        audit.record(me, AuditAction.TRACE_RUN, "TRACE_RUN", run.getId(), Map.of("caseId", caseId,
                "method", run.getMethod().name(), "accounts", run.getAccountsCount(), "edges", run.getEdgesCount()), true);
        return run;
    }

    /** All 3 methods with the same parameters (04 §2.7): stores 3 runs, returns them and the ranges. */
    @Transactional
    public Map<String, Object> sensitivity(long caseId, TraceRequest request, CurrentUser me) {
        CaseFile c = cases.require(caseId);
        Map<String, Object> params = params(c, request, false);
        List<TraceRun> stored = new ArrayList<>();
        JsonNode ranges;
        try {
            JsonNode result = analytics.sensitivity(params).json();
            String modelVersion = analytics.health().json().path("model_version").asText(null);
            for (String key : List.of("proportional", "fifo", "suspected_first")) {
                JsonNode one = result.get(key);
                stored.add(runs.save(toRun(c, one, json.writeValueAsString(one), modelVersion, me)));
            }
            ranges = result.get("ranges");
        } catch (ApiException e) {
            audit.record(me, AuditAction.TRACE_SENSITIVITY, "CASE", caseId, Map.of("error", e.getMessage()), false);
            throw e;
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
        audit.record(me, AuditAction.TRACE_SENSITIVITY, "CASE", caseId,
                Map.of("traceRunIds", stored.stream().map(TraceRun::getId).toList()), true);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runs", stored.stream().map(this::dto).toList());
        out.put("ranges", ranges);
        return out;
    }

    public TraceRun require(long traceId) {
        return runs.findById(traceId).orElseThrow(() -> ApiException.notFound("Trace run " + traceId));
    }

    /** The stored run with its full result, for the case workspace. */
    public Map<String, Object> dto(TraceRun t) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("id", t.getId());
        out.put("caseId", t.getCaseId());
        out.put("method", t.getMethod());
        out.put("totalAttributedHeldUsd", t.getTotalAttributedHeldUsd());
        out.put("accounts", t.getAccountsCount());
        out.put("edges", t.getEdgesCount());
        out.put("truncated", t.isTruncated());
        out.put("dataVersion", t.getDataVersion());
        out.put("engineVersion", t.getEngineVersion());
        out.put("modelVersion", t.getModelVersion());
        out.put("createdBy", t.getCreatedBy());
        out.put("createdAt", t.getCreatedAt());
        try {
            out.put("params", json.readTree(t.getParamsJson()));
            out.put("result", json.readTree(t.getResultJson()));
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("stored trace run " + t.getId() + " is not valid JSON", e);
        }
        return out;
    }

    /**
     * Risk explanations for every transaction in a stored run (edges and exits). Supporting
     * evidence only: they are shown beside the edges and never change the stored amounts (rule 7).
     */
    public JsonNode risk(long traceId) {
        TraceRun run = require(traceId);
        String model = analytics.health().json().path("model_version").asText(null);
        if (model == null) {
            throw new ApiException(org.springframework.http.HttpStatus.SERVICE_UNAVAILABLE,
                    "No risk model is deployed yet (run 'make train'). Risk scores are NOT AVAILABLE.");
        }
        // key = run id + its creation time + model: a re-created database can reuse an id, never all three
        return riskCache.computeIfAbsent(traceId + "|" + run.getCreatedAt() + "|" + model, k -> explain(run, model));
    }

    private JsonNode explain(TraceRun run, String model) {
        Set<Long> txIds = new LinkedHashSet<>();
        try {
            JsonNode result = json.readTree(run.getResultJson());
            result.get("edges").forEach(e -> txIds.add(e.get("tx_id").asLong()));
            result.get("exit_edges").forEach(e -> txIds.add(e.get("tx_id").asLong()));
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
        List<Long> ids = new ArrayList<>(txIds);
        ArrayNode items = json.createArrayNode();
        String note = null;
        int batch = props.riskExplainBatch();
        for (int i = 0; i < ids.size(); i += batch) {         // analytics takes at most 500 per call
            JsonNode part = analytics.riskExplain(ids.subList(i, Math.min(ids.size(), i + batch))).json();
            if (!model.equals(part.get("model_version").asText())) {
                throw new ApiException(org.springframework.http.HttpStatus.CONFLICT,
                        "The risk model changed while explaining; please retry");
            }
            items.addAll((ArrayNode) part.get("items"));
            note = part.path("note").asText(null);
        }
        ObjectNode out = json.createObjectNode();
        out.put("traceRunId", run.getId());
        out.put("modelVersion", model);
        out.put("note", note);
        out.set("items", items);
        return out;
    }

    // ------------------------------------------------------------------ helpers
    /** Checks the bounds (02 §7) and builds the analytics request with its own field names. */
    private Map<String, Object> params(CaseFile c, TraceRequest r, boolean withMethod) {
        FraudtraceProperties.TraceBounds b = props.traceBounds();
        Map<String, Object> p = new LinkedHashMap<>();
        p.put("source_tx_id", c.getSourceTxId());
        if (withMethod) {
            p.put("method", (r.method() == null ? Method.PROPORTIONAL : r.method()).name());
        }
        if (r.windowHours() != null) {
            bound(r.windowHours() >= b.windowHoursMin() && r.windowHours() <= b.windowHoursMax(),
                    "windowHours must be between " + b.windowHoursMin() + " and " + b.windowHoursMax());
            p.put("window_hours", r.windowHours());
        }
        if (r.hopLimit() != null) {
            bound(r.hopLimit() >= b.hopLimitMin() && r.hopLimit() <= b.hopLimitMax(),
                    "hopLimit must be between " + b.hopLimitMin() + " and " + b.hopLimitMax());
            p.put("hop_limit", r.hopLimit());
        }
        if (r.minFollowUsd() != null) {
            bound(r.minFollowUsd() >= 0, "minFollowUsd must be >= 0 (or null for the automatic value)");
            p.put("min_follow_usd", r.minFollowUsd());
        }
        if (r.maxAccounts() != null) {
            bound(r.maxAccounts() >= b.maxAccountsMin() && r.maxAccounts() <= b.maxAccountsMax(),
                    "maxAccounts must be between " + b.maxAccountsMin() + " and " + b.maxAccountsMax());
            p.put("max_accounts", r.maxAccounts());
        }
        if (r.openingBalanceMode() != null) {
            bound(r.openingBalanceMode().equals("ESTIMATED") || r.openingBalanceMode().equals("ZERO"),
                    "openingBalanceMode must be ESTIMATED or ZERO");
            p.put("opening_balance_mode", r.openingBalanceMode());
        }
        return p;
    }

    private static void bound(boolean ok, String message) {
        if (!ok) {
            throw ApiException.badRequest(message);
        }
    }

    private TraceRun toRun(CaseFile c, JsonNode result, String raw, String modelVersion, CurrentUser me) {
        JsonNode summary = result.get("summary");
        String paramsJson;
        try {
            paramsJson = json.writeValueAsString(result.get("params"));
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
        BigDecimal held = BigDecimal.valueOf(summary.get("held_in_traced_accounts_usd").asDouble())
                .setScale(2, RoundingMode.HALF_UP);
        return new TraceRun(c.getId(), Method.valueOf(result.get("params").get("method").asText()),
                paramsJson, raw, held,
                summary.get("accounts").asInt(), summary.get("edges").asInt(), summary.get("truncated").asBoolean(),
                result.get("data_version").asText(), result.get("engine_version").asText(), modelVersion, me.id());
    }
}
