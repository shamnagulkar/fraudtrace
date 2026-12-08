package edu.vpkbiet.fraudtrace.trace;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.Map;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class TraceController {

    private final TraceService service;

    public TraceController(TraceService service) {
        this.service = service;
    }

    @PostMapping("/cases/{id}/traces")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> trace(@PathVariable long id, @RequestBody(required = false) TraceService.TraceRequest body,
                                     @AuthenticationPrincipal CurrentUser me) {
        return service.dto(service.trace(id, body == null ? empty() : body, me));
    }

    @PostMapping("/cases/{id}/traces/sensitivity")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> sensitivity(@PathVariable long id,
                                           @RequestBody(required = false) TraceService.TraceRequest body,
                                           @AuthenticationPrincipal CurrentUser me) {
        return service.sensitivity(id, body == null ? empty() : body, me);
    }

    @GetMapping("/traces/{traceId}")
    public Map<String, Object> get(@PathVariable long traceId) {
        return service.dto(service.require(traceId));
    }

    @PostMapping("/traces/{traceId}/risk")
    public JsonNode risk(@PathVariable long traceId) {
        return service.risk(traceId);
    }

    private static TraceService.TraceRequest empty() {
        return new TraceService.TraceRequest(null, null, null, null, null, null);
    }
}
