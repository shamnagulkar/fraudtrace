package edu.vpkbiet.fraudtrace.decision;

import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface DecisionRepository extends JpaRepository<Decision, Long> {

    List<Decision> findByCaseIdOrderByIdDesc(Long caseId);

    Optional<Decision> findFirstByCaseIdOrderByIdDesc(Long caseId);
}
