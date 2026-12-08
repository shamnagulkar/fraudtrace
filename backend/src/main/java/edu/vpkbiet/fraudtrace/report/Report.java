package edu.vpkbiet.fraudtrace.report;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import org.hibernate.annotations.Immutable;

/**
 * A generated report (FR12). Never changed after it is written: the PDF file is identified by
 * its SHA-256, which is checked again on every download.
 */
@Entity
@Immutable
@Table(name = "reports")
public class Report {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "case_id")
    private Long caseId;
    @Column(name = "trace_run_id")
    private Long traceRunId;
    @Column(name = "file_path")
    private String filePath;
    @Column(columnDefinition = "CHAR(64)")
    private String sha256;
    private boolean reviewed;
    @Column(name = "generated_by")
    private Long generatedBy;
    @Column(name = "created_at")
    private Instant createdAt;

    protected Report() { }

    public Report(Long caseId, Long traceRunId, String filePath, String sha256, boolean reviewed, Long generatedBy,
                  Instant createdAt) {
        this.caseId = caseId;
        this.traceRunId = traceRunId;
        this.filePath = filePath;
        this.sha256 = sha256;
        this.reviewed = reviewed;
        this.generatedBy = generatedBy;
        this.createdAt = createdAt;
    }

    public Long getId() { return id; }
    public Long getCaseId() { return caseId; }
    public Long getTraceRunId() { return traceRunId; }
    public String getFilePath() { return filePath; }
    public String getSha256() { return sha256; }
    public boolean isReviewed() { return reviewed; }
    public Long getGeneratedBy() { return generatedBy; }
    public Instant getCreatedAt() { return createdAt; }
}
