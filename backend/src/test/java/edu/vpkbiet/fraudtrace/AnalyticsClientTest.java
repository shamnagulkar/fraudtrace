package edu.vpkbiet.fraudtrace;

import static com.github.tomakehurst.wiremock.client.WireMock.aResponse;
import static com.github.tomakehurst.wiremock.client.WireMock.equalTo;
import static com.github.tomakehurst.wiremock.client.WireMock.getRequestedFor;
import static com.github.tomakehurst.wiremock.client.WireMock.post;
import static com.github.tomakehurst.wiremock.client.WireMock.postRequestedFor;
import static com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.github.tomakehurst.wiremock.http.Fault;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsUnavailableException;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import edu.vpkbiet.fraudtrace.support.Fixtures;
import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import org.springframework.http.HttpMethod;

/**
 * The analytics client against a fake analytics service (WireMock, 06 §1.3). Every response is
 * validated before use (02 §7, D32): a broken response -> 502, nothing stored, one audit row with
 * success = false. Service down -> 503 with a clear message.
 */
class AnalyticsClientTest extends MockedAnalyticsTest {

    @Test
    void everyRequestCarriesTheInternalKey() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of())).andExpect(status().isCreated());
        ANALYTICS.verify(getRequestedFor(urlEqualTo("/transactions/1001")).withHeader("X-Internal-Key", equalTo(TEST_KEY)));
        ANALYTICS.verify(postRequestedFor(urlEqualTo("/trace")).withHeader("X-Internal-Key", equalTo(TEST_KEY)));
        ANALYTICS.verify(getRequestedFor(urlEqualTo("/health")).withHeader("X-Internal-Key", equalTo(TEST_KEY)));
    }

    /** Each case breaks exactly one rule of the TraceResult contract. */
    static List<Object[]> brokenTraces() {
        String ok = Fixtures.trace();
        return List.of(
                new Object[] {"conservation FAIL", Fixtures.trace("PROPORTIONAL", "FAIL", 600, 600), "conservation_check"},
                new Object[] {"attributed > observed", Fixtures.trace("PROPORTIONAL", "PASS", 900, 600), "attributed"},
                new Object[] {"parts do not add up", Fixtures.trace("PROPORTIONAL", "PASS", 500, 600), "attributed + unattributed"},
                new Object[] {"money not conserved", Fixtures.trace("PROPORTIONAL", "PASS", 600, 500), "not conserved"},
                new Object[] {"other method", Fixtures.trace("FIFO", "PASS", 600, 600), "method"},
                new Object[] {"other source", ok.replace("\"tx_id\":1001,\"from_account\"", "\"tx_id\":7,\"from_account\""), "source.tx_id"},
                new Object[] {"unknown edge status", ok.replace("\"status\":\"TRACED\"", "\"status\":\"MAYBE\""), "unknown value"},
                new Object[] {"missing summary", ok.replace("\"summary\":", "\"summery\":"), "summary"},
                new Object[] {"number as text", ok.replace("\"observed_usd\":800.0", "\"observed_usd\":\"800\""), "observed_usd"},
                new Object[] {"count mismatch", ok.replace("\"accounts\":2", "\"accounts\":3"), "accounts"},
                new Object[] {"ground-truth field", ok.replace("\"engine_version\":\"1.0.0\"", "\"engine_version\":\"1.0.0\",\"is_laundering\":1"), "ground-truth"},
                new Object[] {"not JSON", "<html>oops</html>", "not JSON"});
    }

    @ParameterizedTest(name = "{0} -> 502, nothing stored")
    @MethodSource("brokenTraces")
    void invalidTraceResponseIs502AndNothingStored(String name, String body, String messagePart) throws Exception {
        stubHappyAnalytics();
        stubPost("/trace", 200, body);
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.status").value(502))
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString(messagePart)));
        assertThat(jdbc.queryForObject("SELECT count(*) FROM trace_runs", Integer.class)).isZero();
        List<Map<String, Object>> traceAudit = auditRows().stream().filter(r -> "TRACE_RUN".equals(r.get("action"))).toList();
        assertThat(traceAudit).hasSize(1);
        assertThat(traceAudit.get(0).get("success")).isEqualTo(false);
        assertThat(traceAudit.get(0).get("username")).isEqualTo("inv1");
    }

    @Test
    void invalidSensitivityStoresNoRunAtAll() throws Exception {
        stubHappyAnalytics();
        // the third of the three traces claims the wrong method: the whole sensitivity run is rejected
        stubPost("/trace/sensitivity", 200,
                Fixtures.sensitivity().replace("\"method\":\"SUSPECTED_FIRST\"", "\"method\":\"FIFO\""));
        String inv = login("inv1");
        long caseId = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces/sensitivity", Map.of()))
                .andExpect(status().isBadGateway());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM trace_runs", Integer.class)).isZero();   // not even 2 of 3
    }

    @Test
    void transactionRecordRulesAreChecked() throws Exception {
        String inv = login("inv1");
        // an unscored transaction must have a null score, never 0 ("not scored" is not "safe")
        stubGet("/transactions/1001", 200, Fixtures.transaction(1001).replace("\"risk_score\":0.42", "\"risk_score\":0")
                .replace("\"SCORED\"", "\"NOT_AVAILABLE\""));
        mvc.perform(as(inv, HttpMethod.GET, "/api/transactions/1001")).andExpect(status().isBadGateway());
        stubGet("/transactions/1001", 200, Fixtures.transaction(1001).replace("\"amount_usd\":1000.0,", "\"amount_usd\":1000.0,\"is_laundering\":0,"));
        mvc.perform(as(inv, HttpMethod.GET, "/api/transactions/1001")).andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString("ground-truth")));
        stubGet("/transactions/1001", 200, Fixtures.transaction(1001));
        mvc.perform(as(inv, HttpMethod.GET, "/api/transactions/1001")).andExpect(status().isOk())
                .andExpect(jsonPath("$.risk_score").value(0.42));
    }

    @Test
    void analyticsDownGivesClear503AndIsAudited() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        ANALYTICS.stubFor(post(urlEqualTo("/trace")).willReturn(aResponse().withFault(Fault.CONNECTION_RESET_BY_PEER)));
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString("make run-analytics")));
        assertThat(auditRows()).filteredOn(r -> "TRACE_RUN".equals(r.get("action")))
                .singleElement().satisfies(r -> assertThat(r.get("success")).isEqualTo(false));
    }

    @Test
    void nothingListeningIs503() {
        // A port where nothing listens: connection refused.
        FraudtraceProperties props = new FraudtraceProperties(null,
                new FraudtraceProperties.Analytics("http://127.0.0.1:1", TEST_KEY, 500, 1000), null, null, null, null, 100, 500);
        AnalyticsClient client = new AnalyticsClient(props, new ObjectMapper());
        assertThatThrownBy(client::health).isInstanceOf(AnalyticsUnavailableException.class)
                .hasMessageContaining("not reachable at http://127.0.0.1:1");
    }

    @Test
    void analyticsErrorsMapToClearStatuses() throws Exception {
        String inv = login("inv1");
        stubGet("/health", 401, "{\"message\":\"missing or wrong X-Internal-Key header\"}");
        stubGet("/transactions/1001", 422, "{\"message\":\"source transaction 1001 is a self-transfer\"}");
        stubGet("/accounts/x/summary", 500, "Internal Server Error");
        mvc.perform(as(inv, HttpMethod.GET, "/api/transactions/1001")).andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.message").value("source transaction 1001 is a self-transfer"));
        mvc.perform(as(inv, HttpMethod.GET, "/api/accounts/x/summary")).andExpect(status().isBadGateway());
        stubHappyAnalytics();
        long caseId = createCase(inv);
        stubGet("/health", 401, "{\"message\":\"missing or wrong X-Internal-Key header\"}");
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of())).andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString("ANALYTICS_INTERNAL_KEY")));
    }

    @Test
    void riskExplanationsAreValidatedAndCachedPerModel() throws Exception {
        stubHappyAnalytics();
        String inv = login("inv1");
        long caseId = createCase(inv);
        long runId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andReturn()).get("id").asLong();
        mvc.perform(as(inv, HttpMethod.POST, "/api/traces/" + runId + "/risk")).andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2))
                .andExpect(jsonPath("$.modelVersion").value("risk-B-test"));
        mvc.perform(as(inv, HttpMethod.POST, "/api/traces/" + runId + "/risk")).andExpect(status().isOk());
        ANALYTICS.verify(1, postRequestedFor(urlEqualTo("/risk/explain")));      // second call from the cache
        stubGet("/health", 200, Fixtures.health(null));
        mvc.perform(as(inv, HttpMethod.POST, "/api/traces/" + runId + "/risk")).andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString("NOT AVAILABLE")));
        // the stored run is unchanged by risk explanations (rule 7)
        assertThat(jdbc.queryForObject("SELECT result_json FROM trace_runs", String.class)).isEqualTo(Fixtures.trace());
    }
}
