package edu.vpkbiet.fraudtrace.audit;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletRequest;
import java.time.Instant;
import java.util.Map;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

/**
 * The ONLY place that writes audit rows (02 §7). Controllers and the security handlers call it
 * once per action, so every action is logged exactly once (TC17).
 * REQUIRES_NEW: the row is committed even when the action itself fails and its transaction
 * rolls back (e.g. an invalid analytics response is audited with success = false).
 */
@Service
public class AuditService {

    private final AuditRepository repository;
    private final ObjectMapper json;

    public AuditService(AuditRepository repository, ObjectMapper json) {
        this.repository = repository;
        this.json = json;
    }

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void record(CurrentUser user, AuditAction action, String entityType, Object entityId,
                       Map<String, ?> details, boolean success) {
        record(user == null ? null : user.id(), user == null ? null : user.username(),
                action, entityType, entityId, details, success);
    }

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void record(Long userId, String username, AuditAction action, String entityType, Object entityId,
                       Map<String, ?> details, boolean success) {
        repository.save(new AuditEntry(userId, truncate(username, 50), action.name(), entityType,
                entityId == null ? null : entityId.toString(), toJson(details), success, clientIp(),
                Instant.now()));
    }

    private String toJson(Map<String, ?> details) {
        if (details == null || details.isEmpty()) {
            return null;
        }
        try {
            return json.writeValueAsString(details);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("audit details are not serialisable", e);
        }
    }

    private static String clientIp() {
        if (RequestContextHolder.getRequestAttributes() instanceof ServletRequestAttributes attrs) {
            HttpServletRequest request = attrs.getRequest();
            return request.getRemoteAddr();    // the backend listens on 127.0.0.1 only, no proxy in front
        }
        return null;
    }

    private static String truncate(String s, int max) {
        return s == null || s.length() <= max ? s : s.substring(0, max);
    }
}
