package edu.vpkbiet.fraudtrace.report;

import java.util.List;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ReportRepository extends JpaRepository<Report, Long> {

    List<Report> findByCaseIdOrderByIdDesc(Long caseId);

    Page<Report> findAllByOrderByIdDesc(Pageable page);
}
