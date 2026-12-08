package edu.vpkbiet.fraudtrace.auth;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import edu.vpkbiet.fraudtrace.config.FraudtraceProperties;
import edu.vpkbiet.fraudtrace.user.User;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.stereotype.Service;

/** Issues HS256 tokens: sub = username, uid = user id, role, expiry after ttl-minutes. */
@Service
public class JwtService {

    public record IssuedToken(String token, Instant expiresAt) { }

    private final JwtEncoder encoder;
    private final FraudtraceProperties.Jwt settings;

    public JwtService(JwtEncoder encoder, FraudtraceProperties props) {
        this.encoder = encoder;
        this.settings = props.jwt();
    }

    /** The signing key. The secret comes from .env (openssl rand -hex 32 = 64 bytes). */
    public static SecretKey key(String secret) {
        byte[] bytes = secret.getBytes(StandardCharsets.UTF_8);
        if (bytes.length < 32) {
            throw new IllegalStateException("JWT_SECRET must be at least 32 bytes (use: openssl rand -hex 32)");
        }
        return new SecretKeySpec(bytes, "HmacSHA256");
    }

    public IssuedToken issue(User user) {
        Instant now = Instant.now().truncatedTo(ChronoUnit.SECONDS);
        Instant expires = now.plus(settings.ttlMinutes(), ChronoUnit.MINUTES);
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer(settings.issuer())
                .subject(user.getUsername())
                .issuedAt(now)
                .expiresAt(expires)
                .claim("uid", user.getId())
                .claim("role", user.getRole().name())
                .build();
        String token = encoder.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims))
                .getTokenValue();
        return new IssuedToken(token, expires);
    }
}
