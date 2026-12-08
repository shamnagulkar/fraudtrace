package edu.vpkbiet.fraudtrace.decision;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.HashMap;
import java.util.Map;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.DecisionDto;
import edu.vpkbiet.fraudtrace.casefile.CaseService;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.trace.TraceRunRepository;
import edu.vpkbiet.fraudtrace.user.UserDirectory;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** The human decision (rule: a person makes every final decision). History is kept. */
@RestController
@RequestMapping("/api/cases/{id}/decision")
public class DecisionController {

    public record DecisionRequest(@NotNull Outcome outcome, @NotBlank @Size(max = 5000) String rationale,
                                  Long traceRunId) { }

    private final DecisionRepository decisions;
    private final TraceRunRepository runs;
    private final CaseService cases;
    private final UserDirectory directory;
    private final AuditService audit;

    public DecisionController(DecisionRepository decisions, TraceRunRepository runs, CaseService cases,
                              UserDirectory directory, AuditService audit) {
        this.decisions = decisions;
        this.runs = runs;
        this.cases = cases;
        this.directory = directory;
        this.audit = audit;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    public DecisionDto decide(@PathVariable long id, @Valid @RequestBody DecisionRequest body,
                              @AuthenticationPrincipal CurrentUser me) {
        cases.require(id);
        if (body.traceRunId() != null && runs.findById(body.traceRunId())
                .filter(r -> r.getCaseId().equals(id)).isEmpty()) {
            throw ApiException.badRequest("traceRunId " + body.traceRunId() + " is not a trace run of this case");
        }
        Decision d = decisions.save(new Decision(id, body.outcome(), body.rationale(), body.traceRunId(), me.id()));
        Map<String, Object> details = new HashMap<>();
        details.put("caseId", id);
        details.put("outcome", d.getOutcome().name());
        details.put("traceRunId", d.getTraceRunId());
        audit.record(me, AuditAction.DECISION_SET, "DECISION", d.getId(), details, true);
        return CaseService.decisionDto(d, directory.usernames());
    }
}
