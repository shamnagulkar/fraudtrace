package edu.vpkbiet.fraudtrace.report;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseFile;
import edu.vpkbiet.fraudtrace.casefile.CaseRepository;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.common.PageDto;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import edu.vpkbiet.fraudtrace.report.ReportService.ReportDto;
import edu.vpkbiet.fraudtrace.report.ReportService.ReportFile;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** Report PDFs (02 §5, §8): generate for a trace run, list, download (the SHA-256 is re-checked). */
@RestController
public class ReportController {

    public record ReportRequest(@NotNull Long traceRunId) { }

    private final ReportService reports;
    private final CaseRepository cases;
    private final FraudtraceProperties props;

    public ReportController(ReportService reports, CaseRepository cases, FraudtraceProperties props) {
        this.reports = reports;
        this.cases = cases;
        this.props = props;
    }

    @PostMapping("/api/cases/{id}/reports")
    @ResponseStatus(HttpStatus.CREATED)
    public ReportDto generate(@PathVariable long id, @Valid @RequestBody ReportRequest body,
                              @AuthenticationPrincipal CurrentUser me) {
        return reports.generate(id, body.traceRunId(), me);
    }

    @GetMapping("/api/cases/{id}/reports")
    public List<ReportDto> forCase(@PathVariable long id) {
        return reports.forCase(id);
    }

    /** All reports, newest first (S5). */
    @GetMapping("/api/reports")
    public PageDto<ReportDto> all(@RequestParam(defaultValue = "0") int page, @RequestParam(defaultValue = "20") int size) {
        if (page < 0 || size < 1 || size > props.pageSizeMax()) {
            throw ApiException.badRequest("page must be >= 0 and size between 1 and " + props.pageSizeMax());
        }
        Map<Long, String> refs = cases.findAll().stream().collect(Collectors.toMap(CaseFile::getId, CaseFile::getCaseRef));
        var p = reports.all(page, size, refs);
        return new PageDto<>(p.getContent(), page, size, p.getTotalElements());
    }

    @GetMapping("/api/reports/{reportId}/download")
    public ResponseEntity<byte[]> download(@PathVariable long reportId) {
        ReportFile f = reports.file(reportId);
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_PDF)
                .header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.attachment().filename(f.fileName()).build().toString())
                .header("X-Report-SHA256", f.sha256())
                .body(f.bytes());
    }
}
