package edu.vpkbiet.fraudtrace.support;

/**
 * Small hand-made analytics responses that follow the contract (02 §6).
 * Trace of source 1001 (1000 USD, victim V -> A): A forwards 800 USD to B, of which 600 USD is
 * attributed to the victim's money; A keeps 400, B holds 600. Conservation: 400 + 600 = 1000.
 */
public final class Fixtures {

    private Fixtures() { }

    public static final long SOURCE = 1001;

    public static String health(String modelVersion) {
        return """
                {"status":"ok","data_version":"data-test","engine_version":"1.0.0","pipeline_version":"1",
                 "model_version":%s}""".formatted(modelVersion == null ? "null" : "\"" + modelVersion + "\"");
    }

    public static String transaction(long txId, boolean self, String riskStatus, Double score) {
        return """
                {"tx_id":%d,"ts":"2022-09-03T10:15","from_bank":"70","from_account":"8000A1","from_key":"70-8000A1",
                 "to_bank":"12","to_account":"80ACE2","to_key":"12-80ACE2","amount_paid":1000.0,
                 "payment_currency":"US Dollar","amount_received":1000.0,"receiving_currency":"US Dollar",
                 "payment_format":"ACH","amount_usd":1000.0,"is_self_transfer":%s,"risk_score":%s,
                 "risk_score_status":"%s","risk_model_version":"risk-B-test"}"""
                .formatted(txId, self, score == null ? "null" : score.toString(), riskStatus);
    }

    public static String transaction(long txId) {
        return transaction(txId, false, "SCORED", 0.42);
    }

    /** A valid TraceResult; the arguments let a test break one rule at a time. */
    public static String trace(String method, String conservation, double edgeAttributed, double heldB) {
        return """
                {"engine_version":"1.0.0","data_version":"data-test",
                 "params":{"source_tx_id":1001,"method":"%s","window_hours":120.0,"hop_limit":6,
                           "min_follow_usd":1.0,"max_accounts":300,"opening_balance_mode":"ESTIMATED"},
                 "source":{"tx_id":1001,"from_account":"70-8000A1","to_account":"12-80ACE2",
                           "ts":"2022-09-03T10:15","amount_usd":1000.0},
                 "nodes":[
                   {"account":"12-80ACE2","bank":"12","entity_name":null,"hop":1,"opening_balance_usd":0.0,
                    "received_attributed_usd":1000.0,"sent_attributed_usd":600.0,"held_attributed_usd":400.0,
                    "first_activated_ts":"2022-09-03T10:15","flags":["OPENING_BALANCE_ESTIMATED"]},
                   {"account":"15-B","bank":"15","entity_name":null,"hop":2,"opening_balance_usd":0.0,
                    "received_attributed_usd":600.0,"sent_attributed_usd":0.0,"held_attributed_usd":%s,
                    "first_activated_ts":"2022-09-03T12:00","flags":[]}],
                 "edges":[
                   {"tx_id":1001,"from":"70-8000A1","to":"12-80ACE2","ts":"2022-09-03T10:15","hop":1,
                    "observed_usd":1000.0,"attributed_usd":1000.0,"unattributed_usd":0.0,"unresolved_usd":0.0,
                    "payment_format":"ACH","original":{"amount_paid":1000.0,"payment_currency":"US Dollar",
                    "amount_received":1000.0,"receiving_currency":"US Dollar"},"status":"SOURCE"},
                   {"tx_id":1002,"from":"12-80ACE2","to":"15-B","ts":"2022-09-03T12:00","hop":2,
                    "observed_usd":800.0,"attributed_usd":%s,"unattributed_usd":200.0,"unresolved_usd":0.0,
                    "payment_format":"Wire","original":{"amount_paid":800.0,"payment_currency":"US Dollar",
                    "amount_received":800.0,"receiving_currency":"US Dollar"},"status":"TRACED"}],
                 "exit_edges":[],
                 "summary":{"source_amount_usd":1000.0,"held_in_traced_accounts_usd":%s,"returned_to_victim_usd":0.0,
                            "exited_hop_limit_usd":0.0,"exited_below_threshold_usd":0.0,"exited_size_cap_usd":0.0,
                            "conservation_check":"%s","accounts":2,"edges":2,"max_hop_reached":2,
                            "truncated":false,"runtime_ms":5},
                 "patterns":[{"type":"RAPID_PASS_THROUGH","accounts":["12-80ACE2"],"tx_ids":[1001,1002],
                              "details":{},"explanation":"Account passed on 80%% of what it received within 2 h."}],
                 "flags":[],
                 "assumptions":["Allocation method: test","Window 120 h, hop limit 6"],
                 "evidence_completeness":{"checks":[{"name":"Opening balances known","status":"ESTIMATED"},
                    {"name":"Risk scores available","status":"YES"},
                    {"name":"Victim-supplied message","status":"NOT_AVAILABLE"}],"score":"1/3"}}"""
                .formatted(method, heldB, edgeAttributed, 400.0 + heldB, conservation);
    }

    public static String trace() {
        return trace("PROPORTIONAL", "PASS", 600.0, 600.0);
    }

    public static String sensitivity() {
        return """
                {"proportional":%s,"fifo":%s,"suspected_first":%s,
                 "ranges":{"total_held":{"values":{"proportional":1000.0,"fifo":1000.0,"suspected_first":1000.0},
                                         "min":1000.0,"max":1000.0,"min_methods":["fifo"],"max_methods":["fifo"]},
                           "accounts":[{"account":"15-B","traced_by":["proportional","fifo","suspected_first"],
                                        "held":{"values":{"proportional":600.0,"fifo":600.0,"suspected_first":600.0},
                                                "min":600.0,"max":600.0,"min_methods":["fifo"],"max_methods":["fifo"]}}]}}"""
                .formatted(trace("PROPORTIONAL", "PASS", 600, 600), trace("FIFO", "PASS", 600, 600),
                        trace("SUSPECTED_FIRST", "PASS", 600, 600));
    }

    public static String risk(String modelVersion) {
        return """
                {"model_version":"%s","note":"Supporting evidence only.",
                 "items":[{"tx_id":1001,"status":"SCORED","score":0.42,"model_version":"%s",
                           "top_reasons":[{"feature":"is_new_payee","value":1.0,"shap":1.2,"tx_id":1001,
                                           "text":"First ever payment from this account to this payee."}]},
                          {"tx_id":1002,"status":"SCORED","score":0.9,"model_version":"%s","top_reasons":[]}]}"""
                .formatted(modelVersion, modelVersion, modelVersion);
    }
}
