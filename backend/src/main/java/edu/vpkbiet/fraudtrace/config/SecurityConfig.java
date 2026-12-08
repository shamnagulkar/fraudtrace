package edu.vpkbiet.fraudtrace.config;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import java.util.List;
import java.util.Map;
import javax.crypto.SecretKey;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.auth.JwtService;
import edu.vpkbiet.fraudtrace.common.ErrorResponses;
import edu.vpkbiet.fraudtrace.user.User;
import edu.vpkbiet.fraudtrace.user.UserRepository;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.Customizer;
import org.springframework.security.authentication.DisabledException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtValidators;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.oauth2.server.resource.web.DefaultBearerTokenResolver;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.AccessDeniedHandler;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

/**
 * Stateless JWT security (02 §7).
 * - POST /api/auth/login is open; everything else under /api needs a valid Bearer token.
 * - /api/admin/** needs role ADMIN (and the admin controllers repeat it with @PreAuthorize).
 * - No token / bad signature / expired / disabled user -> 401. Wrong role -> 403 + ACCESS_DENIED audit row.
 */
@Configuration
@EnableMethodSecurity
public class SecurityConfig {

    @Bean
    PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder(10);
    }

    @Bean
    SecretKey jwtKey(FraudtraceProperties props) {
        return JwtService.key(props.jwt().secret());
    }

    @Bean
    JwtEncoder jwtEncoder(SecretKey key) {
        return new NimbusJwtEncoder(new ImmutableSecret<>(key));
    }

    @Bean
    JwtDecoder jwtDecoder(SecretKey key, FraudtraceProperties props) {
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
        // checks the signature (in the decoder), expiry (60 s clock skew) and our issuer
        decoder.setJwtValidator(new DelegatingOAuth2TokenValidator<>(
                JwtValidators.createDefaultWithIssuer(props.jwt().issuer())));
        return decoder;
    }

    @Bean
    SecurityFilterChain filterChain(HttpSecurity http, UserRepository users, AuditService audit, ObjectMapper json)
            throws Exception {
        AuthenticationEntryPoint unauthorized = (request, response, e) -> ErrorResponses.write(response, json,
                HttpStatus.UNAUTHORIZED, "Login required: the token is missing, invalid or expired",
                request.getRequestURI());
        AccessDeniedHandler denied = (request, response, e) -> {
            CurrentUser me = currentUser();
            audit.record(me, AuditAction.ACCESS_DENIED, "ENDPOINT", null,
                    Map.of("method", request.getMethod(), "path", request.getRequestURI()), false);
            ErrorResponses.write(response, json, HttpStatus.FORBIDDEN,
                    "You do not have permission for this action", request.getRequestURI());
        };
        // Login ignores any Bearer header: a browser that still holds an old or expired token must
        // still be able to log in (otherwise the token filter would answer 401 before login runs).
        DefaultBearerTokenResolver bearer = new DefaultBearerTokenResolver();
        http.csrf(c -> c.disable())                 // no cookies: a Bearer token cannot be sent cross-site
                .cors(Customizer.withDefaults())          // uses the corsConfigurationSource bean below
                .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(a -> a
                        .requestMatchers(HttpMethod.POST, "/api/auth/login").permitAll()
                        .requestMatchers("/error").permitAll()
                        .requestMatchers("/api/admin/**").hasRole("ADMIN")
                        .anyRequest().authenticated())
                .oauth2ResourceServer(o -> o
                        .bearerTokenResolver(request -> isLogin(request) ? null : bearer.resolve(request))
                        .jwt(j -> j.jwtAuthenticationConverter(jwt -> {
                            // The token says who you are; MySQL says whether you are still
                            // active and what your role is NOW (a disabled user is locked out at once).
                            Number uid = jwt.getClaim("uid");
                            User user = uid == null ? null : users.findById(uid.longValue()).orElse(null);
                            if (user == null || !user.isActive() || !user.getUsername().equals(jwt.getSubject())) {
                                throw new DisabledException("user unknown or disabled");
                            }
                            CurrentUser principal = new CurrentUser(user.getId(), user.getUsername(), user.getRole());
                            return new UsernamePasswordAuthenticationToken(principal, jwt,
                                    List.of(new SimpleGrantedAuthority("ROLE_" + user.getRole().name())));
                        }))
                        .authenticationEntryPoint(unauthorized)
                        .accessDeniedHandler(denied))
                .exceptionHandling(e -> e.authenticationEntryPoint(unauthorized).accessDeniedHandler(denied));
        return http.build();
    }

    @Bean
    CorsConfigurationSource corsConfigurationSource(FraudtraceProperties props) {
        CorsConfiguration config = new CorsConfiguration();
        config.setAllowedOrigins(List.of(props.cors().allowedOrigin()));
        config.setAllowedMethods(List.of("GET", "POST", "PATCH", "OPTIONS"));
        config.setAllowedHeaders(List.of("Authorization", "Content-Type"));
        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/api/**", config);
        return source;
    }

    private static boolean isLogin(jakarta.servlet.http.HttpServletRequest request) {
        return "POST".equals(request.getMethod()) && "/api/auth/login".equals(request.getRequestURI());
    }

    private static CurrentUser currentUser() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        return auth != null && auth.getPrincipal() instanceof CurrentUser u ? u : null;
    }
}
