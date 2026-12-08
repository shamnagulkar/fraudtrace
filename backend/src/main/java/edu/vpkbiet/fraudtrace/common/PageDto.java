package edu.vpkbiet.fraudtrace.common;

import java.util.List;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;

/** A stable page shape for the frontend (Spring's own Page JSON is not a fixed contract). */
public record PageDto<T>(List<T> items, int page, int size, long total) {

    public static <T> PageDto<T> of(Page<T> p) {
        return new PageDto<>(p.getContent(), p.getNumber(), p.getSize(), p.getTotalElements());
    }

    public static PageRequest request(int page, int size, int maxSize) {
        if (page < 0 || size < 1 || size > maxSize) {
            throw ApiException.badRequest("page must be >= 0 and size between 1 and " + maxSize);
        }
        return PageRequest.of(page, size);
    }
}
