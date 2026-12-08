package edu.vpkbiet.fraudtrace.user;

import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.stereotype.Component;

/** Turns user ids into usernames for API responses (there are only a handful of users). */
@Component
public class UserDirectory {

    private final UserRepository users;

    public UserDirectory(UserRepository users) {
        this.users = users;
    }

    public Map<Long, String> usernames() {
        return users.findAll().stream().collect(Collectors.toMap(User::getId, User::getUsername));
    }
}
