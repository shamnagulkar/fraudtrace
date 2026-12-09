package edu.vpkbiet.fraudtrace.report;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseFile;
import edu.vpkbiet.fraudtrace.casefile.CaseService;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import edu.vpkbiet.fraudtrace.decision.DecisionRepository;
import edu.vpkbiet.fraudtrace.message.MessageService;
import edu.vpkbiet.fraudtrace.note.NoteRepository;
import edu.vpkbiet.fraudtrace.trace.Method;
import edu.vpkbiet.fraudtrace.trace.TraceRun;
import edu.vpkbiet.fraudtrace.trace.TraceRunRepository;
import edu.vpkbiet.fraudtrace.trace.TraceService;
import edu.vpkbiet.fraudtrace.user.UserDirectory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

/**
 * Generates report PDFs (M8, FR12). Steps: collect the evidence (ReportData) -> draw the PDF ->
 * write the file -> store its SHA-256 -> one REPORT_GENERATE audit row. The analytics service is
 * only needed for the original currency of the reported payment and the risk reasons; if it is
 * down the report is still made and those parts say NOT AVAILABLE.
 */
@Service
public class ReportService {

    public record ReportDto(Long id, Long caseId, String caseRef, Long traceRunId, Method method, String sha256,
                            boolean reviewed, String generatedBy, Instant createdAt) { }

    /** A report file as it is downloaded. */
    public record ReportFile(String fileName, String sha256, byte[] bytes) { }

    private static final DateTimeFormatter FILE_TIME = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss").withZone(ZoneOffset.UTC);

    private final ReportRepository reports;
    private final CaseService cases;
    private final TraceService traces;
    private final TraceRunRepository runs;
    private final NoteRepository notes;
    private final DecisionRepository decisions;
    private final UserDirectory directory;
    private final AnalyticsClient analytics;
    private final AuditService audit;
    private final ObjectMapper json;
    private final MessageService messages;
    private final Path dir;
    private final ReportPdf pdf = new ReportPdf();

    public ReportService(ReportRepository reports, CaseService cases, TraceService traces, TraceRunRepository runs,
                         NoteRepository notes, DecisionRepository decisions, UserDirectory directory,
                         AnalyticsClient analytics, AuditService audit, ObjectMapper json, FraudtraceProperties props,
                         MessageService messages) {
        this.messages = messages;
        this.reports = reports;
        this.cases = cases;
        this.traces = traces;
        this.runs = runs;
        this.notes = notes;
        this.decisions = decisions;
        this.directory = directory;
        this.analytics = analytics;
        this.audit = audit;
        this.json = json;
        this.dir = Path.of(props.reports().dir()).toAbsolutePath().normalize();
    }

    public ReportDto generate(long caseId, long traceRunId, CurrentUser me) {
        CaseFile c = cases.require(caseId);
        Path file = null;
        try {
            TraceRun run = runs.findById(traceRunId).filter(r -> r.getCaseId().equals(caseId))
                    .orElseThrow(() -> ApiException.badRequest("traceRunId " + traceRunId + " is not a trace run of this case"));
            ReportData data = collect(c, run, me);
            byte[] bytes = pdf.render(data);
            String sha = sha256(bytes);
            Files.createDirectories(dir);
            String name = c.getCaseRef() + "_run" + run.getId() + "_" + FILE_TIME.format(data.generatedAt()) + "_"
                    + UUID.randomUUID().toString().substring(0, 6) + ".pdf";
            file = dir.resolve(name);
            Files.write(file, bytes);
            Report saved = reports.save(new Report(caseId, run.getId(), name, sha, data.reviewed(), me.id(), data.generatedAt()));
            audit.record(me, AuditAction.REPORT_GENERATE, "REPORT", saved.getId(), Map.of("caseId", caseId,
                    "traceRunId", run.getId(), "sha256", sha, "reviewed", data.reviewed()), true);
            return dto(saved, Map.of(caseId, c.getCaseRef()), directory.usernames(), run.getMethod());
        } catch (IOException | RuntimeException e) {
            deleteQuietly(file);
            audit.record(me, AuditAction.REPORT_GENERATE, "CASE", caseId,
                    Map.of("traceRunId", traceRunId, "error", String.valueOf(e.getMessage())), false);
            if (e instanceof ApiException api) {
                throw api;
            }
            throw new ApiException(HttpStatus.INTERNAL_SERVER_ERROR, "The report could not be generated: " + e.getMessage());
        }
    }

    public List<ReportDto> forCase(long caseId) {
        CaseFile c = cases.require(caseId);
        Map<Long, String> names = directory.usernames();
        return reports.findByCaseIdOrderByIdDesc(caseId).stream()
                .map(r -> dto(r, Map.of(caseId, c.getCaseRef()), names, null)).toList();
    }

    public org.springframework.data.domain.Page<ReportDto> all(int page, int size, Map<Long, String> caseRefs) {
        Map<Long, String> names = directory.usernames();
        return reports.findAllByOrderByIdDesc(org.springframework.data.domain.PageRequest.of(page, size))
                .map(r -> dto(r, caseRefs, names, null));
    }

