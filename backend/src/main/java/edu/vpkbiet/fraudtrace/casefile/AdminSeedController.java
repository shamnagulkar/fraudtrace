package edu.vpkbiet.fraudtrace.casefile;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import java.util.ArrayList;
import java.util.List;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Used only by 'make seed' (analytics/fraudtrace/seed/make_seed_cases.py, 03 §7): creates the
 * simulated complaint cases. The request carries ONLY a transaction id and a neutral summary:
 * the answer key never leaves results/seed_answer_key.json. Re-running is safe: a source that
 * already has a simulated case is skipped.
 */
@RestController
@RequestMapping("/api/admin/seed-cases")
@PreAuthorize("hasRole('ADMIN')")
public class AdminSeedController {

    public record SeedCase(@NotNull @Positive Long sourceTxId, @Size(max = 1000) String complaintSummary) { }

    public record SeedRequest(@NotEmpty @Size(max = 100) List<@Valid SeedCase> cases) { }

    public record SeedResult(Long sourceTxId, String caseRef, boolean created) { }

    private final CaseService service;
    private final CaseRepository cases;

    public AdminSeedController(CaseService service, CaseRepository cases) {
        this.service = service;
        this.cases = cases;
    }

    @PostMapping
    public List<SeedResult> seed(@Valid @RequestBody SeedRequest body, @AuthenticationPrincipal CurrentUser me) {
        List<SeedResult> out = new ArrayList<>();
        for (SeedCase s : body.cases()) {
            var existing = cases.findFirstBySourceTxIdAndOrigin(s.sourceTxId(), CaseOrigin.SIMULATED_COMPLAINT);
            if (existing.isPresent()) {
                out.add(new SeedResult(s.sourceTxId(), existing.get().getCaseRef(), false));
            } else {
                CaseFile c = service.create(s.sourceTxId(), s.complaintSummary(), CaseOrigin.SIMULATED_COMPLAINT, me);
                out.add(new SeedResult(s.sourceTxId(), c.getCaseRef(), true));
            }
        }
        return out;
    }
}
