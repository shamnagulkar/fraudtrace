package edu.vpkbiet.fraudtrace.casefile;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.LinkedHashMap;
import java.util.Map;
import edu.vpkbiet.fraudtrace.analytics.AnalyticsClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Read-only lookups, passed through to the analytics service after validation (S3). */
@RestController
@RequestMapping("/api")
public class TransactionController {

    private final AnalyticsClient analytics;

    public TransactionController(AnalyticsClient analytics) {
        this.analytics = analytics;
    }

    @GetMapping("/transactions/search")
    public JsonNode search(@RequestParam(required = false) String bank, @RequestParam(required = false) String account,
                           @RequestParam(required = false) String fromTs, @RequestParam(required = false) String toTs,
                           @RequestParam(required = false) String minUsd, @RequestParam(required = false) String maxUsd,
                           @RequestParam(defaultValue = "50") int limit, @RequestParam(defaultValue = "0") int offset) {
        Map<String, String> filters = new LinkedHashMap<>();
        filters.put("bank", bank);
        filters.put("account", account);
        filters.put("from_ts", fromTs);
        filters.put("to_ts", toTs);
        filters.put("min_usd", minUsd);
        filters.put("max_usd", maxUsd);
        return analytics.search(filters, limit, offset).json();     // analytics checks the limits
    }

    @GetMapping("/transactions/{txId}")
    public JsonNode transaction(@PathVariable long txId) {
        return analytics.transaction(txId).json();
    }

    @GetMapping("/accounts/{key}/summary")
    public JsonNode account(@PathVariable String key) {
        return analytics.accountSummary(key).json();
    }
}
