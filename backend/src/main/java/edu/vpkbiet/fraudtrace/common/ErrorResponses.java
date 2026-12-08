package edu.vpkbiet.fraudtrace.common;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Instant;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;

/** Builds and writes ApiError bodies, also from security filters (before any controller runs). */
public final class ErrorResponses {

    private ErrorResponses() { }

    public static ApiError of(HttpStatus status, String message, String path) {
        return new ApiError(Instant.now().toString(), status.value(), status.getReasonPhrase(), message, path);
    }

    public static void write(HttpServletResponse response, ObjectMapper json, HttpStatus status, String message,
                             String path) throws IOException {
        response.setStatus(status.value());
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        json.writeValue(response.getOutputStream(), of(status, message, path));
    }
}
