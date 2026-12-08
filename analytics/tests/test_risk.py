"""Risk model tests (milestone M5): feature semantics, temporal leakage (TC5), SHAP additivity and
reasons (TC14), TC6, self-transfers, and "risk never changes tracing" (CLAUDE.md rule 7)."""
import json
import math
import random

import duckdb
import numpy as np
import pytest
from fastapi.testclient import TestClient

from benchmark_adapter import METHODS, BenchmarkCase, case_paths, load_case
from fraudtrace import config
from fraudtrace.data.ingest import TRANSACTIONS_DDL
from fraudtrace.risk import explain as risk
from fraudtrace.risk.features import FEATURES_A, NUMERIC_FEATURES, feature_sql
from fraudtrace.risk.reasons import reason_text
from fraudtrace.tracing import store as store_mod
from fraudtrace.tracing.engine import trace

H, D = 60, 1440


# ------------------------------------------------------------------ feature semantics (synthetic)
def tiny_features(rows) -> dict:
    """rows: (tx_id, ts_min, from, to, amount, is_self, from_bank, to_bank). Returns {tx_id: features}."""
    con = duckdb.connect()
    con.execute(TRANSACTIONS_DDL)
    for tx_id, ts, f, t, amt, is_self, fb, tb in rows:
        con.execute("""INSERT INTO transactions VALUES (?, TIMESTAMP '2022-09-01' + to_minutes(?), ?, ?, ?, ?, ?, ?, ?,
                       ?, 'US Dollar', ?, 'US Dollar', 'ACH', ?, ?, 0)""",
                    [tx_id, ts, ts, fb, f, f, tb, t, t, amt, amt, amt, is_self])
    cur = con.execute(feature_sql() + " ORDER BY tx_id")
    names = [d[0] for d in cur.description]
    return {r[0]: dict(zip(names, r)) for r in cur.fetchall()}


def test_features_use_only_earlier_minutes_and_skip_self_transfers():
    f = tiny_features([
        (1, 0, "S", "R1", 100, False, "1", "1"),
        (2, 10, "S", "R2", 100, False, "1", "2"),
        (3, 20, "S", "S", 999, True, "1", "1"),          # self-transfer: no row, never counted
        (4, 30, "X", "S", 500, False, "1", "1"),          # S receives 500 at minute 30
        (5, 40, "S", "R1", 100, False, "1", "1"),
        (6, 40, "S", "R9", 900, False, "1", "1"),         # same minute as tx 5: they do not see each other
        (7, 40 + D + 1, "S", "R1", 50, False, "1", "1"),  # more than 24 h after minute 40
    ])
    assert 3 not in f                                                        # self-transfers get no features
    assert f[5]["sender_out_count_24h"] == 2 == f[6]["sender_out_count_24h"]  # txs 1, 2 only (not each other)
    assert f[5]["amount_vs_sender_mean"] is None                              # only 2 earlier payments (< 3)
    assert f[6]["sender_distinct_receivers_24h"] == 2
    assert f[5]["is_new_payee"] == 0 and f[6]["is_new_payee"] == 1           # S paid R1 at minute 0
    assert f[5]["minutes_since_sender_last_inflow"] == 10                    # received at minute 30
    assert f[5]["sender_passthrough_ratio_24h"] == pytest.approx(200 / 500)
    assert f[5]["sender_account_age_min"] == 40 and f[1]["sender_account_age_min"] == 0
    assert f[7]["amount_vs_sender_mean"] == pytest.approx(50 / 300)           # mean of txs 1, 2, 5, 6 = 300
    assert f[7]["sender_out_count_24h"] == 0                                  # minute 40 is 24 h + 1 min ago
    assert f[2]["cross_bank"] == 1 and f[1]["cross_bank"] == 0
    assert f[4]["receiver_distinct_senders_24h"] == 0 and f[4]["hour_of_day"] == 0


