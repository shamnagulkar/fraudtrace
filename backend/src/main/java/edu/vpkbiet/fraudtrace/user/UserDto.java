package edu.vpkbiet.fraudtrace.user;

import java.time.Instant;

/** What the API shows about a user. There is no password hash here, by design. */
public record UserDto(Long id, String username, String fullName, Role role, boolean active, Instant createdAt) {

    public static UserDto of(User u) {
        return new UserDto(u.getId(), u.getUsername(), u.getFullName(), u.getRole(), u.isActive(), u.getCreatedAt());
    }
}
