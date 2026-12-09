package edu.vpkbiet.fraudtrace.casefile;

import com.fasterxml.jackson.databind.JsonNode;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.CaseDetail;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.CaseSummary;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.DecisionDto;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.LastTrace;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.NoteDto;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.TraceRunSummary;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.message.MessageService;
import edu.vpkbiet.fraudtrace.decision.Decision;
import edu.vpkbiet.fraudtrace.decision.DecisionRepository;
import edu.vpkbiet.fraudtrace.note.NoteRepository;
import edu.vpkbiet.fraudtrace.trace.TraceRun;
import edu.vpkbiet.fraudtrace.trace.TraceRunRepository;
import edu.vpkbiet.fraudtrace.user.UserDirectory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CaseService {

    private final CaseRepository cases;
    private final TraceRunRepository traceRuns;
    private final NoteRepository notes;
    private final DecisionRepository decisions;
    private final UserDirectory directory;
    private final AnalyticsClient analytics;
    private final AuditService audit;
    private final MessageService messages;

    public CaseService(CaseRepository cases, TraceRunRepository traceRuns, NoteRepository notes,
                       DecisionRepository decisions, UserDirectory directory, AnalyticsClient analytics,
                       AuditService audit, MessageService messages) {
        this.messages = messages;
        this.cases = cases;
        this.traceRuns = traceRuns;
        this.notes = notes;
        this.decisions = decisions;
        this.directory = directory;
        this.analytics = analytics;
        this.audit = audit;
    }

    public CaseFile require(long id) {
        return cases.findById(id).orElseThrow(() -> ApiException.notFound("Case " + id));
    }

    /**
     * Creates a case for a reported transaction. The transaction must exist in the dataset and
     * must not be a self-transfer (it moves no money between accounts, so it cannot be traced).
     * Amount and risk score are copied from the analytics record (the score may be null).
     */
    @Transactional
    public CaseFile create(long sourceTxId, String complaintSummary, CaseOrigin origin, CurrentUser me) {
        JsonNode tx = analytics.transaction(sourceTxId).json();
        if (tx.get("is_self_transfer").asBoolean()) {
            throw new ApiException(HttpStatus.UNPROCESSABLE_ENTITY, "Transaction " + sourceTxId
                    + " is a self-transfer: it moves no money between accounts, so it cannot be traced");
        }
        BigDecimal amount = BigDecimal.valueOf(tx.get("amount_usd").asDouble()).setScale(2, RoundingMode.HALF_UP);
        Double score = "SCORED".equals(tx.get("risk_score_status").asText()) ? tx.get("risk_score").asDouble() : null;
        // case_ref is built from the id, which exists only after the insert: insert with a
        // unique temporary ref, then set the real one in the same transaction.
        String tempRef = "TMP-" + UUID.randomUUID().toString().replace("-", "").substring(0, 16);
        CaseFile c = cases.saveAndFlush(new CaseFile(tempRef, sourceTxId, amount, score, complaintSummary, origin, me.id()));
        c.setCaseRef(String.format("FT-%d-%04d", c.getCreatedAt().atZone(ZoneOffset.UTC).getYear(), c.getId()));
        audit.record(me, AuditAction.CASE_CREATE, "CASE", c.getId(),
                Map.of("caseRef", c.getCaseRef(), "sourceTxId", sourceTxId, "origin", origin.name()), true);
        return c;
    }

    @Transactional(readOnly = true)
    public CaseSummary summary(CaseFile c, Map<Long, String> names) {
        LastTrace last = traceRuns.findFirstByCaseIdOrderByIdDesc(c.getId())
                .map(t -> new LastTrace(t.getId(), t.getMethod(), t.getAccountsCount(), t.getCreatedAt())).orElse(null);
        Decision d = decisions.findFirstByCaseIdOrderByIdDesc(c.getId()).orElse(null);
        return new CaseSummary(c.getId(), c.getCaseRef(), c.getStatus(), c.getOrigin(), c.getCreatedAt(),
                c.getSourceTxId(), c.getSourceAmountUsd(), c.getSourceRiskScore(), names.get(c.getAssignedTo()),
                last, d == null ? null : d.getOutcome());
    }

    /** The case workspace data. Viewing is an audited action (CASE_VIEW). */
    @Transactional(readOnly = true)
    public CaseDetail view(long id, CurrentUser me) {
        CaseFile c = require(id);
        Map<Long, String> names = directory.usernames();
        List<DecisionDto> history = decisions.findByCaseIdOrderByIdDesc(id).stream()
                .map(d -> decisionDto(d, names)).toList();
        List<TraceRunSummary> runs = traceRuns.findByCaseIdOrderByIdDesc(id).stream()
                .map(t -> traceSummary(t, names)).toList();
        List<NoteDto> noteList = notes.findByCaseIdOrderByIdAsc(id).stream()
                .map(n -> new NoteDto(n.getId(), names.get(n.getAuthorId()), n.getBody(), n.getCreatedAt())).toList();
        audit.record(me, AuditAction.CASE_VIEW, "CASE", id, Map.of("caseRef", c.getCaseRef()), true);
        return new CaseDetail(c.getId(), c.getCaseRef(), c.getStatus(), c.getOrigin(), c.getSourceTxId(),
                c.getSourceAmountUsd(), c.getSourceRiskScore(), c.getComplaintSummary(),
                names.get(c.getCreatedBy()), names.get(c.getAssignedTo()), c.getCreatedAt(), c.getUpdatedAt(),
                history.isEmpty() ? null : history.get(0), history, runs, noteList,
                messages.list(id, names));           // victim-supplied messages (optional O1)
    }

    public static DecisionDto decisionDto(Decision d, Map<Long, String> names) {
        return new DecisionDto(d.getId(), d.getOutcome(), d.getRationale(), d.getTraceRunId(),
                names.get(d.getDecidedBy()), d.getDecidedAt());
    }

    public static TraceRunSummary traceSummary(TraceRun t, Map<Long, String> names) {
        return new TraceRunSummary(t.getId(), t.getMethod(), t.getTotalAttributedHeldUsd(), t.getAccountsCount(),
                t.getEdgesCount(), t.isTruncated(), t.getDataVersion(), t.getEngineVersion(), t.getModelVersion(),
                names.get(t.getCreatedBy()), t.getCreatedAt());
    }
}
