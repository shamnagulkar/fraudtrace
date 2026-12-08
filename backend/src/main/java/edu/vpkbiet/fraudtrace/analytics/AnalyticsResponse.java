package edu.vpkbiet.fraudtrace.analytics;

import com.fasterxml.jackson.databind.JsonNode;

/** A validated analytics response: the parsed tree and the exact text received (stored as evidence). */
public record AnalyticsResponse(JsonNode json, String raw) { }
