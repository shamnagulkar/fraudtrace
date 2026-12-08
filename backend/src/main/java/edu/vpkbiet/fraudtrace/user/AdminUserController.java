package edu.vpkbiet.fraudtrace.user;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** User administration (ADMIN only: checked by the URL rule AND by @PreAuthorize). */
@RestController
@RequestMapping("/api/admin/users")
@PreAuthorize("hasRole('ADMIN')")
public class AdminUserController {

    public record CreateUserRequest(
            @NotBlank @Pattern(regexp = "[a-z0-9_.-]{3,50}", message = "3-50 characters: a-z 0-9 _ . -") String username,
            @NotBlank @Size(max = 100) String fullName,
            @NotNull Role role,
            @NotBlank @Size(min = 12, max = 72, message = "must be 12-72 characters") String password) { }

    /** Every field is optional: a missing field means "leave unchanged". */
    public record UpdateUserRequest(@Size(min = 1, max = 100) String fullName, Role role, Boolean active,
                                    @Size(min = 12, max = 72, message = "must be 12-72 characters") String password) { }

    private final UserRepository users;
    private final PasswordEncoder encoder;
    private final AuditService audit;

    public AdminUserController(UserRepository users, PasswordEncoder encoder, AuditService audit) {
        this.users = users;
        this.encoder = encoder;
        this.audit = audit;
    }

    @GetMapping
    public List<UserDto> list() {
        return users.findAllByOrderByIdAsc().stream().map(UserDto::of).toList();
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    public UserDto create(@Valid @RequestBody CreateUserRequest body, @AuthenticationPrincipal CurrentUser me) {
        if (users.findByUsername(body.username()).isPresent()) {
            throw new ApiException(HttpStatus.CONFLICT, "Username '" + body.username() + "' already exists");
        }
        User user = users.save(new User(body.username(), encoder.encode(body.password()), body.fullName(), body.role()));
        audit.record(me, AuditAction.USER_CREATE, "USER", user.getId(),
                Map.of("username", user.getUsername(), "role", user.getRole().name()), true);
        return UserDto.of(user);
    }

    @PatchMapping("/{id}")
    @Transactional
    public UserDto update(@PathVariable long id, @Valid @RequestBody UpdateUserRequest body,
                          @AuthenticationPrincipal CurrentUser me) {
        User user = users.findById(id).orElseThrow(() -> ApiException.notFound("User " + id));
        boolean self = user.getId().equals(me.id());
        if (self && (Boolean.FALSE.equals(body.active()) || (body.role() != null && body.role() != Role.ADMIN))) {
            // stops the last admin from locking everyone out
            throw ApiException.badRequest("You cannot disable your own account or remove your own ADMIN role");
        }
        Map<String, Object> changed = new LinkedHashMap<>();
        if (body.fullName() != null && !body.fullName().equals(user.getFullName())) {
            user.setFullName(body.fullName());
            changed.put("fullName", body.fullName());
        }
        if (body.role() != null && body.role() != user.getRole()) {
            user.setRole(body.role());
            changed.put("role", body.role().name());
        }
        if (body.password() != null) {
            user.setPasswordHash(encoder.encode(body.password()));
            changed.put("password", "changed");           // never the value
        }
        AuditAction action = AuditAction.USER_UPDATE;
        if (body.active() != null && body.active() != user.isActive()) {
            user.setActive(body.active());
            changed.put("active", body.active());
            action = body.active() ? AuditAction.USER_ENABLE : AuditAction.USER_DISABLE;
        }
        // One PATCH = one action = one audit row (TC17).
        audit.record(me, action, "USER", user.getId(), changed, true);
        return UserDto.of(user);
    }
}
