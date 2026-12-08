package edu.vpkbiet.fraudtrace.support;

import org.springframework.boot.autoconfigure.flyway.FlywayMigrationStrategy;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;

/** Tests start from an empty schema: Flyway drops everything in the TEST database and migrates again. */
@TestConfiguration
public class TestDatabaseConfig {

    @Bean
    FlywayMigrationStrategy cleanThenMigrate() {
        return flyway -> {
            String database;
            try (java.sql.Connection c = flyway.getConfiguration().getDataSource().getConnection()) {
                database = c.getCatalog();
            } catch (java.sql.SQLException e) {
                throw new IllegalStateException(e);
            }
            if (database == null || !database.endsWith("_test")) {
                // never wipe a real database by mistake
                throw new IllegalStateException("Refusing to clean a non-test database: " + database);
            }
            flyway.clean();
            flyway.migrate();
        };
    }
}
