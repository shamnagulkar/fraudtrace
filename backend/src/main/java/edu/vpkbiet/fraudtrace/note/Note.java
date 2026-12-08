package edu.vpkbiet.fraudtrace.note;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import org.hibernate.annotations.Immutable;

/** An investigator note. Append-only: @Immutable, and there is no update or delete endpoint. */
@Entity
@Immutable
@Table(name = "notes")
public class Note {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "case_id")
    private Long caseId;
    @Column(name = "author_id")
    private Long authorId;
    private String body;
    @Column(name = "created_at")
    private Instant createdAt;

    protected Note() { }

    public Note(Long caseId, Long authorId, String body) {
        this.caseId = caseId;
        this.authorId = authorId;
        this.body = body;
        this.createdAt = Instant.now();
    }

    public Long getId() { return id; }
    public Long getCaseId() { return caseId; }
    public Long getAuthorId() { return authorId; }
    public String getBody() { return body; }
    public Instant getCreatedAt() { return createdAt; }
}
