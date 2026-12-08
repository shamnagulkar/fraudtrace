package edu.vpkbiet.fraudtrace.decision;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import org.hibernate.annotations.Immutable;

/** A decision made by a human investigator. History is kept: the latest row is the current decision. */
@Entity
@Immutable
@Table(name = "decisions")
public class Decision {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "case_id")
    private Long caseId;
    @Enumerated(EnumType.STRING)
    private Outcome outcome;
    private String rationale;
    @Column(name = "trace_run_id")
    private Long traceRunId;
    @Column(name = "decided_by")
    private Long decidedBy;
    @Column(name = "decided_at")
    private Instant decidedAt;

    protected Decision() { }

    public Decision(Long caseId, Outcome outcome, String rationale, Long traceRunId, Long decidedBy) {
        this.caseId = caseId;
        this.outcome = outcome;
        this.rationale = rationale;
        this.traceRunId = traceRunId;
        this.decidedBy = decidedBy;
        this.decidedAt = Instant.now();
    }

    public Long getId() { return id; }
    public Long getCaseId() { return caseId; }
    public Outcome getOutcome() { return outcome; }
    public String getRationale() { return rationale; }
    public Long getTraceRunId() { return traceRunId; }
    public Long getDecidedBy() { return decidedBy; }
    public Instant getDecidedAt() { return decidedAt; }
}
