package edu.vpkbiet.fraudtrace.seed;

import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import edu.vpkbiet.fraudtrace.user.Role;
import edu.vpkbiet.fraudtrace.user.User;
import edu.vpkbiet.fraudtrace.user.UserRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/**
 * Creates the three demo users (02 §3) at start-up if they do not exist yet. Passwords come only
 * from .env (SEED_*_PASSWORD) and are never logged. An existing user is never changed.
 */
@Component
public class UserSeeder implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(UserSeeder.class);

    private final UserRepository users;
    private final PasswordEncoder encoder;
    private final FraudtraceProperties.SeedUsers passwords;

    public UserSeeder(UserRepository users, PasswordEncoder encoder, FraudtraceProperties props) {
        this.users = users;
        this.encoder = encoder;
        this.passwords = props.seedUsers();
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        seed("admin", "Administrator", Role.ADMIN, passwords.adminPassword());
        seed("inv1", "Investigator One", Role.INVESTIGATOR, passwords.inv1Password());
        seed("inv2", "Investigator Two", Role.INVESTIGATOR, passwords.inv2Password());
    }

    private void seed(String username, String fullName, Role role, String password) {
        if (users.findByUsername(username).isPresent()) {
            return;
        }
        if (password == null || password.isBlank()) {
            log.warn("Not creating user '{}': its SEED_*_PASSWORD is not set in .env", username);
            return;
        }
        users.save(new User(username, encoder.encode(password), fullName, role));
        log.info("Created demo user '{}' ({})", username, role);
    }
}
