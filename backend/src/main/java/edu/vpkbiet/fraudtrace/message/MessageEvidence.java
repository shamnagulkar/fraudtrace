package edu.vpkbiet.fraudtrace.message;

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
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * A message the victim received (SMS, WhatsApp, e-mail), pasted into the case by an investigator
 * (optional O1). Append-only. It belongs to a CASE: there is no transaction field, and nothing in
 * the system links a message to a transaction (TC15). The analysis fields are null when the
 * message checker was not available; the message itself is still evidence.
 */
@Entity
@Immutable
@Table(name = "message_evidence")
public class MessageEvidence {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "case_id")
    private Long caseId;
    @Enumerated(EnumType.STRING)
    private MessageSource source;
    @Column(name = "message_text")
    private String messageText;
    private Double score;
    @Column(name = "score_band")
    private String scoreBand;
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "cues_json")
    private String cuesJson;
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "analysis_json")
    private String analysisJson;
    @Column(name = "checker_version")
    private String checkerVersion;
    @Column(name = "added_by")
    private Long addedBy;
    @Column(name = "created_at")
    private Instant createdAt;

    protected MessageEvidence() { }

    public MessageEvidence(Long caseId, String messageText, Double score, String scoreBand, String cuesJson,
                           String analysisJson, String checkerVersion, Long addedBy) {
        this.caseId = caseId;
        this.source = MessageSource.VICTIM_SUPPLIED;
        this.messageText = messageText;
        this.score = score;
        this.scoreBand = scoreBand;
        this.cuesJson = cuesJson;
        this.analysisJson = analysisJson;
        this.checkerVersion = checkerVersion;
        this.addedBy = addedBy;
        this.createdAt = Instant.now();
    }

    public Long getId() { return id; }
    public Long getCaseId() { return caseId; }
    public MessageSource getSource() { return source; }
    public String getMessageText() { return messageText; }
    public Double getScore() { return score; }
    public String getScoreBand() { return scoreBand; }
    public String getAnalysisJson() { return analysisJson; }
    public String getCheckerVersion() { return checkerVersion; }
    public Long getAddedBy() { return addedBy; }
    public Instant getCreatedAt() { return createdAt; }
}
