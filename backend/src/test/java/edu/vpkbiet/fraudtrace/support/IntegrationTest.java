package edu.vpkbiet.fraudtrace.support;

import static com.github.tomakehurst.wiremock.client.WireMock.aResponse;
import static com.github.tomakehurst.wiremock.client.WireMock.get;
import static com.github.tomakehurst.wiremock.client.WireMock.post;
import static com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo;
import static com.github.tomakehurst.wiremock.core.WireMockConfiguration.options;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.request;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.github.tomakehurst.wiremock.WireMockServer;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

/**
 * Base for backend tests: the real Spring app + MySQL (fraudtrace_test). Every test starts with
 * empty case/audit tables. MockedAnalyticsTest points the backend at WireMock; AnalyticsSmokeTest
 * at the real analytics service.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(TestDatabaseConfig.class)
public abstract class IntegrationTest {

    protected static final WireMockServer ANALYTICS = new WireMockServer(options().dynamicPort());
    protected static final String TEST_KEY = "test-only-internal-key-0123456789";
    protected static final Map<String, String> PASSWORDS = Map.of(
            "admin", "test-admin-password-1", "inv1", "test-inv1-password-1", "inv2", "test-inv2-password-1");

    static {
        ANALYTICS.start();
    }

    @Autowired
    protected MockMvc mvc;
    @Autowired
    protected ObjectMapper json;
    @Autowired
    protected JdbcTemplate jdbc;

    @BeforeEach
    void emptyTables() {
        ANALYTICS.resetAll();
        for (String table : List.of("decisions", "notes", "reports", "message_evidence", "trace_runs", "cases", "audit_log")) {
            jdbc.update("DELETE FROM " + table);
        }
        jdbc.update("DELETE FROM users WHERE username NOT IN ('admin', 'inv1', 'inv2')");
        jdbc.update("UPDATE users SET active = TRUE, role = IF(username = 'admin', 'ADMIN', 'INVESTIGATOR')");
    }

    // ------------------------------------------------------------------ analytics stubs
    protected static void stubGet(String path, int status, String body) {
        ANALYTICS.stubFor(get(urlEqualTo(path)).willReturn(aResponse().withStatus(status)
                .withHeader("Content-Type", "application/json").withBody(body)));
    }

    protected static void stubPost(String path, int status, String body) {
        ANALYTICS.stubFor(post(urlEqualTo(path)).willReturn(aResponse().withStatus(status)
                .withHeader("Content-Type", "application/json").withBody(body)));
    }

    /** A healthy analytics service that knows transaction 1001 and traces it correctly. */
    protected static void stubHappyAnalytics() {
        stubGet("/health", 200, Fixtures.health("risk-B-test"));
        stubGet("/transactions/" + Fixtures.SOURCE, 200, Fixtures.transaction(Fixtures.SOURCE));
        stubPost("/trace", 200, Fixtures.trace());
        stubPost("/trace/sensitivity", 200, Fixtures.sensitivity());
        stubPost("/risk/explain", 200, Fixtures.risk("risk-B-test"));
    }

    // ------------------------------------------------------------------ HTTP helpers
    protected String login(String username) throws Exception {
        MvcResult r = mvc.perform(request(HttpMethod.POST, "/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("username", username, "password", PASSWORDS.get(username)))))
                .andExpect(status().isOk()).andReturn();
        return json.readTree(r.getResponse().getContentAsString()).get("token").asText();
    }

    protected MockHttpServletRequestBuilder as(String token, HttpMethod method, String url) {
        return request(method, url).header("Authorization", "Bearer " + token);
    }

    protected MockHttpServletRequestBuilder as(String token, HttpMethod method, String url, Object body) throws Exception {
        return as(token, method, url).contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(body));
    }

    protected JsonNode body(MvcResult r) throws Exception {
        return json.readTree(r.getResponse().getContentAsString());
    }

    /** Creates a case for source 1001 as the given user and returns its id. */
    protected long createCase(String token) throws Exception {
        MvcResult r = mvc.perform(as(token, HttpMethod.POST, "/api/cases",
                Map.of("sourceTxId", Fixtures.SOURCE, "complaintSummary", "Customer reports a payment")))
                .andExpect(status().isCreated()).andReturn();
        return body(r).get("id").asLong();
    }

    protected List<Map<String, Object>> auditRows() {
        return jdbc.queryForList("SELECT * FROM audit_log ORDER BY id");
    }
}
