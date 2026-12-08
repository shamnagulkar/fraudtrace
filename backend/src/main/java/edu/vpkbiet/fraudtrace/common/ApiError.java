package edu.vpkbiet.fraudtrace.common;

/** The one error shape of the whole system (02 §5), shared with the analytics API. */
public record ApiError(String timestamp, int status, String error, String message, String path) { }
