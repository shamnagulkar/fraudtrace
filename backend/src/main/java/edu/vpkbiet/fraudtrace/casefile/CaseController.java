package edu.vpkbiet.fraudtrace.casefile;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import java.util.LinkedHashMap;
import java.util.Map;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.CaseDetail;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.CaseSummary;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.common.PageDto;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import edu.vpkbiet.fraudtrace.user.User;
import edu.vpkbiet.fraudtrace.user.UserDirectory;
import edu.vpkbiet.fraudtrace.user.UserRepository;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/cases")
public class CaseController {

    public record CreateCaseRequest(@NotNull @Positive Long sourceTxId, @Size(max = 1000) String complaintSummary) { }

    private final CaseService service;
    private final CaseRepository cases;
    private final UserRepository users;
    private final UserDirectory directory;
    private final AuditService audit;
    private final int maxSize;

    public CaseController(CaseService service, CaseRepository cases, UserRepository users, UserDirectory directory,
                          AuditService audit, FraudtraceProperties props) {
        this.service = service;
        this.cases = cases;
        this.users = users;
        this.directory = directory;
        this.audit = audit;
        this.maxSize = props.pageSizeMax();
    }

    /**
     * The case queue (S2). sort=risk (default: highest source risk score first) or sort=date (newest
     * first). from/to (yyyy-MM-dd, UTC, both inclusive) filter on the day the case was opened.
     */
    @GetMapping
    @Transactional(readOnly = true)
    public PageDto<CaseSummary> list(@RequestParam(required = false) CaseStatus status,
                                     @RequestParam(required = false) CaseOrigin origin,
                                     @RequestParam(required = false) java.time.LocalDate from,
                                     @RequestParam(required = false) java.time.LocalDate to,
                                     @RequestParam(defaultValue = "risk") String sort,
                                     @RequestParam(defaultValue = "0") int page,
                                     @RequestParam(defaultValue = "20") int size) {
        Sort order = switch (sort) {
            // MySQL sorts NULL lowest, so DESC puts unscored cases last
            case "risk" -> Sort.by(Sort.Order.desc("sourceRiskScore"), Sort.Order.desc("createdAt"), Sort.Order.desc("id"));
            case "date" -> Sort.by(Sort.Order.desc("createdAt"), Sort.Order.desc("id"));
            default -> throw ApiException.badRequest("sort must be 'risk' or 'date'");
        };
        PageRequest request = PageDto.request(page, size, maxSize).withSort(order);
        Map<Long, String> names = directory.usernames();
        java.time.Instant fromAt = from == null ? null : from.atStartOfDay(java.time.ZoneOffset.UTC).toInstant();
        java.time.Instant toAt = to == null ? null : to.plusDays(1).atStartOfDay(java.time.ZoneOffset.UTC).toInstant();
        if (fromAt != null && toAt != null && !fromAt.isBefore(toAt)) {
            throw ApiException.badRequest("from must not be after to");
        }
        return PageDto.of(cases.search(status, origin, fromAt, toAt, request).map(c -> service.summary(c, names)));
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public CaseSummary create(@Valid @RequestBody CreateCaseRequest body, @AuthenticationPrincipal CurrentUser me) {
        CaseFile c = service.create(body.sourceTxId(), body.complaintSummary(), CaseOrigin.MANUAL, me);
        return service.summary(c, directory.usernames());
    }

    @GetMapping("/{id}")
    public CaseDetail get(@PathVariable long id, @AuthenticationPrincipal CurrentUser me) {
        return service.view(id, me);
    }

    /**
     * {status?, assignedTo?}: a missing field is left unchanged; "assignedTo": null unassigns.
     * Read as a JSON tree so that "missing" and "null" can be told apart.
     */
    @PatchMapping("/{id}")
    @Transactional
    public CaseSummary update(@PathVariable long id, @RequestBody JsonNode body, @AuthenticationPrincipal CurrentUser me) {
        CaseFile c = service.require(id);
        if (body == null || !body.isObject()) {
            throw ApiException.badRequest("Body must be a JSON object");
        }
        body.fieldNames().forEachRemaining(f -> {
            if (!f.equals("status") && !f.equals("assignedTo")) {
                throw ApiException.badRequest("Unknown field '" + f + "'");
            }
        });
        Map<String, Object> changed = new LinkedHashMap<>();
        if (body.has("status")) {
            CaseStatus status;
            try {
                status = CaseStatus.valueOf(body.get("status").asText());
            } catch (IllegalArgumentException e) {
                throw ApiException.badRequest("status must be OPEN, IN_REVIEW or CLOSED");
            }
            if (status != c.getStatus()) {
                changed.put("status", status.name());
                c.setStatus(status);
            }
        }
        if (body.has("assignedTo")) {
            JsonNode a = body.get("assignedTo");
            Long assignee = null;
            if (!a.isNull()) {
                if (!a.canConvertToLong()) {
                    throw ApiException.badRequest("assignedTo must be a user id or null");
                }
                User u = users.findById(a.asLong()).filter(User::isActive)
                        .orElseThrow(() -> ApiException.badRequest("assignedTo must be an active user"));
                assignee = u.getId();
            }
            if (!java.util.Objects.equals(assignee, c.getAssignedTo())) {
                changed.put("assignedTo", assignee);          // may be null (unassigned)
                c.setAssignedTo(assignee);
            }
        }
        audit.record(me, AuditAction.CASE_UPDATE, "CASE", id, changed, true);
        return service.summary(c, directory.usernames());
    }
}
