package edu.vpkbiet.fraudtrace;

import static com.github.tomakehurst.wiremock.client.WireMock.equalToJson;
import static com.github.tomakehurst.wiremock.client.WireMock.postRequestedFor;
import static com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;

/**
 * Optional O1: victim-supplied messages. TC15 (06 §1.3): a message is attached to a CASE by a person,
 * stored as VICTIM_SUPPLIED and audited as MESSAGE_ADD; no API links it to a transaction. A message
 * whose analysis is missing shows NOT AVAILABLE, and the report shows cues, identifiers, then the score.
 */
class MessageEvidenceTest extends MockedAnalyticsTest {

    static final String SCAM = "Your SBI account will be blocked today. Update KYC at http://sbi-kyc.in/v or pay to help@ybl";
    static final String ANALYSIS = """
            {"cues": [{"code": "ACCOUNT_THREAT", "description": "Threat to block an account, or a KYC/PAN/Aadhaar update",
                       "evidence": "account will be blocked"},
                      {"code": "LINK", "description": "Contains a link", "evidence": "http://sbi-kyc.in/v"}],
             "identifiers": [{"type": "URL", "value": "http://sbi-kyc.in/v"}, {"type": "UPI_ID", "value": "help@ybl"}],
             "score": 0.6272,
             "score_title": "Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)",
             "score_band": "UNCLEAR",
             "top_terms": [{"term": "your", "weight": 0.31}, {"term": "http", "weight": 0.22}],
             "checker_version": "msg-test", "note": "Supporting evidence only."}""";

    private long addMessage(String token, long caseId, String text) throws Exception {
        return body(mvc.perform(as(token, HttpMethod.POST, "/api/cases/" + caseId + "/messages", Map.of("text", text)))
                .andExpect(status().isCreated()).andReturn()).get("id").asLong();
    }

