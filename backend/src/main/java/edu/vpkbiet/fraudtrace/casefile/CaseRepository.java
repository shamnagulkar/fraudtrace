package edu.vpkbiet.fraudtrace.casefile;

import java.util.Optional;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface CaseRepository extends JpaRepository<CaseFile, Long> {

    /** Queue filters; a null filter is not applied. Opened between from (inclusive) and to (exclusive). */
    @Query("SELECT c FROM CaseFile c WHERE (:status IS NULL OR c.status = :status) AND (:origin IS NULL OR c.origin = :origin)"
            + " AND (:from IS NULL OR c.createdAt >= :from) AND (:to IS NULL OR c.createdAt < :to)")
    Page<CaseFile> search(@Param("status") CaseStatus status, @Param("origin") CaseOrigin origin,
                          @Param("from") java.time.Instant from, @Param("to") java.time.Instant to, Pageable page);

    Optional<CaseFile> findFirstBySourceTxIdAndOrigin(Long sourceTxId, CaseOrigin origin);
}
