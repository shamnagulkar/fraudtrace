package edu.vpkbiet.fraudtrace;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.time.Instant;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.report.ReportData;
import edu.vpkbiet.fraudtrace.report.ReportPdf;
import edu.vpkbiet.fraudtrace.support.Fixtures;
import org.junit.jupiter.api.Test;
import org.openpdf.text.pdf.PdfReader;

/** NFR3 (report generation <= 5 s) on the largest trace the bounds allow: 1000 accounts, 5000 transfers. */
class ReportPdfTest {

    @Test
    void largestAllowedTraceRendersWellUnderFiveSeconds() throws Exception {
        ObjectMapper json = new ObjectMapper();
        ObjectNode r = (ObjectNode) json.readTree(Fixtures.trace());
        ArrayNode nodes = r.putArray("nodes");
        ArrayNode edges = r.putArray("edges");
        Map<Long, JsonNode> risk = new HashMap<>();
        edges.addObject().put("tx_id", 1).put("from", "70-8000A1").put("to", "A0").put("ts", "2022-09-03T10:15").put("hop", 1)
                .put("observed_usd", 1000.0).put("attributed_usd", 1000.0).put("unattributed_usd", 0.0).put("unresolved_usd", 0.0)
                .put("status", "SOURCE");
        for (int i = 0; i < 1000; i++) {
            nodes.addObject().put("account", "A" + i).put("hop", 1 + i % 10).put("opening_balance_usd", 0.0)
                    .put("received_attributed_usd", 1.0 + i).put("sent_attributed_usd", 0.0).put("held_attributed_usd", 1.0 + i)
                    .put("first_activated_ts", "2022-09-03T10:15").putArray("flags").add("OPENING_BALANCE_ESTIMATED");
        }
        for (int i = 2; i <= 5000; i++) {
            int from = i % 1000;
            edges.addObject().put("tx_id", i).put("from", "A" + from).put("to", "A" + ((from * 7 + 1) % 1000))
                    .put("ts", "2022-09-04T10:15").put("hop", 2).put("observed_usd", 10.0).put("attributed_usd", 5.0)
                    .put("unattributed_usd", 5.0).put("unresolved_usd", 0.0).put("status", "TRACED");
            risk.put((long) i, json.readTree("{\"tx_id\":" + i + ",\"status\":\"SCORED\",\"score\":0.5,"
                    + "\"top_reasons\":[{\"text\":\"First ever payment from this account to this payee.\"}]}"));
        }
        ReportData d = new ReportData("FT-2026-9999", "OPEN", "MANUAL", "test", "inv1", Instant.now(), Instant.now(), "inv1",
                1, "PROPORTIONAL", Instant.now(), "inv1", "data-test", "1.0.0", "risk-B-test", "0".repeat(64), r,
                null, "test", risk, "risk-B-test", null, null, List.of(), List.of(), List.of());

        long start = System.nanoTime();
        byte[] pdf = new ReportPdf().render(d);
        long ms = (System.nanoTime() - start) / 1_000_000;

        assertThat(ms).as("render time in ms").isLessThan(5000);
        try (PdfReader reader = new PdfReader(pdf)) {
            assertThat(reader.getNumberOfPages()).isGreaterThan(50);
        }
        System.out.printf("NFR3: 1000 accounts / 5000 transfers rendered in %d ms, %d KB%n", ms, pdf.length / 1024);
    }
}
