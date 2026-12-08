package edu.vpkbiet.fraudtrace.audit;

import java.time.Instant;
import edu.vpkbiet.fraudtrace.common.PageDto;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import org.springframework.data.domain.PageRequest;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** GET /api/admin/audit?user=&action=&from=&to=&page=&size= (ADMIN only), newest first. */
@RestController
@RequestMapping("/api/admin/audit")
@PreAuthorize("hasRole('ADMIN')")
public class AdminAuditController {

    public record AuditDto(Long id, Instant createdAt, Long userId, String username, String action,
                           String entityType, String entityId, String detailsJson, boolean success, String ip) {

        static AuditDto of(AuditEntry a) {
            return new AuditDto(a.getId(), a.getCreatedAt(), a.getUserId(), a.getUsername(), a.getAction(),
                    a.getEntityType(), a.getEntityId(), a.getDetailsJson(), a.isSuccess(), a.getIp());
        }
    }

    private final AuditRepository repository;
    private final int maxSize;

    public AdminAuditController(AuditRepository repository, FraudtraceProperties props) {
        this.repository = repository;
        this.maxSize = props.pageSizeMax();
    }

    @GetMapping
    public PageDto<AuditDto> search(@RequestParam(required = false) String user,
                                    @RequestParam(required = false) AuditAction action,
                                    @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant from,
                                    @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant to,
                                    @RequestParam(defaultValue = "0") int page,
                                    @RequestParam(defaultValue = "50") int size) {
        PageRequest request = PageDto.request(page, size, maxSize);
        return PageDto.of(repository.search(user, action == null ? null : action.name(), from, to, request)
                .map(AuditDto::of));
    }
}
