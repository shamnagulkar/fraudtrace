package edu.vpkbiet.fraudtrace.analytics;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.StreamUtils;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.util.UriBuilder;

/**
 * The backend's only door to the analytics service (02 §4).
 * - Every request carries the X-Internal-Key header (secret from .env).
 * - Every response is checked by ResponseValidator before anyone uses it.
 * - Service down -> 503 with a clear message; contract broken -> 502; analytics 404/422 -> same status
 *   with the analytics message (e.g. "transaction not found", "self-transfer").
 */
@Component
public class AnalyticsClient {

    static final String KEY_HEADER = "X-Internal-Key";

    private final RestClient http;
    private final ObjectMapper json;
    private final String baseUrl;

    public AnalyticsClient(FraudtraceProperties props, ObjectMapper json) {
        FraudtraceProperties.Analytics cfg = props.analytics();
        // HTTP/1.1: the JDK client otherwise tries an HTTP/2 upgrade ("h2c"), and uvicorn then loses
        // the request body (found by the smoke test against the real service; WireMock accepts both).
        HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1)
                .connectTimeout(Duration.ofMillis(cfg.connectTimeoutMs())).build();
        JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(client);
        factory.setReadTimeout(Duration.ofMillis(cfg.readTimeoutMs()));
        this.http = RestClient.builder()
                .baseUrl(cfg.url())
                .requestFactory(factory)
                .defaultHeader(KEY_HEADER, cfg.key())
                .defaultHeader(HttpHeaders.ACCEPT, MediaType.APPLICATION_JSON_VALUE)
                .build();
        this.json = json;
        this.baseUrl = cfg.url();
    }

    public AnalyticsResponse health() {
        return validated(get(u -> u.path("/health").build()), ResponseValidator::health);
    }

    public AnalyticsResponse transaction(long txId) {
        return validated(get(u -> u.path("/transactions/{id}").build(txId)), n -> ResponseValidator.transaction(n, "transaction"));
    }

    public AnalyticsResponse search(Map<String, String> filters, int limit, int offset) {
        return validated(get(u -> {
            u.path("/transactions/search");
            filters.forEach((k, v) -> {
                if (v != null && !v.isBlank()) {
                    u.queryParam(k, v);
                }
            });
            return u.queryParam("limit", limit).queryParam("offset", offset).build();
        }), ResponseValidator::transactionPage);
    }

    public AnalyticsResponse accountSummary(String accountKey) {
        return validated(get(u -> u.path("/accounts/{key}/summary").build(accountKey)), ResponseValidator::accountSummary);
    }

    /** POST /trace. params uses the analytics field names (source_tx_id, method, window_hours, ...). */
    public AnalyticsResponse trace(Map<String, Object> params) {
        long source = ((Number) params.get("source_tx_id")).longValue();
        String method = (String) params.get("method");
        return validated(post("/trace", params), n -> ResponseValidator.traceResult(n, source, method, "trace"));
    }

    public AnalyticsResponse sensitivity(Map<String, Object> params) {
        long source = ((Number) params.get("source_tx_id")).longValue();
        return validated(post("/trace/sensitivity", params), n -> ResponseValidator.sensitivity(n, source));
    }

    public AnalyticsResponse riskExplain(List<Long> txIds) {
        return validated(post("/risk/explain", Map.of("tx_ids", txIds)), ResponseValidator::riskExplain);
    }

    /** Optional O1: cues, identifiers and a spam-likelihood score for one pasted message. Only the text is sent. */
    public AnalyticsResponse analyzeMessage(String text) {
        return validated(post("/message/analyze", Map.of("text", text)), ResponseValidator::messageAnalysis);
    }

    // ------------------------------------------------------------------ plumbing
    private record Reply(HttpStatusCode status, String body) { }

    private Reply get(java.util.function.Function<UriBuilder, java.net.URI> uri) {
        return call(() -> http.get().uri(uri).exchange((req, res) -> read(res)));
    }

    private Reply post(String path, Object body) {
        return call(() -> http.post().uri(path).contentType(MediaType.APPLICATION_JSON).body(body)
                .exchange((req, res) -> read(res)));
    }

    private static Reply read(org.springframework.http.client.ClientHttpResponse res) throws java.io.IOException {
        return new Reply(res.getStatusCode(), StreamUtils.copyToString(res.getBody(), StandardCharsets.UTF_8));
    }

    private Reply call(java.util.function.Supplier<Reply> request) {
        try {
            return request.get();
        } catch (ResourceAccessException e) {          // connection refused, timeout, ...
            throw new AnalyticsUnavailableException(baseUrl);
        }
    }

    private AnalyticsResponse validated(Reply reply, Consumer<JsonNode> contract) {
        int status = reply.status().value();
        if (status != 200) {
            throw upstreamError(status, reply.body());
        }
        JsonNode node;
        try {
            node = json.readTree(reply.body());
        } catch (JsonProcessingException e) {
            throw new AnalyticsContractException("the body is not JSON");
        }
        if (node == null || node.isMissingNode()) {
            throw new AnalyticsContractException("the body is empty");
        }
        ResponseValidator.noGroundTruth(node, "response");
        contract.accept(node);
        return new AnalyticsResponse(node, reply.body());
    }

    /** Maps an analytics error to what the user should see. */
    private ApiException upstreamError(int status, String body) {
        String message = messageOf(body);
        return switch (status) {
            case 404 -> new ApiException(HttpStatus.NOT_FOUND, message != null ? message : "Not found in the dataset");
            case 422 -> new ApiException(HttpStatus.UNPROCESSABLE_ENTITY, message != null ? message : "Request cannot be processed");
            case 400 -> new ApiException(HttpStatus.BAD_REQUEST, message != null ? message : "Invalid request");
            case 401 -> new ApiException(HttpStatus.BAD_GATEWAY,
                    "The analytics service rejected the backend's internal key: check ANALYTICS_INTERNAL_KEY in .env");
            case 503 -> new ApiException(HttpStatus.SERVICE_UNAVAILABLE,
                    message != null ? message : "The analytics service is not ready");
            default -> new ApiException(HttpStatus.BAD_GATEWAY, "The analytics service failed (HTTP " + status + ")");
        };
    }

    /** The "message" of an analytics ApiError body, if it has one (it never contains secrets). */
    private String messageOf(String body) {
        try {
            JsonNode n = json.readTree(body);
            return n != null && n.path("message").isTextual() ? n.get("message").asText() : null;
        } catch (JsonProcessingException e) {
            return null;
        }
    }
}
