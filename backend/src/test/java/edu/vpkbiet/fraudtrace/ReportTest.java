package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import edu.vpkbiet.fraudtrace.report.ReportService;
import edu.vpkbiet.fraudtrace.support.MockedAnalyticsTest;
import org.junit.jupiter.api.Test;
import org.openpdf.text.pdf.PdfReader;
import org.openpdf.text.pdf.parser.PdfTextExtractor;
import org.springframework.http.HttpMethod;
import org.springframework.test.web.servlet.MvcResult;

/**
 * M8 report PDF (02 §8). TC4/TC16 (06 §1.3): with no message the report says NOT AVAILABLE; before
 * a decision it says NOT REVIEWED; there is no guilt wording. Also: all 12 sections in order, the
 * SHA-256 is stored and checked on download, one audit row, graceful when analytics is down.
 */
class ReportTest extends MockedAnalyticsTest {

    private static final List<String> SECTIONS = List.of("1. Report", "2. Reported transaction",
            "3. Parameters and assumptions", "4. Summary amounts", "5. Sensitivity across the three allocation methods",
            "6. Accounts", "7. Traced transactions", "8. Patterns (leads, not proof)",
            "9. Victim-supplied message evidence", "10. Investigator notes and decision", "11. Limitations", "12. Versions");
    /** TC16: words that state or imply guilt, and ground-truth label names (CLAUDE.md rule 5). */
    private static final Pattern FORBIDDEN = Pattern.compile(
            "fraudster|guilt|criminal|culprit|launderer|convict|is_laundering|typology|attempt_id|ground.?truth",
            Pattern.CASE_INSENSITIVE);

    private long caseId;
    private long runId;
    private String inv;

