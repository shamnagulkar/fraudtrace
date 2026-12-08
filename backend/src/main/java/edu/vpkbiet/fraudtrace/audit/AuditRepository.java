package edu.vpkbiet.fraudtrace.audit;

import java.time.Instant;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface AuditRepository extends JpaRepository<AuditEntry, Long> {

    /** Admin audit search; a null filter means "any". Newest first. */
    @Query("""
            SELECT a FROM AuditEntry a
            WHERE (:username IS NULL OR a.username = :username)
              AND (:action IS NULL OR a.action = :action)
              AND (:fromTs IS NULL OR a.createdAt >= :fromTs)
              AND (:toTs IS NULL OR a.createdAt <= :toTs)
            ORDER BY a.createdAt DESC, a.id DESC""")
    Page<AuditEntry> search(@Param("username") String username, @Param("action") String action,
                            @Param("fromTs") Instant fromTs, @Param("toTs") Instant toTs, Pageable page);
}
