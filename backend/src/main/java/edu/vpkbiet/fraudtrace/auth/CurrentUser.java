package edu.vpkbiet.fraudtrace.auth;

import edu.vpkbiet.fraudtrace.user.Role;

/** The logged-in user, as Spring Security's principal (loaded from MySQL on each request). */
public record CurrentUser(Long id, String username, Role role) { }
