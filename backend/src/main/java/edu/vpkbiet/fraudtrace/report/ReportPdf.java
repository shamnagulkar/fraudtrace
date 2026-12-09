package edu.vpkbiet.fraudtrace.report;

import com.fasterxml.jackson.databind.JsonNode;
import java.awt.Color;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.openpdf.text.Chunk;
import org.openpdf.text.Document;
import org.openpdf.text.DocumentException;
import org.openpdf.text.Element;
import org.openpdf.text.Font;
import org.openpdf.text.Image;
import org.openpdf.text.PageSize;
import org.openpdf.text.Paragraph;
import org.openpdf.text.Phrase;
import org.openpdf.text.Rectangle;
import org.openpdf.text.pdf.BaseFont;
import org.openpdf.text.pdf.ColumnText;
import org.openpdf.text.pdf.PdfContentByte;
import org.openpdf.text.pdf.PdfPCell;
import org.openpdf.text.pdf.PdfPTable;
import org.openpdf.text.pdf.PdfPageEventHelper;
import org.openpdf.text.pdf.PdfTemplate;
import org.openpdf.text.pdf.PdfWriter;

/**
 * Draws the report PDF (02 §8) from a ReportData: 12 sections in a fixed order, A4 landscape.
 * Wording rule (TC16): the report describes money movements and leads; it never says who is guilty.
 * Only the standard Helvetica font is used (no font files), so text is limited to Latin-1.
 */
public final class ReportPdf {

    /** 01_REQUIREMENTS §7, printed in every report. */
    public static final List<String> LIMITATIONS = List.of(
            "The data is synthetic (IBM AMLworld) money-laundering data, not real APP-fraud data. The \"reported transaction\" is a simulated starting point.",
            "There are no true account balances. The opening balance is estimated as a lower bound.",
            "Amounts are converted to USD using exchange rates derived from the dataset itself.",
            "Allocation methods are accounting assumptions, not facts. Results are shown as a range.",
            "Detected patterns are leads, not proof. Legitimate payroll or merchant flows can look similar.",
            "Results on synthetic data do not prove real-world accuracy.");

    private static final Color ACCENT = new Color(0x25, 0x57, 0xc7);
    private static final Color GREY = new Color(0x64, 0x74, 0x8b);
    private static final Color LIGHT = new Color(0xf1, 0xf5, 0xf9);
    private static final Color AMBER = new Color(0xb4, 0x53, 0x09);
    private static final Color AMBER_BG = new Color(0xfe, 0xf3, 0xc7);
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm 'UTC'").withZone(ZoneOffset.UTC);
    private static final Map<String, String> METHOD = Map.of(
            "PROPORTIONAL", "Proportional", "FIFO", "FIFO", "SUSPECTED_FIRST", "Suspected-first (upper bound)");
    private static final Map<String, String> OUTCOME = Map.of(
            "ESCALATE", "Escalate", "NO_FURTHER_ACTION", "No further action", "NEEDS_MORE_INFO", "Needs more info");
    private static final Map<String, String> EXIT = Map.of(
            "EXIT_RETURNED_TO_VICTIM", "returned to victim", "EXIT_HOP_LIMIT", "left at hop limit",
            "EXIT_BELOW_THRESHOLD", "below follow threshold", "EXIT_SIZE_CAP", "left at size cap");
    /** The diagram shows at most this many accounts (largest first), at most PER_HOP in one column. */
    static final int DIAGRAM_ACCOUNTS = 30;
    static final int DIAGRAM_PER_HOP = 10;

    private final Font title;
    private final Font h2;
    private final Font body;
    private final Font bold;
    private final Font small;
    private final Font smallBold;
    private final Font grey;
    private final BaseFont base;

    public ReportPdf() {
        try {
            base = BaseFont.createFont(BaseFont.HELVETICA, BaseFont.CP1252, BaseFont.NOT_EMBEDDED);
            BaseFont baseBold = BaseFont.createFont(BaseFont.HELVETICA_BOLD, BaseFont.CP1252, BaseFont.NOT_EMBEDDED);
            title = new Font(baseBold, 16, Font.NORMAL, new Color(0x0f, 0x17, 0x2a));
            h2 = new Font(baseBold, 11, Font.NORMAL, ACCENT);
            body = new Font(base, 9);
            bold = new Font(baseBold, 9);
            small = new Font(base, 7.5f);
            smallBold = new Font(baseBold, 7.5f);
            grey = new Font(base, 8, Font.NORMAL, GREY);
        } catch (DocumentException | IOException e) {
            throw new IllegalStateException("built-in PDF fonts not available", e);
        }
    }