    @Test
    void tc15MessageIsStoredOnTheCaseAsVictimSuppliedAndAuditedOnce() throws Exception {
        stubHappyAnalytics();
        stubPost("/message/analyze", 200, ANALYSIS);
        String inv = login("inv1");
        long caseId = createCase(inv);
        long before = jdbc.queryForObject("SELECT coalesce(max(id), 0) FROM audit_log", Long.class);

        JsonNode m = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/messages", Map.of("text", SCAM)))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.source").value("VICTIM_SUPPLIED"))
                .andExpect(jsonPath("$.analysisStatus").value("ANALYZED"))
                .andExpect(jsonPath("$.analysis.identifiers[1].value").value("help@ybl"))
                .andReturn());

        Map<String, Object> row = jdbc.queryForMap("SELECT * FROM message_evidence WHERE id = ?", m.get("id").asLong());
        assertThat(row.get("case_id")).isEqualTo(caseId);
        assertThat(row.get("source")).isEqualTo("VICTIM_SUPPLIED");
        assertThat(row.get("message_text")).isEqualTo(SCAM);
        assertThat(row.get("score_band")).isEqualTo("UNCLEAR");
        assertThat(row.get("checker_version")).isEqualTo("msg-test");
        // only the text goes to the checker: no case, no transaction
        ANALYTICS.verify(postRequestedFor(urlEqualTo("/message/analyze")).withRequestBody(equalToJson(
                json.writeValueAsString(Map.of("text", SCAM)))));
        List<Map<String, Object>> audit = jdbc.queryForList("SELECT * FROM audit_log WHERE id > ?", before);
        assertThat(audit).hasSize(1);
        assertThat(audit.get(0).get("action")).isEqualTo("MESSAGE_ADD");
        assertThat(audit.get(0).get("username")).isEqualTo("inv1");
        assertThat((String) audit.get(0).get("details_json")).contains("\"caseId\"").doesNotContain("blocked");  // no text in the log

        // the case workspace lists it
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases/" + caseId)).andExpect(status().isOk())
                .andExpect(jsonPath("$.messageEvidence[0].text").value(SCAM))
                .andExpect(jsonPath("$.messageEvidence[0].analysis.cues[0].code").value("ACCOUNT_THREAT"));
    }

    @Test
    void tc15NoApiLinksAMessageToATransaction() throws Exception {
        stubHappyAnalytics();
        stubPost("/message/analyze", 200, ANALYSIS);
        String inv = login("inv1");
        long caseId = createCase(inv);
        // a transaction field is rejected, not silently ignored
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/messages", Map.of("text", SCAM, "txId", 1002)))
                .andExpect(status().isBadRequest());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM message_evidence", Integer.class)).isZero();
        // the table has no transaction column at all
        List<String> columns = jdbc.queryForList("SELECT column_name FROM information_schema.columns "
                + "WHERE table_schema = DATABASE() AND table_name = 'message_evidence'", String.class);
        assertThat(columns).isNotEmpty().noneMatch(c -> c.toLowerCase().contains("tx") || c.toLowerCase().contains("transaction"));
        // append-only: no update or delete
        long id = addMessage(inv, caseId, SCAM);
        for (HttpMethod method : List.of(HttpMethod.PUT, HttpMethod.PATCH, HttpMethod.DELETE)) {
            mvc.perform(as(inv, method, "/api/cases/" + caseId + "/messages/" + id)).andExpect(status().is4xxClientError());
            mvc.perform(as(inv, method, "/api/cases/" + caseId + "/messages")).andExpect(status().is4xxClientError());
        }
        // an analysis that mentions a transaction breaks the contract: it is not stored as analysis
        stubPost("/message/analyze", 200, ANALYSIS.replace("\"note\"", "\"tx_id\": 1002, \"note\""));
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/messages", Map.of("text", "second")))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.analysisStatus").value("NOT_AVAILABLE"));
        assertThat(jdbc.queryForObject("SELECT count(*) FROM message_evidence WHERE analysis_json IS NOT NULL "
                + "AND JSON_CONTAINS_PATH(analysis_json, 'one', '$.tx_id')", Integer.class)).isZero();
    }

    @Test
    void messageWithoutAnalysisIsStoredAndShowsNotAvailable() throws Exception {
        stubHappyAnalytics();
        stubPost("/message/analyze", 503, """
                {"timestamp": "t", "status": 503, "error": "Service Unavailable",
                 "message": "The message checker is not trained yet: run `make train-message`.", "path": "/message/analyze"}""");
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/messages", Map.of("text", SCAM)))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.analysisStatus").value("NOT_AVAILABLE"))
                .andExpect(jsonPath("$.analysis").isEmpty())
                .andExpect(jsonPath("$.analysisProblem").value("The message checker is not trained yet: run `make train-message`."));
        Map<String, Object> row = jdbc.queryForMap("SELECT * FROM message_evidence");
        assertThat(row.get("score")).isNull();            // never 0, never "safe"
        assertThat(row.get("score_band")).isNull();
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases/" + caseId + "/messages")).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].analysisStatus").value("NOT_AVAILABLE"));
    }

    @Test
    void reportSection9ShowsCuesThenIdentifiersThenTheScore() throws Exception {
        stubHappyAnalytics();
        stubPost("/message/analyze", 200, ANALYSIS);
        String inv = login("inv1");
        long caseId = createCase(inv);
        long runId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andExpect(status().isCreated()).andReturn()).get("id").asLong();
        addMessage(inv, caseId, SCAM);
        long reportId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/reports", Map.of("traceRunId", runId)))
                .andExpect(status().isCreated()).andReturn()).get("id").asLong();
        byte[] pdf = mvc.perform(as(inv, HttpMethod.GET, "/api/reports/" + reportId + "/download"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsByteArray();
        String text = ReportTest.text(pdf);
        String section = text.substring(text.indexOf(ReportTest.flat("9. Victim-supplied")), text.indexOf(ReportTest.flat("10. Investigator")));

        assertThat(section).doesNotContain(ReportTest.flat("NOT AVAILABLE - no message"));
        assertThat(section).contains(ReportTest.flat("VICTIM_SUPPLIED, added by inv1"), ReportTest.flat("sbi-kyc.in"));
        int cues = section.indexOf(ReportTest.flat("1. Scam cues"));
        int ids = section.indexOf(ReportTest.flat("2. Identifiers mentioned in the message"));
        int score = section.indexOf(ReportTest.flat("3. Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)"));
        assertThat(cues).isGreaterThan(0);
        assertThat(ids).isGreaterThan(cues);
        assertThat(score).isGreaterThan(ids);
        assertThat(section).contains(ReportTest.flat("Threat to block an account"), ReportTest.flat("UPI ID: help@ybl"),
                ReportTest.flat("0.63 - unclear"));
        assertThat(text).contains(ReportTest.flat("Message checker msg-test"));
        assertThat(text).contains(ReportTest.flat("Victim-supplied message: YES - 1 attached to the case (section 9), not to a transaction"));
    }
}
