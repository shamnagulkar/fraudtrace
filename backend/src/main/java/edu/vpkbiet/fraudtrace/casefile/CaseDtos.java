package edu.vpkbiet.fraudtrace.casefile;

import com.fasterxml.jackson.databind.JsonNode;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import edu.vpkbiet.fraudtrace.decision.Outcome;
import edu.vpkbiet.fraudtrace.trace.Method;

/** API shapes for cases. None of them has a ground-truth field (FR14). */
public final class CaseDtos {

    private CaseDtos() { }

    public record LastTrace(Long traceRunId, Method method, Integer accounts, Instant createdAt) { }

    public record CaseSummary(Long id, String caseRef, CaseStatus status, CaseOrigin origin, Instant createdAt,
                              Long sourceTxId, BigDecimal sourceAmountUsd, Double sourceRiskScore,
                              String assignedTo, LastTrace lastTrace, Outcome decision) { }

    public record DecisionDto(Long id, Outcome outcome, String rationale, Long traceRunId, String decidedBy,
                              Instant decidedAt) { }

    public record NoteDto(Long id, String author, String body, Instant createdAt) { }

    public record TraceRunSummary(Long id, Method method, BigDecimal totalAttributedHeldUsd, Integer accounts,
                                  Integer edges, boolean truncated, String dataVersion, String engineVersion,
                                  String modelVersion, String createdBy, Instant createdAt) { }

    public record CaseDetail(Long id, String caseRef, CaseStatus status, CaseOrigin origin,
                             Long sourceTxId, BigDecimal sourceAmountUsd, Double sourceRiskScore,
                             String complaintSummary, String createdBy, String assignedTo,
                             Instant createdAt, Instant updatedAt,
                             DecisionDto latestDecision, List<DecisionDto> decisions,
                             List<TraceRunSummary> traceRuns, List<NoteDto> notes,
                             List<MessageDto> messageEvidence) { }

    /**
     * A victim-supplied message (optional O1). status ANALYZED: analysis = the checker's output
     * (cues, identifiers, score, score_title, label, top_terms, checker_version, note).
     * NOT_AVAILABLE: analysis is null and analysisProblem says why. Never linked to a transaction.
     */
    public record MessageDto(Long id, String source, String text, String addedBy, Instant createdAt,
                             String analysisStatus, JsonNode analysis, String analysisProblem) { }
}
