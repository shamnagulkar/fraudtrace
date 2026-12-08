package edu.vpkbiet.fraudtrace.config;

import jakarta.validation.constraints.NotBlank;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/** Every backend setting in one place (application.yml, prefix "fraudtrace"). */
@Validated
@ConfigurationProperties(prefix = "fraudtrace")
public record FraudtraceProperties(Jwt jwt, Analytics analytics, Cors cors, SeedUsers seedUsers,
                                   TraceBounds traceBounds, int pageSizeMax, int riskExplainBatch) {

    public record Jwt(@NotBlank String secret, long ttlMinutes, @NotBlank String issuer) { }

    public record Analytics(@NotBlank String url, @NotBlank String key, int connectTimeoutMs, int readTimeoutMs) { }

    public record Cors(String allowedOrigin) { }

    public record SeedUsers(String adminPassword, String inv1Password, String inv2Password) { }

    public record TraceBounds(double windowHoursMin, double windowHoursMax, int hopLimitMin, int hopLimitMax,
                              int maxAccountsMin, int maxAccountsMax) { }
}
