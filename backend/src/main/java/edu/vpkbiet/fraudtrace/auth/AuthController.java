package edu.vpkbiet.fraudtrace.auth;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.time.Instant;
import java.util.Map;
import java.util.Optional;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.common.ApiException;
import edu.vpkbiet.fraudtrace.user.User;
import edu.vpkbiet.fraudtrace.user.UserDto;
import edu.vpkbiet.fraudtrace.user.UserRepository;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/auth")
public class AuthController {

    public record LoginRequest(@NotBlank @Size(max = 100) String username, @NotBlank @Size(max = 200) String password) { }

    public record LoginResponse(String token, Instant expiresAt, UserDto user) { }

    private final UserRepository users;
    private final PasswordEncoder encoder;
    private final JwtService jwt;
    private final AuditService audit;
    private final String dummyHash;

    public AuthController(UserRepository users, PasswordEncoder encoder, JwtService jwt, AuditService audit) {
        this.users = users;
        this.encoder = encoder;
        this.jwt = jwt;
        this.audit = audit;
        // Used when the username does not exist, so a wrong username takes as long as a wrong
        // password (an attacker cannot find valid usernames by timing the response).
        this.dummyHash = encoder.encode("not-a-real-password-" + System.nanoTime());
    }

    @PostMapping("/login")
    public LoginResponse login(@Valid @RequestBody LoginRequest body) {
        Optional<User> found = users.findByUsername(body.username());
        boolean passwordOk = encoder.matches(body.password(), found.map(User::getPasswordHash).orElse(dummyHash));
        if (found.isEmpty() || !passwordOk || !found.get().isActive()) {
            String reason = found.isEmpty() ? "UNKNOWN_USER" : !passwordOk ? "BAD_PASSWORD" : "USER_DISABLED";
            audit.record(found.map(User::getId).orElse(null), body.username(), AuditAction.LOGIN_FAILURE,
                    "USER", found.map(User::getId).orElse(null), Map.of("reason", reason), false);
            // One message for every reason: the caller does not learn which part was wrong.
            throw new ApiException(HttpStatus.UNAUTHORIZED, "Invalid username or password");
        }
        User user = found.get();
        JwtService.IssuedToken token = jwt.issue(user);
        audit.record(user.getId(), user.getUsername(), AuditAction.LOGIN_SUCCESS, "USER", user.getId(), null, true);
        return new LoginResponse(token.token(), token.expiresAt(), UserDto.of(user));
    }

    @GetMapping("/me")
    public UserDto me(@AuthenticationPrincipal CurrentUser me) {
        return users.findById(me.id()).map(UserDto::of).orElseThrow(() -> ApiException.notFound("User"));
    }
}
