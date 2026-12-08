package edu.vpkbiet.fraudtrace.report;

import com.fasterxml.jackson.databind.JsonNode;
import java.time.Instant;
import java.util.List;
import java.util.Map;

/**
 * Everything one report shows, collected before drawing (so the PDF code has no database or HTTP
 * calls). Nullable parts are printed as NOT AVAILABLE with the reason.
 */
public record ReportData(
        String caseRef, String caseStatus, String caseOrigin, String complaintSummary, String caseCreatedBy,
        Instant caseCreatedAt,
        Instant generatedAt, String generatedBy,
        long traceRunId, String method, Instant traceCreatedAt, String traceCreatedBy,
        String dataVersion, String engineVersion, String modelVersion, String traceResultSha256,
        JsonNode result,
        JsonNode sourceRecord, String sourceRecordProblem,
        Map<Long, JsonNode> risk, String riskModelVersion, String riskProblem,
        List<SensitivityRun> sensitivity,
        List<NoteRow> notes,
        List<DecisionRow> decisions,
        List<MessageRow> messages) {

    /** One of the 3 runs with the same parameters (Proportional, FIFO, Suspected-first). */
    public record SensitivityRun(long traceRunId, String method, JsonNode result) { }

    public record NoteRow(String author, String body, Instant createdAt) { }

    /** Newest first: the first one is the current decision. */
    public record DecisionRow(String outcome, String rationale, Long traceRunId, String decidedBy, Instant decidedAt) { }

    /** Victim-supplied message evidence (optional O1; not built yet, so always empty for now). */
    public record MessageRow(String text, Double score, String checkerVersion, Instant addedAt) { }

    public boolean reviewed() {
        return !decisions.isEmpty();
    }
}
