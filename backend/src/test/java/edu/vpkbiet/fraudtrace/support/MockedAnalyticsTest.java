package edu.vpkbiet.fraudtrace.support;

import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/** Tests whose analytics service is WireMock (06 §1.3: "the analytics client is mocked with WireMock"). */
public abstract class MockedAnalyticsTest extends IntegrationTest {

    @DynamicPropertySource
    static void analyticsUrl(DynamicPropertyRegistry registry) {
        registry.add("fraudtrace.analytics.url", ANALYTICS::baseUrl);
    }
}