    /** The stored file, after checking it still has the SHA-256 recorded when it was made. */
    public ReportFile file(long reportId) {
        Report r = reports.findById(reportId).orElseThrow(() -> ApiException.notFound("Report " + reportId));
        Path p = dir.resolve(r.getFilePath()).normalize();
        if (!p.startsWith(dir) || !Files.isRegularFile(p)) {
            throw new ApiException(HttpStatus.GONE, "The file of report " + reportId + " is missing from " + dir);
        }
        try {
            byte[] bytes = Files.readAllBytes(p);
            if (!sha256(bytes).equals(r.getSha256())) {
                throw new ApiException(HttpStatus.CONFLICT, "The file of report " + reportId
                        + " no longer matches its stored SHA-256: it was changed after it was generated");
            }
            return new ReportFile(r.getFilePath(), r.getSha256(), bytes);
        } catch (IOException e) {
            throw new ApiException(HttpStatus.INTERNAL_SERVER_ERROR, "Could not read report " + reportId);
        }
    }

    // ------------------------------------------------------------------ collecting the evidence
    ReportData collect(CaseFile c, TraceRun run, CurrentUser me) throws JsonProcessingException {
        Map<Long, String> names = directory.usernames();
        JsonNode result = json.readTree(run.getResultJson());

        JsonNode source = null;
        String sourceProblem = null;
        try {
            source = analytics.transaction(c.getSourceTxId()).json();
        } catch (ApiException e) {
            sourceProblem = "analysis service: " + e.getMessage();
        }

        Map<Long, JsonNode> risk = null;
        String riskModel = null;
        String riskProblem = null;
        try {
            JsonNode r = traces.risk(run.getId());
            risk = new HashMap<>();
            for (JsonNode item : r.get("items")) {
                risk.put(item.get("tx_id").asLong(), item);
            }
            riskModel = r.get("modelVersion").asText();
        } catch (ApiException e) {
            riskProblem = e.getMessage();
        }

        List<ReportData.NoteRow> noteRows = notes.findByCaseIdOrderByIdAsc(c.getId()).stream()
                .map(n -> new ReportData.NoteRow(names.get(n.getAuthorId()), n.getBody(), n.getCreatedAt())).toList();
        List<ReportData.DecisionRow> decisionRows = decisions.findByCaseIdOrderByIdDesc(c.getId()).stream()
                .map(d -> new ReportData.DecisionRow(d.getOutcome().name(), d.getRationale(), d.getTraceRunId(),
                        names.get(d.getDecidedBy()), d.getDecidedAt())).toList();

        return new ReportData(c.getCaseRef(), c.getStatus().name(), c.getOrigin().name(), c.getComplaintSummary(),
                names.get(c.getCreatedBy()), c.getCreatedAt(),
                Instant.now().truncatedTo(ChronoUnit.MILLIS), me.username(),
                run.getId(), run.getMethod().name(), run.getCreatedAt(), names.get(run.getCreatedBy()),
                run.getDataVersion(), run.getEngineVersion(), run.getModelVersion(),
                sha256(run.getResultJson().getBytes(StandardCharsets.UTF_8)), result,
                source, sourceProblem, risk, riskModel, riskProblem,
                sensitivity(run, result).orElse(null), noteRows, decisionRows,
                messages.list(c.getId(), names).stream()      // victim-supplied messages (optional O1)
                        .map(m -> new ReportData.MessageRow(m.text(), m.addedBy(), m.createdAt(), m.analysis(),
                                m.analysisProblem())).toList());
    }

    /**
     * Section 5: the latest run of each of the 3 methods whose parameters are the same as this
     * run's (apart from the method). Present only if all 3 exist, e.g. after "Sensitivity".
     */
    Optional<List<ReportData.SensitivityRun>> sensitivity(TraceRun chosen, JsonNode chosenResult) throws JsonProcessingException {
        JsonNode key = withoutMethod(chosenResult.get("params"));
        Map<Method, ReportData.SensitivityRun> found = new LinkedHashMap<>();
        found.put(chosen.getMethod(), new ReportData.SensitivityRun(chosen.getId(), chosen.getMethod().name(), chosenResult));
        for (TraceRun r : runs.findByCaseIdOrderByIdDesc(chosen.getCaseId())) {      // newest first
            if (found.containsKey(r.getMethod())) {
                continue;
            }
            JsonNode res = json.readTree(r.getResultJson());
            if (withoutMethod(res.get("params")).equals(key)) {
                found.put(r.getMethod(), new ReportData.SensitivityRun(r.getId(), r.getMethod().name(), res));
            }
        }
        if (found.size() < 3) {
            return Optional.empty();
        }
        List<ReportData.SensitivityRun> ordered = new ArrayList<>();
        for (Method m : List.of(Method.PROPORTIONAL, Method.FIFO, Method.SUSPECTED_FIRST)) {
            ordered.add(found.get(m));
        }
        return Optional.of(ordered);
    }

    private static JsonNode withoutMethod(JsonNode params) {
        ObjectNode p = params.deepCopy();
        p.remove("method");
        return p;
    }

    // ------------------------------------------------------------------ helpers
    private ReportDto dto(Report r, Map<Long, String> caseRefs, Map<Long, String> names, Method method) {
        Method m = method != null ? method : runs.findById(r.getTraceRunId()).map(TraceRun::getMethod).orElse(null);
        return new ReportDto(r.getId(), r.getCaseId(), caseRefs.get(r.getCaseId()), r.getTraceRunId(), m, r.getSha256(),
                r.isReviewed(), names.get(r.getGeneratedBy()), r.getCreatedAt());
    }

    public static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void deleteQuietly(Path file) {
        if (file != null) {
            try {
                Files.deleteIfExists(file);
            } catch (IOException ignored) {
                // nothing more to do: the report row was not stored
            }
        }
    }
}