    private void caseWithTrace() throws Exception {
        stubHappyAnalytics();
        inv = login("inv1");
        caseId = createCase(inv);
        runId = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces", Map.of()))
                .andExpect(status().isCreated()).andReturn()).get("id").asLong();
    }

    private JsonNode generate() throws Exception {
        return body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/reports", Map.of("traceRunId", runId)))
                .andExpect(status().isCreated()).andReturn());
    }

    private byte[] download(long reportId) throws Exception {
        MvcResult r = mvc.perform(as(inv, HttpMethod.GET, "/api/reports/" + reportId + "/download"))
                .andExpect(status().isOk()).andExpect(header().string("Content-Type", "application/pdf")).andReturn();
        return r.getResponse().getContentAsByteArray();
    }

    /** Report text with all whitespace removed: the PDF text extractor joins table cells unevenly. */
    static String text(byte[] pdf) throws Exception {
        return rawText(pdf).replaceAll("\\s+", "");
    }

    static String flat(String s) {
        return s.replaceAll("\\s+", "");
    }

    static String rawText(byte[] pdf) throws Exception {
        try (PdfReader reader = new PdfReader(pdf)) {
            PdfTextExtractor ex = new PdfTextExtractor(reader);
            StringBuilder sb = new StringBuilder();
            for (int i = 1; i <= reader.getNumberOfPages(); i++) {
                sb.append(ex.getTextFromPage(i)).append('\n');
            }
            return sb.toString();
        }
    }

    @Test
    void tc4ReportBeforeDecisionIsNotReviewedAndMissingMessageIsNotAvailable() throws Exception {
        caseWithTrace();
        JsonNode rep = generate();
        assertThat(rep.get("reviewed").asBoolean()).isFalse();
        assertThat(rep.get("traceRunId").asLong()).isEqualTo(runId);
        assertThat(rep.get("method").asText()).isEqualTo("PROPORTIONAL");
        assertThat(rep.get("generatedBy").asText()).isEqualTo("inv1");
        String text = text(download(rep.get("id").asLong()));

        assertThat(text).contains(flat("NOT REVIEWED - no investigator decision has been recorded"));
        assertThat(text).contains(flat("NOT AVAILABLE - no message supplied by the victim is attached to this case"));
        assertThat(text).contains(flat("Message checker NOT AVAILABLE"));
        // all sections, in the order of 02 §8
        int at = -1;
        for (String s : SECTIONS) {
            int i = text.indexOf(flat(s), at + 1);
            assertThat(i).as("section '%s' after position %d", s, at).isGreaterThan(at);
            at = i;
        }
        // evidence content: amounts, conservation, accounts, transactions with risk and reason, pattern, limitations
        assertThat(text).contains(flat("Conservation check PASS"), flat("1,000.00"), flat("15-B"), flat("1002"), flat("0.900"), flat("First ever payment from this account to this payee."), flat("Rapid pass through"), flat("1001, 1002"), flat("Detected patterns are leads, not proof"), flat("Amount paid 1,000.00 US Dollar"), flat("data-test"), flat("risk-B-test"), flat("Fund-flow diagram"));
        assertThat(text).contains(flat("No sensitivity run with the same parameters exists"));
    }

    @Test
    void reportAfterDecisionIsReviewedAndShowsDecisionAndNotes() throws Exception {
        caseWithTrace();
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/notes", Map.of("body", "Called the receiving bank.")))
                .andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "ESCALATE", "rationale", "Funds moved on within hours.", "traceRunId", runId)))
                .andExpect(status().isCreated());
        JsonNode rep = generate();
        assertThat(rep.get("reviewed").asBoolean()).isTrue();
        String text = text(download(rep.get("id").asLong()));
        assertThat(text).doesNotContain(flat("NOT REVIEWED"));
        assertThat(text).contains(flat("Current decision Escalate"), flat("Funds moved on within hours."), flat("(this report)"), flat("Called the receiving bank."));
        assertThat(jdbc.queryForObject("SELECT reviewed FROM reports", Boolean.class)).isTrue();
    }

    @Test
    void tc16NoGuiltWordingAndNoLabelsInAnyReport() throws Exception {
        caseWithTrace();
        List<String> texts = new ArrayList<>();
        texts.add(rawText(download(generate().get("id").asLong())));
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces/sensitivity", Map.of()))
                .andExpect(status().isCreated());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/decision",
                Map.of("outcome", "NO_FURTHER_ACTION", "rationale", "Ordinary payments."))).andExpect(status().isCreated());
        texts.add(rawText(download(generate().get("id").asLong())));
        for (String t : texts) {
            assertThat(FORBIDDEN.matcher(t).find()).as("forbidden wording: %s", FORBIDDEN.matcher(t).results()
                    .map(m -> m.group()).toList()).isFalse();
        }
    }

    @Test
    void sha256IsStoredMatchesTheFileAndIsCheckedOnDownload() throws Exception {
        caseWithTrace();
        JsonNode rep = generate();
        long id = rep.get("id").asLong();
        String sha = rep.get("sha256").asText();
        assertThat(sha).matches("[0-9a-f]{64}");
        byte[] pdf = download(id);
        assertThat(ReportService.sha256(pdf)).isEqualTo(sha);
        assertThat(jdbc.queryForObject("SELECT sha256 FROM reports WHERE id = ?", String.class, id)).isEqualTo(sha);
        mvc.perform(as(inv, HttpMethod.GET, "/api/reports/" + id + "/download")).andExpect(header().string("X-Report-SHA256", sha));

        // the report header carries the SHA-256 of the stored trace result (the file cannot hold its own hash)
        String resultJson = jdbc.queryForObject("SELECT result_json FROM trace_runs WHERE id = ?", String.class, runId);
        assertThat(text(pdf)).contains(ReportService.sha256(resultJson.getBytes(java.nio.charset.StandardCharsets.UTF_8)));

        // exactly one audit row, with the hash
        List<Map<String, Object>> audit = jdbc.queryForList("SELECT * FROM audit_log WHERE action = 'REPORT_GENERATE'");
        assertThat(audit).hasSize(1);
        assertThat(audit.get(0).get("entity_id")).isEqualTo(String.valueOf(id));
        assertThat(audit.get(0).get("details_json").toString()).contains(sha);

        // a changed file is refused
        Path file = Path.of("target/test-reports").resolve(jdbc.queryForObject("SELECT file_path FROM reports", String.class));
        byte[] changed = Files.readAllBytes(file);
        changed[changed.length - 10] ^= 1;
        Files.write(file, changed);
        mvc.perform(as(inv, HttpMethod.GET, "/api/reports/" + id + "/download")).andExpect(status().isConflict())
                .andExpect(jsonPath("$.message").value(org.hamcrest.Matchers.containsString("no longer matches its stored SHA-256")));
    }

    @Test
    void sensitivitySectionAppearsWhenAllThreeMethodsExistWithTheSameParameters() throws Exception {
        caseWithTrace();
        JsonNode s = body(mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/traces/sensitivity", Map.of()))
                .andExpect(status().isCreated()).andReturn());
        runId = s.get("runs").get(1).get("id").asLong();                          // the FIFO run
        String text = text(download(generate().get("id").asLong()));
        assertThat(text).contains(flat("Total held in traced accounts"), flat("Range (min - max)"), flat("600.00 - 600.00"));
        assertThat(text).doesNotContain(flat("No sensitivity run with the same parameters exists"));
    }

    @Test
    void reportIsStillMadeWhenAnalyticsIsDownWithThosePartsNotAvailable() throws Exception {
        caseWithTrace();
        ANALYTICS.resetAll();                                                    // every analytics call now fails
        ANALYTICS.stubFor(com.github.tomakehurst.wiremock.client.WireMock.any(com.github.tomakehurst.wiremock.client.WireMock.anyUrl())
                .willReturn(com.github.tomakehurst.wiremock.client.WireMock.aResponse()
                        .withFault(com.github.tomakehurst.wiremock.http.Fault.CONNECTION_RESET_BY_PEER)));
        String text = text(download(generate().get("id").asLong()));
        assertThat(text).contains(flat("Original currency record NOT AVAILABLE"), flat("Risk scores: NOT AVAILABLE"));
        assertThat(text).contains(flat("Conservation check PASS"));                // the stored trace is still the evidence
    }

    @Test
    void symbolsOutsideTheBuiltInFontAreWrittenOutNotDropped() {
        assertThat(edu.vpkbiet.fraudtrace.report.ReportPdf.safe("max(0, in \u2212 out) \u2248 5 \u2192 B, caf\u00e9 \u4e2d"))
                .isEqualTo("max(0, in - out) approx. 5 -> B, caf\u00e9 ?");
    }

    @Test
    void listsAndRules() throws Exception {
        caseWithTrace();
        generate();
        generate();
        mvc.perform(as(inv, HttpMethod.GET, "/api/cases/" + caseId + "/reports")).andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2));
        mvc.perform(as(inv, HttpMethod.GET, "/api/reports?size=1")).andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(2)).andExpect(jsonPath("$.items[0].caseRef").exists());
        long other = createCase(inv);
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + other + "/reports", Map.of("traceRunId", runId)))
                .andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.POST, "/api/cases/" + caseId + "/reports", Map.of())).andExpect(status().isBadRequest());
        mvc.perform(as(inv, HttpMethod.GET, "/api/reports/999999/download")).andExpect(status().isNotFound());
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get("/api/reports"))
                .andExpect(status().isUnauthorized());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM audit_log WHERE action = 'REPORT_GENERATE' AND success = FALSE",
                Integer.class)).isEqualTo(1);                                    // the refused run of another case
    }
}