def test_every_feature_has_a_reason_template():
    tx = {"amount_usd": 10.0, "payment_currency": "Euro", "receiving_currency": "US Dollar", "payment_format": "ACH"}
    for feature in FEATURES_A:
        for value in (0, 1, 2.5, None):
            if value is None and feature not in ("amount_vs_sender_mean", "sender_passthrough_ratio_24h",
                                                 "minutes_since_sender_last_inflow"):
                continue
            assert reason_text(feature, value, tx).endswith(".")
    assert reason_text("amount_vs_sender_mean", 7.2, tx) == "Amount is 7.2× this account's average outgoing payment."
    assert reason_text("minutes_since_sender_last_inflow", 14, tx) == "Sent 14 minutes after the account received funds."
    assert reason_text("receiver_distinct_senders_24h", 9, tx) == "Receiver got money from 9 different account(s) in the previous 24 h."


def test_risk_scores_never_change_tracing():
    """Rule 7: adding a scores table changes nothing in a trace except the evidence checklist."""
    for path in case_paths():
        bench = BenchmarkCase(load_case(path))
        for method in METHODS.values():
            before = json.loads(trace(bench.store, bench.params(method)).to_json(include_runtime=False))
            bench.con.execute("CREATE OR REPLACE TABLE tx_scores AS SELECT tx_id, random() AS score, 'test' AS model_version "
                              "FROM transactions WHERE NOT is_self")
            after = json.loads(trace(bench.store, bench.params(method)).to_json(include_runtime=False))
            bench.con.execute("DROP TABLE tx_scores")
            check = lambda r: {c["name"]: c["status"] for c in r["evidence_completeness"]["checks"]}
            assert check(before)["Risk scores available"] == "NOT_AVAILABLE"
            assert check(after)["Risk scores available"] == "YES"
            before.pop("evidence_completeness"), after.pop("evidence_completeness")
            assert before == after, path.stem


# ------------------------------------------------------------------ on the real database (after `make train`)
def trained() -> bool:
    if not config.DUCKDB_PATH.is_file():
        return False
    con = store_mod.connect()
    try:
        return risk.deployed_model_info(con) is not None
    finally:
        con.close()


real = pytest.mark.skipif(not trained(), reason="run `make data` and `make train` first")


@pytest.fixture(scope="module")
def con():
    c = store_mod.connect()
    yield c
    c.close()


@pytest.fixture(scope="module")
def model(con):
    return risk.RiskModel.load(con)


@real
def test_temporal_leakage_tc5(con):
    """TC5: for 200 transactions, recompute the features on a copy of the data with EVERYTHING from
    the transaction's minute onwards deleted (except the 200 themselves) -> identical values.
    Three cut-off minutes (2, 6 and 9 Sep), ~67 transactions at each cut-off minute."""
    rng = random.Random(5)
    stored_cols = FEATURES_A + ["sender_prior_tx_count"]
    checked = 0
    for day, n in ((2, 67), (6, 67), (9, 66)):
        minutes = [m for (m,) in con.execute(
            "SELECT ts_min FROM transactions WHERE NOT is_self AND ts_min // 1440 + 1 = ? "
            "GROUP BY ts_min HAVING count(*) >= ? ORDER BY ts_min", [day, n]).fetchall()]
        cut = rng.choice(minutes)
        at_cut = [t for (t,) in con.execute("SELECT tx_id FROM transactions WHERE ts_min = ? AND NOT is_self ORDER BY tx_id",
                                            [cut]).fetchall()]
        sample = rng.sample(at_cut, n)
        placeholders = ", ".join("?" * n)
        con.execute(f"CREATE OR REPLACE TEMP TABLE past_only AS SELECT * FROM transactions "
                    f"WHERE ts_min < ? OR tx_id IN ({placeholders})", [cut] + sample)
        recomputed = con.execute(f"SELECT * FROM ({feature_sql('past_only')}) WHERE tx_id IN ({placeholders}) "
                                 f"ORDER BY tx_id", sample).df()
        stored = con.execute(f"SELECT tx_id, {', '.join(stored_cols)} FROM tx_features WHERE tx_id IN ({placeholders}) "
                             f"ORDER BY tx_id", sample).df()
        con.execute("DROP TABLE past_only")
        assert list(recomputed.tx_id) == list(stored.tx_id) == sorted(sample)
        for col in stored_cols:
            a, b = recomputed[col].to_numpy(dtype=float), stored[col].to_numpy(dtype=float)
            # Sums of floats may differ in the last bits (parallel summation order), nothing more.
            assert np.allclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True), (day, col)
        checked += n
    assert checked == 200


