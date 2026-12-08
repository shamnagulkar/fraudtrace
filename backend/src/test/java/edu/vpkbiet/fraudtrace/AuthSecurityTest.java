package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpMethod;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import javax.crypto.spec.SecretKeySpec;

/** TC1 (06 §1.3): wrong role -> 403 + ACCESS_DENIED audited; expired or tampered JWT -> 401. */
class AuthSecurityTest extends MockedAnalyticsTest {

    @Autowired
    JwtEncoder encoder;

    @Test
    void investigatorOnAdminEndpointIs403AndAuditedOnce() throws Exception {
        String inv = login("inv1");
        for (String url : List.of("/api/admin/users", "/api/admin/audit")) {
            mvc.perform(as(inv, HttpMethod.GET, url)).andExpect(status().isForbidden())
                    .andExpect(jsonPath("$.status").value(403))
                    .andExpect(jsonPath("$.path").value(url))
                    .andExpect(jsonPath("$.message").value("You do not have permission for this action"));
        }
        mvc.perform(as(inv, HttpMethod.POST, "/api/admin/users",
                        Map.of("username", "x1", "fullName", "X", "role", "ADMIN", "password", "long-enough-password")))
                .andExpect(status().isForbidden());
        List<Map<String, Object>> denied = auditRows().stream().filter(r -> "ACCESS_DENIED".equals(r.get("action"))).toList();
        assertThat(denied).hasSize(3);                         // exactly one row per denied request
        assertThat(denied).allSatisfy(r -> {
            assertThat(r.get("username")).isEqualTo("inv1");
            assertThat(r.get("success")).isEqualTo(false);
            assertThat(r.get("created_at")).isNotNull();
        });
        assertThat(denied.get(0).get("details_json").toString()).contains("/api/admin/users");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM users WHERE username = 'x1'", Integer.class)).isZero();
    }

    @Test
    void adminCanUseAdminEndpoints() throws Exception {
        String admin = login("admin");
        mvc.perform(as(admin, HttpMethod.GET, "/api/admin/users")).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].username").value("admin"))
                .andExpect(jsonPath("$[0].passwordHash").doesNotExist());
        mvc.perform(as(admin, HttpMethod.GET, "/api/admin/audit")).andExpect(status().isOk());
    }

    @Test
    void expiredTokenIs401() throws Exception {
        Instant past = Instant.now().minus(3, ChronoUnit.HOURS);
        String token = token(encoder, claims(2L, "inv1", past, past.plus(1, ChronoUnit.HOURS), "fraudtrace-backend"));
        expect401(token);
    }

    @Test
    void tamperedTokenIs401() throws Exception {
        // Take inv1's real token and change its payload to claim the admin's identity and role.
        String[] parts = login("inv1").split("\\.");
        String payload = new String(Base64.getUrlDecoder().decode(parts[1]), StandardCharsets.UTF_8)
                .replace("\"sub\":\"inv1\"", "\"sub\":\"admin\"").replace("INVESTIGATOR", "ADMIN");
        String forged = parts[0] + "." + Base64.getUrlEncoder().withoutPadding()
                .encodeToString(payload.getBytes(StandardCharsets.UTF_8)) + "." + parts[2];
        expect401(forged);
        mvc.perform(get("/api/admin/users").header("Authorization", "Bearer " + forged)).andExpect(status().isUnauthorized());
    }

    @Test
    void tokenSignedWithAnotherSecretIs401() throws Exception {
        JwtEncoder other = new NimbusJwtEncoder(new ImmutableSecret<>(new SecretKeySpec(
                "another-secret-another-secret-another-secret-0123".getBytes(StandardCharsets.UTF_8), "HmacSHA256")));
        Instant now = Instant.now();
        expect401(token(other, claims(1L, "admin", now, now.plus(1, ChronoUnit.HOURS), "fraudtrace-backend")));
    }

    @Test
    void unsignedOrWrongIssuerOrGarbageTokensAre401() throws Exception {
        String header = Base64.getUrlEncoder().withoutPadding().encodeToString("{\"alg\":\"none\"}".getBytes());
        String body = Base64.getUrlEncoder().withoutPadding().encodeToString(
                ("{\"sub\":\"admin\",\"uid\":1,\"role\":\"ADMIN\",\"exp\":" + (Instant.now().getEpochSecond() + 3600) + "}").getBytes());
        expect401(header + "." + body + ".");
        Instant now = Instant.now();
        expect401(token(encoder, claims(1L, "admin", now, now.plus(1, ChronoUnit.HOURS), "someone-else")));
        expect401("not-a-jwt");
        mvc.perform(get("/api/cases")).andExpect(status().isUnauthorized()).andExpect(jsonPath("$.status").value(401));
    }

    @Test
    void disabledUserIsLockedOutImmediately() throws Exception {
        String inv = login("inv2");
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases")).andExpect(status().isOk());
        String admin = login("admin");
        long id = jdbc.queryForObject("SELECT id FROM users WHERE username = 'inv2'", Long.class);
        mvc.perform(as(admin, HttpMethod.PATCH, "/api/admin/users/" + id, Map.of("active", false))).andExpect(status().isOk());
        expect401(inv);                                        // the old token stops working at once
        mvc.perform(as("x", HttpMethod.POST, "/api/auth/login",
                Map.of("username", "inv2", "password", PASSWORDS.get("inv2")))).andExpect(status().isUnauthorized());
        assertThat(auditRows()).extracting(r -> r.get("action"))
                .contains("USER_DISABLE", "LOGIN_FAILURE");
    }

    @Test
    void loginAuditsSuccessAndFailureWithOneGenericMessage() throws Exception {
        login("inv1");
        for (Map<String, String> bad : List.of(Map.of("username", "inv1", "password", "wrong-password"),
                Map.of("username", "nobody", "password", "wrong-password"))) {
            mvc.perform(as("x", HttpMethod.POST, "/api/auth/login", bad)).andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.message").value("Invalid username or password"));
        }
        assertThat(auditRows()).extracting(r -> r.get("action") + ":" + r.get("username") + ":" + r.get("success"))
                .containsExactly("LOGIN_SUCCESS:inv1:true", "LOGIN_FAILURE:inv1:false", "LOGIN_FAILURE:nobody:false");
    }

    @Test
    void adminCannotLockThemselvesOut() throws Exception {
        String admin = login("admin");
        mvc.perform(as(admin, HttpMethod.PATCH, "/api/admin/users/1", Map.of("active", false))).andExpect(status().isBadRequest());
        mvc.perform(as(admin, HttpMethod.PATCH, "/api/admin/users/1", Map.of("role", "INVESTIGATOR"))).andExpect(status().isBadRequest());
    }

    private void expect401(String token) throws Exception {
        mvc.perform(get("/api/cases").header("Authorization", "Bearer " + token))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.message").value("Login required: the token is missing, invalid or expired"));
    }

    private static JwtClaimsSet claims(long uid, String sub, Instant issued, Instant expires, String issuer) {
        return JwtClaimsSet.builder().issuer(issuer).subject(sub).issuedAt(issued).expiresAt(expires)
                .claim("uid", uid).claim("role", "ADMIN").build();
    }

    private static String token(JwtEncoder enc, JwtClaimsSet claims) {
        return enc.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims)).getTokenValue();
    }
}
