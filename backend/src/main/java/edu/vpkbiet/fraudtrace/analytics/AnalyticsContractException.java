package edu.vpkbiet.fraudtrace.analytics;

import edu.vpkbiet.fraudtrace.common.ApiException;
import org.springframework.http.HttpStatus;

/** The analytics service answered, but the answer broke the contract (02 §6/§7): HTTP 502, nothing stored. */
public class AnalyticsContractException extends ApiException {

    public AnalyticsContractException(String problem) {
        super(HttpStatus.BAD_GATEWAY, "The analytics service returned an invalid response: " + problem);
    }
}