@real
def test_shap_additivity_and_reasons_tc14(con, model):
    """TC14: |sum(SHAP) + base - margin| < 1e-4 for 200 transactions (50 of them laundering);
    the stored score is sigmoid(margin); every tx_id cited in a reason exists."""
    rng = random.Random(14)
    laundering = [t for (t,) in con.execute("SELECT tx_id FROM transactions WHERE is_laundering = 1 AND NOT is_self ORDER BY tx_id").fetchall()]
    n_tx, = con.execute("SELECT max(tx_id) FROM transactions").fetchone()
    ids = rng.sample(laundering, 50)
    while len(ids) < 200:
        t = rng.randint(1, n_tx)
        if t not in ids and not con.execute("SELECT is_self FROM transactions WHERE tx_id = ?", [t]).fetchone()[0]:
            ids.append(t)
    items = risk.explain(con, model, ids)
    assert [i["tx_id"] for i in items] == ids and all(i["status"] == "SCORED" for i in items)
    for item in items:
        assert abs(sum(item["shap_values"].values()) + item["base_value"] - item["margin"]) < 1e-4
        assert item["score"] == pytest.approx(risk.sigmoid(item["margin"]), abs=1e-6)
        reasons = item["top_reasons"]
        assert len(reasons) <= config.RISK_TOP_REASONS
        assert [r["shap"] for r in reasons] == sorted((r["shap"] for r in reasons), reverse=True)
        assert all(r["shap"] > 0 and r["text"] for r in reasons)
        cited = {r["tx_id"] for r in reasons}
        assert cited <= {item["tx_id"]}
        for t in cited:
            assert con.execute("SELECT count(*) FROM transactions WHERE tx_id = ?", [t]).fetchone()[0] == 1


@real
def test_tc6_ordinary_large_or_new_payee_payments_are_not_ranked_high(con):
    """TC6 (D32): on 9-10 Sep, non-laundering payments from established senders (>= 20 earlier
    transactions) that are large (> 3x their mean) or to a new payee: fewer than half in the top 1%."""
    threshold, = con.execute(f"""
        SELECT quantile_disc(s.score, 0.99) FROM tx_scores s JOIN transactions t USING (tx_id)
        WHERE t.ts_min // 1440 + 1 BETWEEN {config.RISK_TEST_DAYS[0]} AND {config.RISK_TEST_DAYS[1]}""").fetchone()
    n, top = con.execute(f"""
        SELECT count(*), count(*) FILTER (WHERE s.score >= ?)
        FROM tx_features f JOIN transactions t USING (tx_id) JOIN tx_scores s USING (tx_id)
        WHERE t.ts_min // 1440 + 1 BETWEEN {config.RISK_TEST_DAYS[0]} AND {config.RISK_TEST_DAYS[1]}
          AND t.is_laundering = 0 AND f.sender_prior_tx_count >= {config.RISK_TC6_MIN_PRIOR_TX}
          AND (f.amount_vs_sender_mean > 3 OR f.is_new_payee = 1)""", [threshold]).fetchone()
    assert n > 1000
    assert top / n < 0.5, f"{top} of {n} ordinary payments are in the top 1%"


