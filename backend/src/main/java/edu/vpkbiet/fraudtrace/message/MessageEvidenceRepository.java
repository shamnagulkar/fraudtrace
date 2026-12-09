package edu.vpkbiet.fraudtrace.message;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MessageEvidenceRepository extends JpaRepository<MessageEvidence, Long> {

    List<MessageEvidence> findByCaseIdOrderByIdAsc(Long caseId);
}
