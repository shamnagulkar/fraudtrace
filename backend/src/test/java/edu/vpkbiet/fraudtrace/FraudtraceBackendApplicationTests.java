package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;

import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;

/** The application starts on the test database, Flyway V1 + V2 (message analysis, D52) are applied and the 3 demo users exist. */
class FraudtraceBackendApplicationTests extends MockedAnalyticsTest {

    @Test
    void contextLoadsWithSchemaAndDemoUsers() {
        assertThat(jdbc.queryForObject("SELECT max(version) FROM flyway_schema_history", String.class)).isEqualTo("2");
        assertThat(jdbc.queryForList("SELECT username, role FROM users ORDER BY id"))
                .extracting(m -> m.get("username") + ":" + m.get("role"))
                .containsExactly("admin:ADMIN", "inv1:INVESTIGATOR", "inv2:INVESTIGATOR");
        // passwords are BCrypt hashes with cost 10, never plain text
        assertThat(jdbc.queryForList("SELECT password_hash FROM users", String.class)).allMatch(h -> h.startsWith("$2a$10$"));
    }
}