@real
def test_every_non_self_transaction_is_scored_and_no_self_transfer_is(con):
    non_self, = con.execute("SELECT count(*) FROM transactions WHERE NOT is_self").fetchone()
    scored, versions, lo, hi = con.execute(
        "SELECT count(*), count(DISTINCT model_version), min(score), max(score) FROM tx_scores").fetchone()
    self_scored, = con.execute("SELECT count(*) FROM tx_scores JOIN transactions USING (tx_id) WHERE is_self").fetchone()
    info = risk.deployed_model_info(con)
    assert scored == non_self and self_scored == 0 and versions == 1 and 0 <= lo <= hi <= 1
    assert con.execute("SELECT any_value(model_version) FROM tx_scores").fetchone()[0] == info["model_version"]
    assert json.loads(info["features"]) == NUMERIC_FEATURES            # deployed = variant B, no payment format


@real
def test_leakage_guard_and_metrics_file():
    report = json.loads((config.RESULTS_DIR / "risk_metrics.json").read_text())
    assert report["status"] == "OK"
    assert all(m["pr_auc"] <= config.RISK_LEAKAGE_GUARD_PR_AUC for m in report["test_metrics"].values())
    assert report["tc6"]["pass"] is True


@real
def test_risk_explain_api(con):
    from fraudtrace.api.main import create_app
    key = "k" * 32
    self_tx, = con.execute("SELECT min(tx_id) FROM transactions WHERE is_self").fetchone()
    laundering, = con.execute("SELECT min(tx_id) FROM transactions WHERE is_laundering = 1 AND NOT is_self").fetchone()
    with TestClient(create_app(internal_key=key)) as c:
        h = {config.API_KEY_HEADER: key}
        body = c.post("/risk/explain", json={"tx_ids": [laundering, self_tx, 10**9]}, headers=h).json()
        assert [i["status"] for i in body["items"]] == ["SCORED", "NOT_SCORED_SELF_TRANSFER", "NOT_FOUND"]
        assert body["items"][1]["message"] == "not scored: self-transfer"
        assert "synthetic data" in body["note"] and body["items"][0]["period"] == "TRAINING_PERIOD"
        assert c.get("/health", headers=h).json()["model_version"] == body["model_version"]
        rec = c.get(f"/transactions/{self_tx}", headers=h).json()
        assert rec["risk_score"] is None and rec["risk_score_status"] == "NOT_SCORED_SELF_TRANSFER"
        assert c.get(f"/transactions/{laundering}", headers=h).json()["risk_score_status"] == "SCORED"
        too_many = c.post("/risk/explain", json={"tx_ids": list(range(1, config.RISK_EXPLAIN_MAX_TX + 2))}, headers=h)
        assert too_many.status_code == 422
        assert c.post("/risk/explain", json={"tx_ids": []}, headers=h).status_code == 422


@real
def test_trace_evidence_reports_risk_scores(con):
    source, = con.execute("SELECT min(tx_id) FROM transactions WHERE NOT is_self").fetchone()
    from fraudtrace.tracing.models import TraceParams
    result = trace(store_mod.TransactionStore(con), TraceParams(source_tx_id=source))
    check = next(c for c in result.evidence_completeness.checks if c.name == "Risk scores available")
    assert check.status == "YES" and risk.deployed_model_info(con)["model_version"] in check.detail


def test_account_age_reason_says_it_is_relative_to_the_dataset():
    """D43: the feature is time since the sender's first transaction in the dataset, not real age."""
    tx = {"amount_usd": 1.0, "payment_currency": "US Dollar", "receiving_currency": "US Dollar", "payment_format": "ACH"}
    assert reason_text("sender_account_age_min", 7.5 * 1440, tx) == \
        "The sender's first transaction in this dataset was 7.5 days earlier."
    assert reason_text("sender_account_age_min", 0, tx) == "This is the sender's first transaction in this dataset."
