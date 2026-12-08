package edu.vpkbiet.fraudtrace;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

/** Entry point of the FraudTrace backend (M6): auth, cases, trace runs, notes, decisions, audit. */
@SpringBootApplication
@ConfigurationPropertiesScan
public class FraudtraceBackendApplication {

    public static void main(String[] args) {
        SpringApplication.run(FraudtraceBackendApplication.class, args);
    }
}
