package edu.vpkbiet.fraudtrace.trace;

import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface TraceRunRepository extends JpaRepository<TraceRun, Long> {

    List<TraceRun> findByCaseIdOrderByIdDesc(Long caseId);

    Optional<TraceRun> findFirstByCaseIdOrderByIdDesc(Long caseId);
}
