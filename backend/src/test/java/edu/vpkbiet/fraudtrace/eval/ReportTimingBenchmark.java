package edu.vpkbiet.fraudtrace.eval;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import edu.vpkbiet.fraudtrace.report.ReportData;
import edu.vpkbiet.fraudtrace.report.ReportPdf;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import org.openpdf.text.pdf.PdfReader;

/**
 * E5 (M10): report generation time on REAL traces. Not part of `make test`: it runs only when
 * `make eval` passes -Dfraudtrace.eval.dir=<folder>. The folder holds one JSON file per trace,
 * written by analytics/fraudtrace/eval/e5_performance.py: the trace result, its 3-method sensitivity
 * runs, the risk explanations of its edges and the source transaction record, i.e. everything the
 * backend collects for a report. This times the PDF rendering (ReportPdf.render); the analytics calls
 * that collect the inputs are timed separately in Python.
 */
@EnabledIfSystemProperty(named = "fraudtrace.eval.dir", matches = ".+")
class ReportTimingBenchmark {

    private static final int WARM_UP = 5;          // first renders include JIT compilation; not counted

    @Test
    void renderEveryTraceReport() throws Exception {
        Path dir = Path.of(System.getProperty("fraudtrace.eval.dir"));
        ObjectMapper json = new ObjectMapper();
        List<Path> files;
        try (Stream<Path> s = Files.list(dir)) {
            files = s.filter(p -> p.getFileName().toString().startsWith("trace_")).sorted().toList();
        }
        if (files.isEmpty()) {
            throw new IllegalStateException("no trace_*.json files in " + dir);
        }
        ReportPdf pdf = new ReportPdf();
        for (int i = 0; i < WARM_UP; i++) {
            pdf.render(reportData(json, files.get(i % files.size())));
        }
        ArrayNode runs = json.createArrayNode();
        for (Path f : files) {
            ReportData d = reportData(json, f);
            long start = System.nanoTime();
            byte[] bytes = pdf.render(d);
            double ms = (System.nanoTime() - start) / 1e6;
            int pages;
            try (PdfReader reader = new PdfReader(bytes)) {
                pages = reader.getNumberOfPages();
            }
            runs.addObject().put("file", f.getFileName().toString()).put("render_ms", ms).put("bytes", bytes.length)
                    .put("pages", pages).put("accounts", d.result().get("nodes").size())
                    .put("edges", d.result().get("edges").size());
        }
        ObjectNode out = json.createObjectNode();
        out.put("what", "ReportPdf.render on real traces (with sensitivity runs, risk reasons, source record)");
        out.put("java", System.getProperty("java.version"));
        out.put("warm_up_renders_not_counted", WARM_UP);
        out.set("runs", runs);
        Files.writeString(dir.resolve("report_timing.json"), json.writerWithDefaultPrettyPrinter().writeValueAsString(out));
    }

    /** The same inputs ReportService.collect() gathers, with a fixed demo case around them. */
    private static ReportData reportData(ObjectMapper json, Path file) throws IOException {
        JsonNode in = json.readTree(file.toFile());
        JsonNode result = in.get("result");
        Map<Long, JsonNode> risk = new HashMap<>();
        for (JsonNode item : in.get("risk").get("items")) {
            risk.put(item.get("tx_id").asLong(), item);
        }
        List<ReportData.SensitivityRun> sensitivity = new ArrayList<>();
        long runId = 1;
        for (String[] m : new String[][] {{"proportional", "PROPORTIONAL"}, {"fifo", "FIFO"}, {"suspected_first", "SUSPECTED_FIRST"}}) {
            sensitivity.add(new ReportData.SensitivityRun(runId++, m[1], in.get("sensitivity").get(m[0])));
        }
        Instant now = Instant.now();
        return new ReportData("FT-2026-0000", "IN_REVIEW", "SIMULATED_COMPLAINT",
                "Customer reports a transfer and asks the bank to trace where the money went.", "admin", now, now, "inv1",
                1, "PROPORTIONAL", now, "inv1", result.get("data_version").asText(), result.get("engine_version").asText(),
                in.get("risk").get("model_version").asText(), "0".repeat(64), result,
                in.get("source_record"), null, risk, in.get("risk").get("model_version").asText(), null,
                sensitivity,
                List.of(new ReportData.NoteRow("inv1", "Benchmark note.", now)),
                List.of(new ReportData.DecisionRow("NEEDS_MORE_INFO", "Benchmark decision.", 1L, "inv1", now)),
                List.of());
    }
}
