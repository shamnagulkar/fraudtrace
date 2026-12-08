package edu.vpkbiet.fraudtrace.casefile;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;

/** A case ("CaseFile", because "Case" is awkward in Java). No ground-truth field, by design. */
@Entity
@Table(name = "cases")
public class CaseFile {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "case_ref", nullable = false, unique = true)
    private String caseRef;
    @Column(name = "source_tx_id", nullable = false, updatable = false)
    private Long sourceTxId;
    @Column(name = "source_amount_usd", nullable = false, updatable = false, precision = 18, scale = 2)
    private BigDecimal sourceAmountUsd;
    @Column(name = "source_risk_score")
    private Double sourceRiskScore;
    @Column(name = "complaint_summary", updatable = false)
    private String complaintSummary;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false, updatable = false)
    private CaseOrigin origin;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private CaseStatus status = CaseStatus.OPEN;
    @Column(name = "created_by", nullable = false, updatable = false)
    private Long createdBy;
    @Column(name = "assigned_to")
    private Long assignedTo;
    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;
    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected CaseFile() { }

    public CaseFile(String tempRef, Long sourceTxId, BigDecimal sourceAmountUsd, Double sourceRiskScore,
                    String complaintSummary, CaseOrigin origin, Long createdBy) {
        this.caseRef = tempRef;
        this.sourceTxId = sourceTxId;
        this.sourceAmountUsd = sourceAmountUsd;
        this.sourceRiskScore = sourceRiskScore;
        this.complaintSummary = complaintSummary;
        this.origin = origin;
        this.createdBy = createdBy;
        this.createdAt = Instant.now();
        this.updatedAt = this.createdAt;
    }

    public Long getId() { return id; }
    public String getCaseRef() { return caseRef; }
    public Long getSourceTxId() { return sourceTxId; }
    public BigDecimal getSourceAmountUsd() { return sourceAmountUsd; }
    public Double getSourceRiskScore() { return sourceRiskScore; }
    public String getComplaintSummary() { return complaintSummary; }
    public CaseOrigin getOrigin() { return origin; }
    public CaseStatus getStatus() { return status; }
    public Long getCreatedBy() { return createdBy; }
    public Long getAssignedTo() { return assignedTo; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getUpdatedAt() { return updatedAt; }

    public void setCaseRef(String caseRef) { this.caseRef = caseRef; }
    public void setStatus(CaseStatus status) { this.status = status; touch(); }
    public void setAssignedTo(Long assignedTo) { this.assignedTo = assignedTo; touch(); }
    public void touch() { this.updatedAt = Instant.now(); }
}
