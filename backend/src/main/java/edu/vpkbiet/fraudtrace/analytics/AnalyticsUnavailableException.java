package edu.vpkbiet.fraudtrace.analytics;

import edu.vpkbiet.fraudtrace.common.ApiException;
import org.springframework.http.HttpStatus;

/** The analytics service did not answer (not started, crashed, or too slow): HTTP 503. */
public class AnalyticsUnavailableException extends ApiException {

    public AnalyticsUnavailableException(String url) {
        super(HttpStatus.SERVICE_UNAVAILABLE, "The analytics service is not reachable at " + url
                + ". Start it with 'make run-analytics' and try again.");
    }
}
