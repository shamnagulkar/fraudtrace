package edu.vpkbiet.fraudtrace.trace;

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
import org.hibernate.annotations.Immutable;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * One stored trace: the full TraceResult exactly as the analytics service returned it, the
 * resolved parameters and the data/engine/model versions. Immutable: a run is evidence and is
 * never changed; a new trace makes a new row.
 */
@Entity
@Immutable
@Table(name = "trace_runs")
public class TraceRun {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "case_id")
    private Long caseId;
    @Enumerated(EnumType.STRING)
    private Method method;
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "params_json")
    private String paramsJson;
    @Column(name = "result_json", columnDefinition = "LONGTEXT")
    private String resultJson;
    @Column(name = "total_attributed_held_usd", precision = 18, scale = 2)
    private BigDecimal totalAttributedHeldUsd;
    @Column(name = "accounts_count")
    private Integer accountsCount;
    @Column(name = "edges_count")
    private Integer edgesCount;
    private boolean truncated;
    @Column(name = "data_version")
    private String dataVersion;
    @Column(name = "engine_version")
    private String engineVersion;
    @Column(name = "model_version")
    private String modelVersion;
    @Column(name = "created_by")
    private Long createdBy;
    @Column(name = "created_at")
    private Instant createdAt;

    protected TraceRun() { }

    public TraceRun(Long caseId, Method method, String paramsJson, String resultJson, BigDecimal totalHeld,
                    Integer accounts, Integer edges, boolean truncated, String dataVersion, String engineVersion,
                    String modelVersion, Long createdBy) {
        this.caseId = caseId;
        this.method = method;
        this.paramsJson = paramsJson;
        this.resultJson = resultJson;
        this.totalAttributedHeldUsd = totalHeld;
        this.accountsCount = accounts;
        this.edgesCount = edges;
        this.truncated = truncated;
        this.dataVersion = dataVersion;
        this.engineVersion = engineVersion;
        this.modelVersion = modelVersion;
        this.createdBy = createdBy;
        this.createdAt = Instant.now();
    }

    public Long getId() { return id; }
    public Long getCaseId() { return caseId; }
    public Method getMethod() { return method; }
    public String getParamsJson() { return paramsJson; }
    public String getResultJson() { return resultJson; }
    public BigDecimal getTotalAttributedHeldUsd() { return totalAttributedHeldUsd; }
    public Integer getAccountsCount() { return accountsCount; }
    public Integer getEdgesCount() { return edgesCount; }
    public boolean isTruncated() { return truncated; }
    public String getDataVersion() { return dataVersion; }
    public String getEngineVersion() { return engineVersion; }
    public String getModelVersion() { return modelVersion; }
    public Long getCreatedBy() { return createdBy; }
    public Instant getCreatedAt() { return createdAt; }
}
