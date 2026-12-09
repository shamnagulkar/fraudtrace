package edu.vpkbiet.fraudtrace.message;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.MessageDto;
import edu.vpkbiet.fraudtrace.common.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Victim-supplied messages (optional O1). The investigator pastes a message; the backend asks the
 * analytics checker for cues, identifiers and a spam-likelihood score, and stores everything as
 * VICTIM_SUPPLIED evidence on the CASE (audit MESSAGE_ADD). If the checker is not available the
 * message is stored anyway and its analysis shows NOT AVAILABLE.
 */
@Service
public class MessageService {

    private final MessageEvidenceRepository messages;
    private final AnalyticsClient analytics;
    private final AuditService audit;
    private final ObjectMapper json;

    public MessageService(MessageEvidenceRepository messages, AnalyticsClient analytics, AuditService audit, ObjectMapper json) {
        this.messages = messages;
        this.analytics = analytics;
        this.audit = audit;
        this.json = json;
    }

    @Transactional
    public MessageDto add(long caseId, String text, CurrentUser me) {
        JsonNode analysis = null;
        String problem = null;
        try {
            analysis = analytics.analyzeMessage(text).json();
        } catch (ApiException e) {                      // checker not trained, service down, bad reply
            problem = e.getMessage();
        }
        MessageEvidence m = messages.save(new MessageEvidence(caseId, text,
                analysis == null ? null : analysis.get("score").asDouble(),
                analysis == null ? null : analysis.get("score_band").asText(),
                analysis == null ? null : write(analysis.get("cues")),
                analysis == null ? null : write(analysis),
                analysis == null ? null : analysis.get("checker_version").asText(), me.id()));
        // The text itself is not copied into the audit log (it may contain personal details).
        audit.record(me, AuditAction.MESSAGE_ADD, "MESSAGE", m.getId(),
                Map.of("caseId", caseId, "source", m.getSource().name(), "chars", text.length(), "analyzed", analysis != null), true);
        return dto(m, me.username(), problem);
    }

    public List<MessageDto> list(long caseId, Map<Long, String> names) {
        return messages.findByCaseIdOrderByIdAsc(caseId).stream().map(m -> dto(m, names.get(m.getAddedBy()), null)).toList();
    }

    public MessageDto dto(MessageEvidence m, String addedBy, String problem) {
        JsonNode analysis = read(m.getAnalysisJson());
        String status = analysis != null ? "ANALYZED" : "NOT_AVAILABLE";
        if (analysis == null && problem == null) {
            problem = "The message checker was not available when the message was added.";
        }
        return new MessageDto(m.getId(), m.getSource().name(), m.getMessageText(), addedBy, m.getCreatedAt(), status,
                analysis, analysis == null ? problem : null);
    }

    private String write(JsonNode n) {
        try {
            return json.writeValueAsString(n);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    private JsonNode read(String s) {
        try {
            return s == null ? null : json.readTree(s);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("stored message analysis is not JSON", e);
        }
    }
}
