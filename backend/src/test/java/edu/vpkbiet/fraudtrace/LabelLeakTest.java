package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.lang.reflect.Field;
import java.lang.reflect.RecordComponent;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.stream.Stream;
import edu.vpkbiet.fraudtrace.support.Fixtures;
import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

/**
 * Backend label-leak test (CLAUDE.md rule 5, FR14): ground truth (is_laundering, attempt
 * membership, typology) appears nowhere in the backend: not in the MySQL schema, not in any
 * entity or DTO, and not in any API response of a full investigator + admin session.
 */
class LabelLeakTest extends MockedAnalyticsTest {

    static boolean forbidden(String name) {
        String n = name.toLowerCase(Locale.ROOT);
        return n.contains("laundering") || n.contains("attempt") || n.contains("typology")
                || n.contains("ground_truth") || n.contains("groundtruth") || n.equals("is_fraud") || n.equals("label");
    }

    @Test
    void mysqlSchemaHasNoGroundTruthColumn() {
        List<String> columns = jdbc.queryForList("SELECT concat(table_name, '.', column_name) FROM information_schema.columns "
                + "WHERE table_schema = database()", String.class);
        assertThat(columns).hasSizeGreaterThan(50);
        assertThat(columns).noneMatch(c -> forbidden(c.substring(c.indexOf('.') + 1)));
    }

    @Test
    void noBackendClassHasAGroundTruthField() throws IOException, ClassNotFoundException {
        Path root = Path.of("target/classes");
        List<String> offenders = new ArrayList<>();
        int checked = 0;
        try (Stream<Path> files = Files.walk(root)) {
            for (Path f : files.filter(p -> p.toString().endsWith(".class")).toList()) {
                String name = root.relativize(f).toString().replace('/', '.').replace(".class", "");
                Class<?> c = Class.forName(name, false, getClass().getClassLoader());
                checked++;
                for (Field field : c.getDeclaredFields()) {
                    if (forbidden(field.getName())) {
                        offenders.add(name + "." + field.getName());
                    }
                }
                if (c.isRecord()) {
                    for (RecordComponent rc : c.getRecordComponents()) {
                        if (forbidden(rc.getName())) {
                            offenders.add(name + "." + rc.getName());
                        }
                    }
                }
            }
        }
        assertThat(checked).isGreaterThan(40);
        assertThat(offenders).isEmpty();
    }

    @Test
    void noApiResponseOfAFullSessionContainsGroundTruth() throws Exception {
        stubHappyAnalytics();
        stubGet("/transactions/search?bank=70&limit=50&offset=0", 200,
                "{\"total\":1,\"limit\":50,\"offset\":0,\"items\":[" + Fixtures.transaction(1001) + "]}");
        stubGet("/accounts/12-80ACE2/summary", 200, "{\"account_key\":\"12-80ACE2\",\"bank\":\"12\",\"account\":\"80ACE2\","
                + "\"bank_name\":null,\"entity_name\":null,\"first_seen\":\"2022-09-01T00:00\",\"last_seen\":\"2022-09-05T00:00\","
                + "\"in_count\":3,\"in_usd\":1500.0,\"out_count\":1,\"out_usd\":800.0,\"self_transfer_count\":0}");
        String inv = login("inv1");
        String admin = login("admin");
        long caseId = createCase(inv);
        long runId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of())).andReturn())
                .get("id").asLong();

        List<MockHttpServletRequestBuilder> calls = List.of(
                as(inv, HttpMethod.GET, "/api/auth/me"),
                as(inv, HttpMethod.GET, "/api/cases"),
                as(inv, HttpMethod.GET, "/api/cases/" + caseId),
                as(inv, HttpMethod.GET, "/api/transactions/search?bank=70"),
                as(inv, HttpMethod.GET, "/api/transactions/1001"),
                as(inv, HttpMethod.GET, "/api/accounts/12-80ACE2/summary"),
                as(inv, HttpMethod.GET, "/api/traces/" + runId),
                as(inv, HttpMethod.POST, "/api/traces/" + runId + "/risk"),
                as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces/sensitivity", Map.of()),
                as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/notes", Map.of("body", "note")),
                as(inv, HttpMethod.GET, "/api/cases/" + caseId + "/notes"),
                as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision", Map.of("outcome", "ESCALATE", "rationale", "r")),
                as(inv, HttpMethod.PATCH, "/api/cases/" + caseId, Map.of("status", "IN_REVIEW")),
                as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/reports", Map.of("traceRunId", runId)),
                as(inv, HttpMethod.GET, "/api/cases/" + caseId + "/reports"),
                as(inv, HttpMethod.GET, "/api/reports"),
                as(admin, HttpMethod.GET, "/api/admin/users"),
                as(admin, HttpMethod.GET, "/api/admin/audit?size=100"));
        for (MockHttpServletRequestBuilder call : calls) {
            MvcResult r = mvc.perform(call).andExpect(status().is2xxSuccessful()).andReturn();
            List<String> leaks = new ArrayList<>();
            collectForbiddenKeys(body(r), "$", leaks);
            assertThat(leaks).as(r.getRequest().getMethod() + " " + r.getRequest().getRequestURI()).isEmpty();
        }
    }

    private static void collectForbiddenKeys(JsonNode node, String path, List<String> leaks) {
        if (node.isObject()) {
            Iterator<Map.Entry<String, JsonNode>> it = node.fields();
            while (it.hasNext()) {
                Map.Entry<String, JsonNode> e = it.next();
                if (forbidden(e.getKey())) {
                    leaks.add(path + "." + e.getKey());
                }
                collectForbiddenKeys(e.getValue(), path + "." + e.getKey(), leaks);
            }
        } else if (node.isArray()) {
            for (int i = 0; i < node.size(); i++) {
                collectForbiddenKeys(node.get(i), path + "[" + i + "]", leaks);
            }
        } else if (node.isTextual() && node.asText().startsWith("{")) {
            try {                                     // audit details are JSON inside a string
                collectForbiddenKeys(new com.fasterxml.jackson.databind.ObjectMapper().readTree(node.asText()), path, leaks);
            } catch (IOException ignored) {
                // not JSON: plain text
            }
        }
    }
}
