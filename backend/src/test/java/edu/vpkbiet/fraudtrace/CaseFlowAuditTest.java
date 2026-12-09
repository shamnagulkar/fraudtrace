package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.support.Fixtures;
import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;

/**
 * TC17 (06 §1.3): open case -> run trace -> add note -> generate report => exactly one matching audit
 * row per action, with user and time. A decision is audited the same way (DECISION_SET).
 * Also checks what is stored for a trace run and the append-only rules.
 */
class CaseFlowAuditTest extends MockedAnalyticsTest {

    @Test
    void tc17EachActionAuditedExactlyOnceWithUserAndTime() throws Exception {
        stubHappyAnalytics();
        long caseId = createCase(login("admin"));
        String inv = login("inv1");
        long before = jdbc.queryForObject("SELECT coalesce(max(id), 0) FROM audit_log", Long.class);
        Instant start = Instant.now().minusSeconds(1);

        mvc.perform(as(inv, HttpMethod.GET, "/api/cases/" + caseId)).andExpect(status().isOk());
        JsonNode run = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces",
                Map.of("method", "PROPORTIONAL", "windowHours", 120, "hopLimit", 6))).andExpect(status().isCreated()).andReturn());
        long runId = run.get("id").asLong();
        long noteId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/notes",
                Map.of("body", "Checked the trace."))).andExpect(status().isCreated()).andReturn()).get("id").asLong();
        long reportId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/reports",
                Map.of("traceRunId", runId))).andExpect(status().isCreated()).andReturn()).get("id").asLong();
        long decisionId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "ESCALATE", "rationale", "Funds moved on quickly.", "traceRunId", runId)))
                .andExpect(status().isCreated()).andReturn()).get("id").asLong();

        List<Map<String, Object>> rows = jdbc.queryForList("SELECT * FROM audit_log WHERE id > ? ORDER BY id", before);
        assertThat(rows).extracting(r -> r.get("action") + " " + r.get("entity_type") + " " + r.get("entity_id"))
                .containsExactly("CASE_VIEW CASE " + caseId, "TRACE_RUN TRACE_RUN " + runId,
                        "NOTE_ADD NOTE " + noteId, "REPORT_GENERATE REPORT " + reportId, "DECISION_SET DECISION " + decisionId);
        Long inv1Id = jdbc.queryForObject("SELECT id FROM users WHERE username = 'inv1'", Long.class);
        assertThat(rows).allSatisfy(r -> {
            assertThat(r.get("user_id")).isEqualTo(inv1Id);
            assertThat(r.get("username")).isEqualTo("inv1");
            assertThat(r.get("success")).isEqualTo(true);
            Instant at = ((java.time.LocalDateTime) r.get("created_at")).toInstant(java.time.ZoneOffset.UTC);
            assertThat(at).isBetween(start, Instant.now().plusSeconds(1));
        });
    }

    @Test
    void traceRunStoresFullResultParamsAndVersions() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.result.summary.conservation_check").value("PASS"))
                .andExpect(jsonPath("$.modelVersion").value("risk-B-test"));
        Map<String, Object> row = jdbc.queryForMap("SELECT * FROM trace_runs");
        assertThat(row.get("result_json")).isEqualTo(Fixtures.trace());   // stored exactly as received
        assertThat(json.readTree((String) row.get("params_json")).get("window_hours").asDouble()).isEqualTo(120.0);
        assertThat(row.get("method")).isEqualTo("PROPORTIONAL");
        assertThat(row.get("data_version")).isEqualTo("data-test");
        assertThat(row.get("engine_version")).isEqualTo("1.0.0");
        assertThat(row.get("model_version")).isEqualTo("risk-B-test");
        assertThat(row.get("accounts_count")).isEqualTo(2);
        assertThat(row.get("edges_count")).isEqualTo(2);
        assertThat(row.get("total_attributed_held_usd").toString()).isEqualTo("1000.00");
        // only the fields the user set (plus source and method) are sent: the engine applies its defaults
        ANALYTICS.verify(com.github.tomakehurst.wiremock.client.WireMock.postRequestedFor(
                        com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo("/trace"))
                .withRequestBody(com.github.tomakehurst.wiremock.client.WireMock.equalToJson(
                        "{\"source_tx_id\":1001,\"method\":\"PROPORTIONAL\"}")));
    }

    @Test
    void sensitivityStoresThreeRunsAndAuditsOnce() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces/sensitivity", Map.of("hopLimit", 4)))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.runs.length()").value(3))
                .andExpect(jsonPath("$.ranges.total_held.min").value(1000.0));
        assertThat(jdbc.queryForList("SELECT method FROM trace_runs ORDER BY id", String.class))
                .containsExactly("PROPORTIONAL", "FIFO", "SUSPECTED_FIRST");
        assertThat(auditRows()).filteredOn(r -> "TRACE_SENSITIVITY".equals(r.get("action"))).hasSize(1);
    }

    @Test
    void traceParameterBoundsAreEnforcedBeforeCallingAnalytics() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        for (Map<String, Object> bad : List.<Map<String, Object>>of(Map.of("windowHours", 721), Map.of("windowHours", 0.5),
                Map.of("hopLimit", 11), Map.of("hopLimit", 0), Map.of("maxAccounts", 9), Map.of("maxAccounts", 1001),
                Map.of("minFollowUsd", -1), Map.of("openingBalanceMode", "MAGIC"), Map.of("method", "LIFO"),
                Map.of("windowHourz", 10))) {
            mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", bad))
                    .andExpect(status().isBadRequest()).andExpect(jsonPath("$.status").value(400));
        }
        ANALYTICS.verify(0, com.github.tomakehurst.wiremock.client.WireMock.postRequestedFor(
                com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo("/trace")));
        assertThat(jdbc.queryForObject("SELECT count(*) FROM trace_runs", Integer.class)).isZero();
    }

    @Test
    void notesAreAppendOnlyAndDecisionsKeepHistory() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/notes", Map.of("body", "first"))).andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/notes", Map.of("body", "second"))).andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/notes", Map.of("body", " "))).andExpect(status().isBadRequest());
        long noteId = jdbc.queryForObject("SELECT min(id) FROM notes", Long.class);
        for (HttpMethod m : List.of(HttpMethod.PUT, HttpMethod.PATCH, HttpMethod.DELETE)) {
            mvc.perform(as(inv, m, "/api/cases/" + caseId + "/notes/" + noteId)).andExpect(status().is4xxClientError());
            mvc.perform(as(inv, m, "/api/cases/" + caseId + "/notes")).andExpect(status().isMethodNotAllowed());
        }
        assertThat(jdbc.queryForList("SELECT body FROM notes ORDER BY id", String.class)).containsExactly("first", "second");

        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "NEEDS_MORE_INFO", "rationale", "Waiting for statements"))).andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "ESCALATE", "rationale", "Statements received"))).andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "GUILTY", "rationale", "x"))).andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "ESCALATE", "rationale", "x", "traceRunId", 999999))).andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases/" + caseId)).andExpect(status().isOk())
                .andExpect(jsonPath("$.latestDecision.outcome").value("ESCALATE"))
                .andExpect(jsonPath("$.decisions.length()").value(2))
                .andExpect(jsonPath("$.notes.length()").value(2))
                .andExpect(jsonPath("$.messageEvidence.length()").value(0));
    }

    @Test
    void caseCreationQueueAndUpdate() throws Exception {
        stubHappyAnalytics();
        stubGet("/transactions/1003", 200, Fixtures.transaction(1003, false, "NOT_AVAILABLE", null));
        stubGet("/transactions/1004", 200, Fixtures.transaction(1004, true, "NOT_SCORED_SELF_TRANSFER", null));
        stubGet("/transactions/1005", 404, "{\"timestamp\":\"t\",\"status\":404,\"error\":\"Not Found\",\"message\":\"transaction 1005 not found\",\"path\":\"/transactions/1005\"}");
        String inv = login("inv1");
        long first = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases", Map.of("sourceTxId", 1003))).andExpect(status().isCreated())
                .andExpect(jsonPath("$.sourceRiskScore").value(org.hamcrest.Matchers.nullValue()));   // never 0
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases", Map.of("sourceTxId", 1004))).andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString("self-transfer")));
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases", Map.of("sourceTxId", 1005))).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("transaction 1005 not found"));

        JsonNode queue = body(mvc.perform(as(inv, HttpMethod.GET, "/api/cases")).andExpect(status().isOk()).andReturn());
        assertThat(queue.get("total").asInt()).isEqualTo(2);
        assertThat(queue.get("items").get(0).get("id").asLong()).isEqualTo(first);   // scored case first (sort=risk)
        assertThat(queue.get("items").get(0).get("caseRef").asText()).matches("FT-\\d{4}-\\d{4}");
        assertThat(queue.get("items").get(1).get("sourceRiskScore").isNull()).isTrue();

        long inv2 = jdbc.queryForObject("SELECT id FROM users WHERE username = 'inv2'", Long.class);
        mvc.perform(as(inv, HttpMethod.PATCH, "/api/cases/" + first, Map.of("status", "IN_REVIEW", "assignedTo", inv2)))
                .andExpect(status().isOk()).andExpect(jsonPath("$.status").value("IN_REVIEW"))
                .andExpect(jsonPath("$.assignedTo").value("inv2"));
        mvc.perform(as(inv, HttpMethod.PATCH, "/api/cases/" + first, Map.of("status", "DONE"))).andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.PATCH, "/api/cases/" + first, Map.of("sourceTxId", 5))).andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases?status=IN_REVIEW")).andExpect(jsonPath("$.total").value(1));
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases?size=1000")).andExpect(status().isBadRequest());
        // date filter on the day the case was opened (UTC, both ends inclusive)
        String today = java.time.LocalDate.now(java.time.ZoneOffset.UTC).toString();
        String tomorrow = java.time.LocalDate.now(java.time.ZoneOffset.UTC).plusDays(1).toString();
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases?from=" + today + "&to=" + today)).andExpect(jsonPath("$.total").value(2));
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases?from=" + tomorrow)).andExpect(jsonPath("$.total").value(0));
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases?from=" + tomorrow + "&to=" + today)).andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases?from=yesterday")).andExpect(status().isBadRequest());
        assertThat(auditRows()).filteredOn(r -> "CASE_CREATE".equals(r.get("action"))).hasSize(2);
    }
}
