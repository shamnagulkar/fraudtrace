package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.Map;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsUnavailableException;
import edu.vpkbiet.fraudtrace.support.IntegrationTest;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpMethod;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * End-to-end smoke test against the REAL analytics service (06 §1.3): URL and key from .env.
 * Skipped (not failed) when the service is not running: start it with 'make run-analytics'.
 * Checks that real responses pass the backend's contract validation and are stored.
 */
class AnalyticsSmokeTest extends IntegrationTest {

    @DynamicPropertySource
    static void realAnalytics(DynamicPropertyRegistry registry) {
        registry.add("fraudtrace.analytics.url", () -> "${ANALYTICS_URL:http://127.0.0.1:8001}");
        registry.add("fraudtrace.analytics.key", () -> "${ANALYTICS_INTERNAL_KEY}");
        registry.add("fraudtrace.analytics.read-timeout-ms", () -> "120000");
    }

    @Autowired
    AnalyticsClient analytics;

    @Test
    void realServiceTraceSensitivityAndRiskPassValidation() throws Exception {
        try {
            analytics.health();
        } catch (AnalyticsUnavailableException e) {
            // only "nobody is listening" skips the test; any other error is a real failure
            Assumptions.abort("analytics service not running: " + e.getMessage());
        }
        String inv = login("inv1");
        // a real, non-self transaction of at least 5,000 USD from the dataset
        JsonNode page = body(mvc.perform(as(inv, HttpMethod.GET, "/api/transactions/search?min_usd=5000&from_ts=2022-09-02T00:00&limit=20"))
                .andExpect(status().isOk()).andReturn());
        long source = 0;
        for (JsonNode tx : page.get("items")) {
            if (!tx.get("is_self_transfer").asBoolean()) {
                source = tx.get("tx_id").asLong();
                break;
            }
        }
        assertThat(source).isPositive();
        long caseId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases", Map.of("sourceTxId", source)))
                .andExpect(status().isCreated()).andReturn()).get("id").asLong();
        JsonNode run = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andExpect(status().isCreated()).andReturn());
        assertThat(run.at("/result/summary/conservation_check").asText()).isEqualTo("PASS");
        assertThat(run.get("dataVersion").asText()).isNotBlank();
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces/sensitivity", Map.of()))
                .andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/traces/" + run.get("id").asLong() + "/risk")).andExpect(status().isOk());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM trace_runs", Integer.class)).isEqualTo(4);
    }
}
