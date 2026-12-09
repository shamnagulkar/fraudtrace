package edu.vpkbiet.fraudtrace.config;

import java.sql.Connection;
import java.sql.SQLException;
import org.springframework.boot.autoconfigure.flyway.FlywayMigrationStrategy;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;

/**
 * Only in the "e2e" profile (Playwright): start every run from an empty TEST database, so the
 * end-to-end test never sees or changes the demo data. Refuses any database not named *_test.
 */
@Configuration
@Profile("e2e")
public class E2eDatabaseConfig {

    @Bean
    FlywayMigrationStrategy cleanTestDatabaseThenMigrate() {
        return flyway -> {
            String database;
            try (Connection c = flyway.getConfiguration().getDataSource().getConnection()) {
                database = c.getCatalog();
            } catch (SQLException e) {
                throw new IllegalStateException(e);
            }
            if (database == null || !database.endsWith("_test")) {
                throw new IllegalStateException("e2e profile refuses to wipe a non-test database: " + database);
            }
            flyway.clean();
            flyway.migrate();
        };
    }
}