    public byte[] render(ReportData d) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        Document doc = new Document(PageSize.A4.rotate(), 36, 36, 36, 40);
        PdfWriter writer = PdfWriter.getInstance(doc, out);
        writer.setPageEvent(new Footer(d));
        writer.setStrictImageSequence(true);             // the diagram stays where it is added, not on a later page
        doc.addTitle("FraudTrace report " + d.caseRef());
        doc.addCreator("FraudTrace");
        doc.open();
        JsonNode r = d.result();
        header(doc, d);                                  // 1
        reportedTransaction(doc, d, r);                  // 2
        parameters(doc, d, r);                           // 3
        summary(doc, d, r, writer);                      // 4
        sensitivity(doc, d);                             // 5
        accounts(doc, r);                                // 6
        transactions(doc, d, r);                         // 7
        patterns(doc, r);                                // 8
        messages(doc, d);                                // 9
        notesAndDecision(doc, d);                        // 10
        limitations(doc);                                // 11
        versions(doc, d);                                // 12
        doc.close();
        return out.toByteArray();
    }

    // ------------------------------------------------------------------ sections
    private void header(Document doc, ReportData d) {
        doc.add(new Paragraph("FraudTrace fund-tracing report - " + d.caseRef(), title));
        doc.add(new Paragraph("Evidence of where suspected funds went from a reported payment. "
                + "It supports a human investigator, who makes every decision.", grey));
        if (!d.reviewed()) {
            PdfPTable banner = new PdfPTable(1);
            banner.setWidthPercentage(100);
            banner.setSpacingBefore(6);
            PdfPCell c = new PdfPCell(new Phrase("NOT REVIEWED - no investigator decision has been recorded for this case. "
                    + "Treat every amount and pattern as unconfirmed.", new Font(bold.getBaseFont(), 10, Font.NORMAL, AMBER)));
            c.setBackgroundColor(AMBER_BG);
            c.setBorderColor(AMBER);
            c.setPadding(6);
            banner.addCell(c);
            doc.add(banner);
        }
        section(doc, "1. Report");
        keyValues(doc, List.of(
                kv("Case", d.caseRef() + " (" + lower(d.caseStatus()) + ", "
                        + ("SIMULATED_COMPLAINT".equals(d.caseOrigin()) ? "simulated complaint" : "manual case") + ")"),
                kv("Generated", TIME.format(d.generatedAt()) + " by " + d.generatedBy()),
                kv("Trace run", "#" + d.traceRunId() + " - " + METHOD.getOrDefault(d.method(), d.method())
                        + ", run " + TIME.format(d.traceCreatedAt()) + " by " + d.traceCreatedBy()),
                kv("Review status", d.reviewed() ? "Reviewed: current decision \"" + OUTCOME.get(d.decisions().get(0).outcome())
                        + "\" (section 10)" : "NOT REVIEWED"),
                kv("Trace result SHA-256", d.traceResultSha256()),
                kv("Report SHA-256", "Stored in FraudTrace with this report and shown in its Reports list; "
                        + "compare it with the SHA-256 of this file (a file cannot contain its own hash).")));
    }

    private void reportedTransaction(Document doc, ReportData d, JsonNode r) {
        section(doc, "2. Reported transaction");
        JsonNode s = r.get("source");
        List<String[]> rows = new ArrayList<>(List.of(
                kv("Transaction ID", s.get("tx_id").asText()),
                kv("Time (data)", s.get("ts").asText().replace('T', ' ')),
                kv("From (victim account)", s.get("from_account").asText()),
                kv("To (first receiving account)", s.get("to_account").asText())));
        JsonNode t = d.sourceRecord();
        if (t != null) {
            rows.add(kv("Amount paid", money(t.get("amount_paid").asDouble()) + " " + t.get("payment_currency").asText()));
            rows.add(kv("Amount received", money(t.get("amount_received").asDouble()) + " " + t.get("receiving_currency").asText()));
            rows.add(kv("Payment format", t.get("payment_format").asText()));
        } else {
            rows.add(kv("Original currency record", "NOT AVAILABLE (" + d.sourceRecordProblem() + ")"));
        }
        rows.add(kv("Amount in USD", money(s.get("amount_usd").asDouble()) + " USD"));
        rows.add(kv("Complaint", d.complaintSummary() == null || d.complaintSummary().isBlank() ? "-" : d.complaintSummary()));
        keyValues(doc, rows);
    }

    private void parameters(Document doc, ReportData d, JsonNode r) {
        section(doc, "3. Parameters and assumptions");
        JsonNode p = r.get("params");
        keyValues(doc, List.of(
                kv("Allocation method", METHOD.getOrDefault(p.get("method").asText(), p.get("method").asText())),
                kv("Time window", num(p.get("window_hours").asDouble()) + " h after the reported payment"),
                kv("Hop limit", p.get("hop_limit").asText()),
                kv("Follow threshold", money(p.get("min_follow_usd").asDouble()) + " USD"),
                kv("Maximum accounts", p.get("max_accounts").asText()),
                kv("Opening balance", "ESTIMATED".equals(p.get("opening_balance_mode").asText())
                        ? "estimated lower bound" : "assumed zero")));
        doc.add(new Paragraph("Assumptions of this trace:", bold));
        bullets(doc, r.get("assumptions"), body);
    }

    private void summary(Document doc, ReportData d, JsonNode r, PdfWriter writer) {
        section(doc, "4. Summary amounts");
        JsonNode s = r.get("summary");
        double src = s.get("source_amount_usd").asDouble();
        PdfPTable t = table(new float[] {4, 2, 1.2f}, "Where the reported money is (USD)", "Amount", "Share");
        Object[][] lines = {
                {"Held in traced accounts (attributed)", s.get("held_in_traced_accounts_usd")},
                {"Returned to victim", s.get("returned_to_victim_usd")},
                {"Left at hop limit (not followed further)", s.get("exited_hop_limit_usd")},
                {"Below follow threshold (not followed)", s.get("exited_below_threshold_usd")},
                {"Left at size cap (not followed)", s.get("exited_size_cap_usd")}};
        double total = 0;
        for (Object[] l : lines) {
            double v = ((JsonNode) l[1]).asDouble();
            total += v;
            row(t, (String) l[0], money(v), pct(v, src));
        }
        rowBold(t, "Total (equals the reported amount when the conservation check passes)", money(total), pct(total, src));
        doc.add(t);
        keyValues(doc, List.of(
                kv("Reported amount", money(src) + " USD"),
                kv("Conservation check", s.get("conservation_check").asText()),
                kv("Accounts / traced transfers", s.get("accounts").asText() + " / " + s.get("edges").asText()),
                kv("Furthest hop reached", s.get("max_hop_reached").asText()),
                kv("Stopped at size cap", s.get("truncated").asBoolean()
                        ? "yes - some suspected funds were not followed (\"left at size cap\")" : "no")));
        JsonNode ec = r.get("evidence_completeness");
        // The engine never sees messages (TC15): its message check is always NOT AVAILABLE. A message
        // attached to the case fills in that one row here (D52).
        boolean caseMessage = !d.messages().isEmpty();
        int added = 0;
        List<String> checks = new ArrayList<>();
        for (JsonNode c : ec.get("checks")) {
            String status = c.get("status").asText();
            if (caseMessage && "Victim-supplied message".equals(c.get("name").asText()) && "NOT_AVAILABLE".equals(status)) {
                checks.add("Victim-supplied message: YES - " + d.messages().size() + " attached to the case (section 9), not to a transaction");
                added = 1;
            } else {
                checks.add(c.get("name").asText() + ": " + status.replace('_', ' '));
            }
        }
        String[] score = ec.get("score").asText().split("/");
        doc.add(new Paragraph("Evidence completeness " + (Integer.parseInt(score[0]) + added) + "/" + score[1] + ":", bold));
        bullets(doc, checks, body);
        diagram(doc, r, writer);
    }

    private void sensitivity(Document doc, ReportData d) {
        section(doc, "5. Sensitivity across the three allocation methods");
        if (d.sensitivity() == null) {
            doc.add(new Paragraph("No sensitivity run with the same parameters exists for this trace "
                    + "(run \"Sensitivity\" in the case workspace to add one).", grey));
            return;
        }
        List<ReportData.SensitivityRun> runs = d.sensitivity();
        doc.add(new Paragraph("Held amount (USD) under each method, same parameters. Trace runs: "
                + String.join(", ", runs.stream().map(x -> "#" + x.traceRunId() + " " + METHOD.get(x.method())).toList())
                + ". Allocation methods are assumptions, so the amount is a range.", body));
        Map<String, double[]> held = new LinkedHashMap<>();
        for (int i = 0; i < 3; i++) {
            for (JsonNode n : runs.get(i).result().get("nodes")) {
                held.computeIfAbsent(n.get("account").asText(), k -> new double[3])[i] = n.get("held_attributed_usd").asDouble();
            }
        }
        PdfPTable t = table(new float[] {3, 2, 2, 2, 3}, "Account", "Proportional", "FIFO", "Suspected-first", "Range (min - max)");
        double[] totals = new double[3];
        for (int i = 0; i < 3; i++) {
            totals[i] = runs.get(i).result().get("summary").get("held_in_traced_accounts_usd").asDouble();
        }
        rowBold(t, "Total held in traced accounts", money(totals[0]), money(totals[1]), money(totals[2]), range(totals));
        held.entrySet().stream()
                .sorted(Comparator.comparingDouble((Map.Entry<String, double[]> e) -> -max(e.getValue())).thenComparing(Map.Entry::getKey))
                .filter(e -> max(e.getValue()) > 0.005)
                .forEach(e -> row(t, e.getKey(), money(e.getValue()[0]), money(e.getValue()[1]), money(e.getValue()[2]), range(e.getValue())));
        doc.add(t);
    }

    private void accounts(Document doc, JsonNode r) {
        section(doc, "6. Accounts");
        List<JsonNode> nodes = new ArrayList<>();
        r.get("nodes").forEach(nodes::add);
        nodes.sort(Comparator.comparingInt((JsonNode n) -> n.get("hop").asInt())
                .thenComparingDouble(n -> -n.get("held_attributed_usd").asDouble()).thenComparing(n -> n.get("account").asText()));
        PdfPTable t = table(new float[] {3, 0.7f, 2.2f, 1.8f, 1.8f, 1.8f, 1.8f, 4}, "Account", "Hop", "First received",
                "Opening bal. (est.)", "Received (attr.)", "Sent on (attr.)", "Held (attr.)", "Flags");
        for (JsonNode n : nodes) {
            List<String> flags = new ArrayList<>();
            n.get("flags").forEach(f -> flags.add(f.asText()));
            row(t, n.get("account").asText(), n.get("hop").asText(), n.get("first_activated_ts").asText().replace('T', ' '),
                    money(n.get("opening_balance_usd").asDouble()), money(n.get("received_attributed_usd").asDouble()),
                    money(n.get("sent_attributed_usd").asDouble()), money(n.get("held_attributed_usd").asDouble()),
                    flags.isEmpty() ? "-" : String.join(", ", flags));
        }
        doc.add(t);
        JsonNode flags = r.get("flags");
        if (flags.size() > 0) {
            doc.add(new Paragraph("Flags raised by the engine:", bold));
            List<String> lines = new ArrayList<>();
            flags.forEach(f -> lines.add(f.get("code").asText() + (f.hasNonNull("account") ? " " + f.get("account").asText() : "")
                    + (f.hasNonNull("tx_id") ? " (tx " + f.get("tx_id").asText() + ")" : "") + ": " + f.get("message").asText()));
            bullets(doc, lines, small);
        }
    }

    private void transactions(Document doc, ReportData d, JsonNode r) {
        section(doc, "7. Traced transactions");
        if (d.risk() == null) {
            doc.add(new Paragraph("Risk scores: NOT AVAILABLE (" + d.riskProblem() + ").", grey));
        } else {
            doc.add(new Paragraph("Risk score: supporting evidence only (model " + d.riskModelVersion()
                    + "); it never changes the amounts. The top reason is the feature that raised the score most.", grey));
        }
        PdfPTable t = table(new float[] {1.3f, 2, 2.6f, 2.6f, 0.6f, 1.6f, 1.6f, 1.5f, 1, 4.2f}, "Tx ID", "Time", "From", "To",
                "Hop", "Observed", "Attributed", "Unresolved", "Risk", "Top reason");
        for (JsonNode e : r.get("edges")) {
            String[] risk = risk(d, e.get("tx_id").asLong());
            row(t, e.get("tx_id").asText() + ("SOURCE".equals(e.get("status").asText()) ? " (reported)" : ""),
                    e.get("ts").asText().replace('T', ' '), e.get("from").asText(), e.get("to").asText(), e.get("hop").asText(),
                    money(e.get("observed_usd").asDouble()), money(e.get("attributed_usd").asDouble()),
                    money(e.get("unresolved_usd").asDouble()), risk[0], risk[1]);
        }
        doc.add(t);
        JsonNode exits = r.get("exit_edges");
        if (exits.size() > 0) {
            doc.add(new Paragraph("Transfers where suspected funds left the trace (not followed further):", bold));
            PdfPTable x = table(new float[] {1.3f, 2, 2.6f, 2.6f, 0.6f, 1.6f, 1.6f, 2.2f, 1}, "Tx ID", "Time", "From", "To",
                    "Hop", "Observed", "Attributed", "Exit", "Risk");
            for (JsonNode e : exits) {
                row(x, e.get("tx_id").asText(), e.get("ts").asText().replace('T', ' '), e.get("from").asText(), e.get("to").asText(),
                        e.get("hop").asText(), money(e.get("observed_usd").asDouble()), money(e.get("attributed_usd").asDouble()),
                        EXIT.getOrDefault(e.get("status").asText(), e.get("status").asText()), risk(d, e.get("tx_id").asLong())[0]);
            }
            doc.add(x);
        }
    }

    private void patterns(Document doc, JsonNode r) {
        section(doc, "8. Patterns (leads, not proof)");
        JsonNode ps = r.get("patterns");
        if (ps.size() == 0) {
            doc.add(new Paragraph("No patterns were detected in this trace.", body));
            return;
        }
        PdfPTable t = table(new float[] {2, 6, 3.5f, 3.5f}, "Pattern", "Explanation", "Accounts", "Transaction IDs");
        for (JsonNode p : ps) {
            List<String> acc = new ArrayList<>();
            p.get("accounts").forEach(a -> acc.add(a.asText()));
            List<String> tx = new ArrayList<>();
            p.get("tx_ids").forEach(a -> tx.add(a.asText()));
            row(t, label(p.get("type").asText()), p.get("explanation").asText(), String.join(", ", acc), String.join(", ", tx));
        }
        doc.add(t);
        doc.add(new Paragraph("Legitimate payroll or merchant flows can look similar.", grey));
    }

    private void messages(Document doc, ReportData d) {
        section(doc, "9. Victim-supplied message evidence");
        if (d.messages().isEmpty()) {
            notAvailable(doc, "NOT AVAILABLE - no message supplied by the victim is attached to this case. "
                    + "This is not evidence either way.");
            return;
        }
        doc.add(new Paragraph("Messages the victim received, pasted into the case by an investigator. They are attached "
                + "to the case, not to any transaction: whether an identifier below matches an account in the trace is "
                + "the investigator's judgement.", grey));
        int i = 1;
        for (ReportData.MessageRow m : d.messages()) {
            Paragraph head = new Paragraph("Message " + i++ + " - VICTIM_SUPPLIED, added by " + m.addedBy() + ", "
                    + TIME.format(m.addedAt()), bold);
            head.setSpacingBefore(6);
            doc.add(head);
            doc.add(new Paragraph("\u201c" + safe(m.text()) + "\u201d", body));
            JsonNode a = m.analysis();
            if (a == null) {
                notAvailable(doc, "Analysis NOT AVAILABLE - " + (m.analysisProblem() == null ? "the message checker was not available"
                        : m.analysisProblem()) + ". The message itself is still evidence.");
                continue;
            }
            // Order chosen with the team (D52): cues, identifiers, then the score last.
            doc.add(new Paragraph("1. Scam cues", smallBold));
            List<String> cues = new ArrayList<>();
            a.get("cues").forEach(c -> cues.add(c.get("description").asText() + ": \u201c" + c.get("evidence").asText() + "\u201d"));
            bullets(doc, cues.isEmpty() ? List.of("None found") : cues, small);
            doc.add(new Paragraph("2. Identifiers mentioned in the message (not matched to the trace automatically)", smallBold));
            List<String> ids = new ArrayList<>();
            a.get("identifiers").forEach(x -> ids.add(IDENTIFIER.getOrDefault(x.get("type").asText(), x.get("type").asText())
                    + ": " + x.get("value").asText()));
            bullets(doc, ids.isEmpty() ? List.of("None found") : ids, small);
            doc.add(new Paragraph("3. " + a.get("score_title").asText(), smallBold));
            List<String> terms = new ArrayList<>();
            a.get("top_terms").forEach(t -> terms.add(t.get("term").asText() + String.format(" (%+.2f)", t.get("weight").asDouble())));
            bullets(doc, List.of(String.format("%.2f - %s", a.get("score").asDouble(), BAND.get(a.get("score_band").asText())),
                    "Top contributing words: " + (terms.isEmpty() ? "none" : String.join(", ", terms))), small);
        }
        doc.add(new Paragraph("Supporting evidence only. The score comes from a model trained on SMS spam, not on scam "
                + "messages, and is not calibrated for Indian bank messages.", grey));
    }

    private static final Map<String, String> IDENTIFIER = Map.of("URL", "Link", "PHONE", "Phone number",
            "UPI_ID", "UPI ID", "ACCOUNT_NUMBER", "Account-like number");
    private static final Map<String, String> BAND = Map.of("LIKELY_SCAM", "likely spam/scam",
            "UNCLEAR", "unclear", "LIKELY_GENUINE", "likely genuine");

    private void notesAndDecision(Document doc, ReportData d) {
        section(doc, "10. Investigator notes and decision");
        if (d.decisions().isEmpty()) {
            notAvailable(doc, "NOT REVIEWED - no decision has been recorded.");
        } else {
            ReportData.DecisionRow cur = d.decisions().get(0);
            keyValues(doc, List.of(
                    kv("Current decision", OUTCOME.get(cur.outcome())),
                    kv("Rationale", cur.rationale()),
                    kv("Decided by", cur.decidedBy() + ", " + TIME.format(cur.decidedAt())),
                    kv("Based on trace run", cur.traceRunId() == null ? "not stated" : "#" + cur.traceRunId()
                            + (cur.traceRunId() == d.traceRunId() ? " (this report)" : " (a different run from this report)"))));
            if (d.decisions().size() > 1) {
                doc.add(new Paragraph("Earlier decisions:", bold));
                bullets(doc, d.decisions().subList(1, d.decisions().size()).stream().map(x -> TIME.format(x.decidedAt()) + ", "
                        + x.decidedBy() + ": " + OUTCOME.get(x.outcome()) + " - " + x.rationale()).toList(), small);
            }
        }
        doc.add(new Paragraph("Notes (" + d.notes().size() + "):", bold));
        if (d.notes().isEmpty()) {
            doc.add(new Paragraph("No notes.", grey));
        }
        bullets(doc, d.notes().stream().map(n -> TIME.format(n.createdAt()) + ", " + n.author() + ": " + n.body()).toList(), body);
    }

    private void limitations(Document doc) {
        section(doc, "11. Limitations");
        bullets(doc, LIMITATIONS, body);
    }

    private void versions(Document doc, ReportData d) {
        section(doc, "12. Versions");
        keyValues(doc, List.of(
                kv("Data", d.dataVersion()),
                kv("Tracing engine", d.engineVersion()),
                kv("Risk model", d.modelVersion() == null ? "NOT AVAILABLE (no model deployed when the trace ran)" : d.modelVersion()),
                kv("Message checker", checkerVersions(d))));
    }

    private static String checkerVersions(ReportData d) {
        List<String> v = d.messages().stream().filter(m -> m.analysis() != null)
                .map(m -> m.analysis().get("checker_version").asText()).distinct().toList();
        return v.isEmpty() ? "NOT AVAILABLE (no analysed message in this case)" : String.join(", ", v);
    }

    // ------------------------------------------------------------------ diagram
    /**
     * A small static fund-flow diagram drawn with PDF vector commands: one column per hop, the
     * largest accounts only, circle area ~ amount still held, line width ~ attributed amount.
     */
    void diagram(Document doc, JsonNode r, PdfWriter writer) {
        List<JsonNode> nodes = new ArrayList<>();
        r.get("nodes").forEach(nodes::add);
        nodes.sort(Comparator.comparingDouble((JsonNode n) -> -n.get("received_attributed_usd").asDouble())
                .thenComparing(n -> n.get("account").asText()));
        Map<Integer, List<JsonNode>> byHop = new java.util.TreeMap<>();
        int shown = 0;
        for (JsonNode n : nodes) {
            List<JsonNode> col = byHop.computeIfAbsent(n.get("hop").asInt(), k -> new ArrayList<>());
            if (shown < DIAGRAM_ACCOUNTS && col.size() < DIAGRAM_PER_HOP) {
                col.add(n);
                shown++;
            }
        }
        float w = doc.getPageSize().getWidth() - doc.leftMargin() - doc.rightMargin();
        float h = 230;
        int maxHop = byHop.keySet().stream().max(Integer::compare).orElse(1);
        float colW = w / (maxHop + 1);
        Map<String, float[]> pos = new HashMap<>();
        String victim = r.get("source").get("from_account").asText();
        pos.put(victim, new float[] {colW / 2, h / 2});
        double maxHeld = nodes.stream().mapToDouble(n -> n.get("held_attributed_usd").asDouble()).max().orElse(0);
        byHop.forEach((hop, col) -> {
            for (int i = 0; i < col.size(); i++) {
                pos.put(col.get(i).get("account").asText(), new float[] {colW * hop + colW / 2, h - 14 - (h - 28) * (i + 0.5f) / col.size()});
            }
        });
        // money between two drawn accounts, summed per pair
        Map<String, Double> pairs = new LinkedHashMap<>();
        double maxPair = 0;
        for (JsonNode e : r.get("edges")) {
            String key = e.get("from").asText() + "\n" + e.get("to").asText();
            if (pos.containsKey(e.get("from").asText()) && pos.containsKey(e.get("to").asText())) {
                maxPair = Math.max(maxPair, pairs.merge(key, e.get("attributed_usd").asDouble(), Double::sum));
            }
        }
        PdfContentByte cb = writer.getDirectContent();
        PdfTemplate tpl = cb.createTemplate(w, h);
        tpl.setColorFill(new Color(0xfa, 0xfb, 0xfc));
        tpl.rectangle(0, 0, w, h);
        tpl.fill();
        tpl.setColorStroke(new Color(0x93, 0xa9, 0xd8));
        for (Map.Entry<String, Double> p : pairs.entrySet()) {
            String[] ft = p.getKey().split("\n");
            float[] a = pos.get(ft[0]);
            float[] b = pos.get(ft[1]);
            tpl.setLineWidth((float) (0.4 + 5 * Math.sqrt(p.getValue() / Math.max(maxPair, 1e-9))));
            tpl.moveTo(a[0], a[1]);
            tpl.lineTo(b[0], b[1]);
            tpl.stroke();
        }
        tpl.setLineWidth(0.8f);
        tpl.setColorStroke(GREY);
        tpl.setColorFill(new Color(0xcb, 0xd5, 0xe1));
        float[] v = pos.get(victim);
        tpl.rectangle(v[0] - 7, v[1] - 7, 14, 14);
        tpl.fillStroke();
        label(tpl, "Victim " + victim, v[0], v[1] - 16);
        tpl.setColorStroke(ACCENT);
        tpl.setColorFill(new Color(0xdb, 0xe7, 0xfe));
        for (List<JsonNode> col : byHop.values()) {
            for (JsonNode n : col) {
                float[] p = pos.get(n.get("account").asText());
                double held = n.get("held_attributed_usd").asDouble();
                float rad = (float) (3 + 11 * Math.sqrt(held / Math.max(maxHeld, 1e-9)));
                tpl.circle(p[0], p[1], rad);
                tpl.fillStroke();
                label(tpl, n.get("account").asText() + "  held " + shortMoney(held), p[0], p[1] - rad - 7);
            }
        }
        for (int hop = 1; hop <= maxHop; hop++) {
            label(tpl, "hop " + hop, colW * hop + colW / 2, h - 8);
        }
        try {
            Image img = Image.getInstance(tpl);
            img.setSpacingBefore(6);
            // keep the heading and the diagram together: start a new page if it does not fit here
            if (writer.getVerticalPosition(true) - doc.bottom() < h + 40) {
                doc.newPage();
            }
            doc.add(new Paragraph("Fund-flow diagram", bold));
            doc.add(img);
        } catch (DocumentException e) {
            throw new IllegalStateException(e);
        }
        doc.add(new Paragraph("Left to right by hop. Circle area ~ attributed amount still held; line width ~ attributed amount "
                + "between two accounts. Shows " + shown + " of " + nodes.size() + " accounts (the largest); every account "
                + "and transfer is listed in sections 6 and 7. Exits are not drawn (see section 4).", grey));
    }

    private void label(PdfTemplate tpl, String text, float x, float y) {
        tpl.beginText();
        tpl.setFontAndSize(base, 5.5f);
        tpl.setColorFill(new Color(0x33, 0x41, 0x55));
        tpl.showTextAligned(Element.ALIGN_CENTER, safe(text), x, y, 0);
        tpl.endText();
        tpl.setColorFill(new Color(0xdb, 0xe7, 0xfe));
    }

    // ------------------------------------------------------------------ helpers
    private String[] risk(ReportData d, long txId) {
        if (d.risk() == null) {
            return new String[] {"N/A", "NOT AVAILABLE"};
        }
        JsonNode item = d.risk().get(txId);
        if (item == null || !"SCORED".equals(item.path("status").asText())) {
            String status = item == null ? "not scored" : item.path("status").asText().replace('_', ' ').toLowerCase(Locale.ROOT);
            return new String[] {"N/A", "NOT AVAILABLE (" + status + ")"};
        }
        JsonNode reasons = item.get("top_reasons");
        return new String[] {String.format(Locale.ROOT, "%.3f", item.get("score").asDouble()),
                reasons.size() > 0 ? reasons.get(0).get("text").asText() : "-"};
    }

    private void section(Document doc, String name) {
        Paragraph p = new Paragraph(name, h2);
        p.setSpacingBefore(12);
        p.setSpacingAfter(4);
        doc.add(p);
    }

    private void notAvailable(Document doc, String text) {
        PdfPTable t = new PdfPTable(1);
        t.setWidthPercentage(100);
        PdfPCell c = new PdfPCell(new Phrase(text, bold));
        c.setBackgroundColor(LIGHT);
        c.setBorderColor(new Color(0xcb, 0xd5, 0xe1));
        c.setPadding(5);
        t.addCell(c);
        doc.add(t);
    }

    private static String[] kv(String k, String v) {
        return new String[] {k, v};
    }

    private void keyValues(Document doc, List<String[]> rows) {
        PdfPTable t = new PdfPTable(new float[] {1.6f, 6});
        t.setWidthPercentage(100);
        for (String[] r : rows) {
            PdfPCell k = new PdfPCell(new Phrase(r[0], grey));
            PdfPCell v = new PdfPCell(new Phrase(safe(r[1]), body));
            for (PdfPCell c : List.of(k, v)) {
                c.setBorder(Rectangle.NO_BORDER);
                c.setPadding(1.5f);
                t.addCell(c);
            }
        }
        doc.add(t);
    }

    private void bullets(Document doc, JsonNode items, Font f) {
        List<String> l = new ArrayList<>();
        items.forEach(i -> l.add(i.asText()));
        bullets(doc, l, f);
    }

    private void bullets(Document doc, List<String> items, Font f) {
        for (String s : items) {
            Paragraph p = new Paragraph(new Chunk("- " + safe(s), f));
            p.setIndentationLeft(8);
            doc.add(p);
        }
    }

    private PdfPTable table(float[] widths, String... headers) {
        PdfPTable t = new PdfPTable(widths);
        t.setWidthPercentage(100);
        t.setSpacingBefore(3);
        t.setSpacingAfter(5);
        t.setHeaderRows(1);                              // repeated on every page
        for (String h : headers) {
            PdfPCell c = new PdfPCell(new Phrase(h, smallBold));
            c.setBackgroundColor(LIGHT);
            c.setPadding(3);
            c.setBorderColor(new Color(0xe2, 0xe8, 0xf0));
            t.addCell(c);
        }
        return t;
    }

    private void row(PdfPTable t, String... cells) {
        addRow(t, small, cells);
    }

    private void rowBold(PdfPTable t, String... cells) {
        addRow(t, smallBold, cells);
    }

    private void addRow(PdfPTable t, Font f, String... cells) {
        for (String s : cells) {
            PdfPCell c = new PdfPCell(new Phrase(safe(s), f));
            c.setPadding(2.5f);
            c.setBorderColor(new Color(0xe2, 0xe8, 0xf0));
            if (s.matches("-?[\\d,]+\\.\\d\\d|[\\d.]+%|N/A|\\d\\.\\d{3}")) {
                c.setHorizontalAlignment(Element.ALIGN_RIGHT);
            }
            t.addCell(c);
        }
    }

    /**
     * The built-in Helvetica font has only the Windows-1252 characters. Common symbols are written
     * out; any other character becomes "?" rather than silently disappearing.
     */
    public static String safe(String s) {
        if (s == null) {
            return "";
        }
        String r = s.replace('\u2212', '-').replace("\u2248", "approx.").replace("\u2192", "->").replace("\u2190", "<-")
                .replace("\u2265", ">=").replace("\u2264", "<=").replace('\u00a0', ' ');
        r = r.replace("\u20b9", "Rs ");                  // the rupee sign is not in the PDF font
        java.nio.charset.CharsetEncoder cp1252 = java.nio.charset.Charset.forName("windows-1252").newEncoder();
        StringBuilder out = new StringBuilder(r.length());
        r.codePoints().forEach(cp -> {
            String ch = new String(Character.toChars(cp));
            out.append(cp1252.canEncode(ch) ? ch : "?");
        });
        return out.toString();
    }

    static String money(double v) {
        return String.format(Locale.US, "%,.2f", v);
    }

    private static String shortMoney(double v) {
        return v >= 1e6 ? String.format(Locale.US, "%.1fM", v / 1e6) : v >= 1e3 ? String.format(Locale.US, "%.1fk", v / 1e3)
                : String.format(Locale.US, "%.0f", v);
    }

    private static String num(double v) {
        return v == Math.rint(v) ? String.valueOf((long) v) : String.valueOf(v);
    }

    private static String pct(double v, double of) {
        return of > 0 ? String.format(Locale.US, "%.1f%%", 100 * v / of) : "-";
    }

    private static double max(double[] v) {
        return Math.max(v[0], Math.max(v[1], v[2]));
    }

    private static String range(double[] v) {
        return money(Math.min(v[0], Math.min(v[1], v[2]))) + " - " + money(max(v));
    }

    private static String lower(String s) {
        return s.replace('_', ' ').toLowerCase(Locale.ROOT);
    }

    private static String label(String type) {
        String s = lower(type);
        return Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }

    /** Every page: case ref, page number, and NOT REVIEWED until a decision exists. */
    private final class Footer extends PdfPageEventHelper {
        private final ReportData d;

        Footer(ReportData d) {
            this.d = d;
        }

        @Override
        public void onEndPage(PdfWriter writer, Document document) {
            String left = "FraudTrace report " + d.caseRef() + " - generated " + TIME.format(d.generatedAt())
                    + (d.reviewed() ? "" : " - NOT REVIEWED");
            ColumnText.showTextAligned(writer.getDirectContent(), Element.ALIGN_LEFT, new Phrase(left, grey),
                    document.leftMargin(), 22, 0);
            ColumnText.showTextAligned(writer.getDirectContent(), Element.ALIGN_RIGHT,
                    new Phrase("Page " + writer.getPageNumber(), grey), document.getPageSize().getWidth() - document.rightMargin(), 22, 0);
        }
    }
}
